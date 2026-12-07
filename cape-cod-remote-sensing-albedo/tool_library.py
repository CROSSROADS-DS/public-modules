"""Library of helper functions for doing remote sensing and land-cover
analysis with Cape Cod satellite imagery and estimating landscape albedo.

The functions prioritize clear visualizations and manageable memory use for
browser-based Python notebooks.
"""
from __future__ import annotations

from pathlib import Path

from matplotlib import colors
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch
import numpy as np
import pandas as pd
import rasterio
from sklearn.cluster import MiniBatchKMeans


BANDS = (1, 2, 3, 4)
DATA_FOLDER = Path("data_tiff")
PIXEL_AREA_KM2 = None


def configure_data(folder="data_tiff"):
    """Choose the raster folder and calculate area represented by one pixel.

    All four numbered bands must be present. Area is calculated from the
    GeoTIFF affine transform, assuming its coordinate units are meters.
    """

    global DATA_FOLDER, PIXEL_AREA_KM2
    DATA_FOLDER = Path(folder)
    files = [_band_file(b) for b in BANDS]
    missing = [str(p) for p in files if not p.exists()]
    if missing:
        raise FileNotFoundError("Missing raster files: " + ", ".join(missing))
    with rasterio.open(files[0]) as src:
        PIXEL_AREA_KM2 = abs(src.transform.a * src.transform.e - src.transform.b * src.transform.d) / 1e6
        print(f"Data: {DATA_FOLDER}; dimensions: {src.height} x {src.width}; pixel area: {PIXEL_AREA_KM2:.4f} km²")


def _band_file(band):
    """Return the path to a requested spectral band in the chosen folder.

    GeoTIFF is preferred; the original raster format remains supported.
    """

    if band not in BANDS:
        raise ValueError("Band must be 1, 2, 3, or 4")
    matches = sorted(DATA_FOLDER.glob(f"etm_2001_1131_BAND{band}.tif"))
    if not matches:
        matches = sorted(DATA_FOLDER.glob(f"etm_2001_1131_BAND{band}.rst"))
    return matches[0] if matches else DATA_FOLDER / f"etm_2001_1131_BAND{band}.tif"


def read_band(band, step=1, zero_as_missing=True):
    """Read one reflectance band into a float32 NumPy array.

    By default, zeros are replaced by NaN following the source metadata's
    no-data convention. ``step`` controls optional nearest-neighbor reduction.
    """

    with rasterio.open(_band_file(band)) as src:
        image = (src.read(1, out_shape=(int(np.ceil(src.height / step)),
                                    int(np.ceil(src.width / step))),
                          resampling=rasterio.enums.Resampling.nearest)
                 if step > 1 else src.read(1))
    image = np.asarray(image, dtype=np.float32)
    if zero_as_missing:
        image[image == 0] = np.nan
    return image


def inspect_bands(display_step=2):
    """Display the four reflectance bands as grayscale images.

    The 1st and 99th percentiles set display contrast; the pixel values are
    not changed. Image downsampling limits plotting memory use.
    """

    fig, axes = plt.subplots(2, 2, figsize=(10, 9))
    for band, ax in zip(BANDS, axes.flat):
        image = read_band(band, step=display_step)
        finite = image[np.isfinite(image)]
        lo, hi = np.percentile(finite, [1, 99])
        ax.imshow(image, cmap="gray", vmin=lo, vmax=hi, interpolation="nearest")
        ax.set_title(f"Band {band}: {('Blue','Green','Red','Near-infrared')[band-1]}")
        ax.axis("off")
        print(f"Band {band}: valid {finite.size:,}/{image.size:,}; range {finite.min():.3f}–{finite.max():.3f}")
    fig.tight_layout()
    plt.show()
    plt.close(fig)


def _stretch(channel):
    """Scale reflectance to [0, 1] for display without modifying the data."""

    good = channel[np.isfinite(channel)]
    lo, hi = np.percentile(good, [1, 99])
    result = np.nan_to_num((channel - lo) / max(hi - lo, 1e-8), nan=0.0)
    return np.clip(result, 0, 1).astype(np.float32)


def plot_composite(kind="true", display_step=2):
    """Show an RGB composite of visible bands or near-infrared bands.

    True color uses (3, 2, 1); false color uses (4, 3, 2). Each displayed
    channel is contrast-stretched independently.
    """

    order = (3, 2, 1) if kind == "true" else (4, 3, 2) if kind == "false" else None
    if order is None:
        raise ValueError("kind must be 'true' or 'false'")
    channels = [read_band(b, step=display_step) for b in order]
    rgb = np.stack([_stretch(x) for x in channels], axis=-1)
    valid = np.logical_and.reduce([np.isfinite(x) for x in channels])
    rgb[~valid] = 0
    fig, ax = plt.subplots(figsize=(9, 8))
    ax.imshow(rgb, interpolation="nearest")
    ax.set_title(f"Cape Cod — {'True' if kind == 'true' else 'False'} Color (RGB bands {order})")
    ax.axis("off")
    plt.show()
    plt.close(fig)


def reclassify_unclassified(labels, water_group=1):
    """Assign unclassified pixels to the likely water group.

    This is a teaching simplification: many missing pixels lie over water,
    but individual missing pixels could also occur on land. The original
    reflectance values are not recovered or modified.
    """

    if water_group not in (1, 2, 3, 4):
        raise ValueError("water_group must be between 1 and 4")
    count = int(np.count_nonzero(labels == 0))
    result = labels.copy()
    result[result == 0] = water_group
    print(f"Reassigned {count:,} unclassified pixels (0) to water group {water_group}.")
    return result


def _fill_missing_neighbor_median(image, max_passes=2):
    """Impute one band using the median of its valid 3x3 neighbors.

    Only missing pixels change; every pass uses a snapshot of the previous
    pass so that newly imputed values do not affect other pixels in that pass.
    Missing pixels with no valid neighbors remain missing. The source raster
    on disk is not changed.
    """

    from numpy.lib.stride_tricks import sliding_window_view

    filled = image.copy()
    initial = int(np.count_nonzero(~np.isfinite(filled)))
    if initial == 0:
        return filled, 0, 0
    for _ in range(max_passes):
        rows, cols = np.where(~np.isfinite(filled))
        if rows.size == 0:
            break
        # Read-only snapshot for this pass; update filled only after collecting medians.
        source = np.pad(filled, 1, mode="constant", constant_values=np.nan)
        windows = sliding_window_view(source, (3, 3))
        new_rows = []
        new_cols = []
        new_values = []
        for start in range(0, rows.size, 100_000):
            rr = rows[start:start + 100_000]
            cc = cols[start:start + 100_000]
            values = windows[rr, cc].reshape(-1, 9).copy()
            counts = np.isfinite(values).sum(axis=1)
            eligible = counts > 0
            if not np.any(eligible):
                continue
            values = values[eligible]
            values[~np.isfinite(values)] = np.inf
            values.sort(axis=1)
            k = counts[eligible]
            medians = (values[np.arange(k.size), (k - 1) // 2] +
                       values[np.arange(k.size), k // 2]) / 2.0
            new_rows.append(rr[eligible])
            new_cols.append(cc[eligible])
            new_values.append(medians.astype(np.float32))
        if not new_rows:
            break
        for rr, cc, values in zip(new_rows, new_cols, new_values):
            filled[rr, cc] = values
    remaining = int(np.count_nonzero(~np.isfinite(filled)))
    return filled, initial - remaining, remaining


def missing_pixel_diagnostics(display_step=3):
    """Summarize each band's reflectance range and missing-pixel patterns.

    The source metadata flags zero as no data. Summary statistics use every
    valid pixel at full resolution, while maps are downsampled for display.
    Return per-band, missing-band frequency, and pairwise-overlap tables.
    """


    if display_step < 1:
        raise ValueError("display_step must be a positive integer")
    masks = []
    rows = []
    for band in BANDS:
        raw = read_band(band, zero_as_missing=False)
        missing = (raw == 0) | ~np.isfinite(raw)
        count = int(missing.sum())
        valid_values = raw[~missing]
        masks.append(missing)
        rows.append({
            "band": band,
            "wavelength": ("Blue", "Green", "Red", "Near-infrared")[band - 1],
            "valid_min": float(valid_values.min()) if valid_values.size else np.nan,
            "valid_max": float(valid_values.max()) if valid_values.size else np.nan,
            "missing_pixels": count,
            "missing_percent": round(100 * count / missing.size, 2),
        })
        del raw

    missing_count = np.zeros(masks[0].shape, dtype=np.uint8)
    for mask in masks:
        missing_count += mask
    total = missing_count.size
    distribution = np.bincount(missing_count.ravel(), minlength=5)
    summary = pd.DataFrame(rows)
    frequency = pd.DataFrame({
        "bands_missing": np.arange(5),
        "pixel_count": distribution,
        "percent_of_all_pixels": np.round(100 * distribution / total, 2)
    })
    pairwise = pd.DataFrame(
        [[int(np.count_nonzero(m1 & m2)) for m2 in masks] for m1 in masks],
        index=[f"Band {b}" for b in BANDS],
        columns=[f"Band {b}" for b in BANDS]
    )
    print(f"Total grid pixels: {total:,}")
    print(f"Missing in at least one band: {total - int(distribution[0]):,} "
          f"({100 * (total - distribution[0]) / total:.2f}%)")

    # Map missing locations separately for each band, using a small boolean image.
    cmap = ListedColormap(["#e6eaf0", "#c0363b"])
    fig, axes = plt.subplots(2, 2, figsize=(10, 9))
    for band, mask, ax in zip(BANDS, masks, axes.flat):
        ax.imshow(mask[::display_step, ::display_step], cmap=cmap,
                  vmin=0, vmax=1, interpolation="nearest")
        ax.set_title(f"Band {band}: {int(mask.sum()):,} missing")
        ax.axis("off")
    fig.legend(handles=[Patch(facecolor="#e6eaf0", label="Available"),
                        Patch(facecolor="#c0363b", label="Missing (zero)")],
               loc="lower center", ncol=2, frameon=False)
    fig.suptitle("Cape Cod — location of missing pixels by band")
    fig.tight_layout(rect=(0, .055, 1, .95))
    plt.show()
    plt.close(fig)

    # This map shows how many bands are missing at the same location.
    colors = ["#e6eaf0", "#f3db93", "#e5a44b", "#c9653e", "#8a243c"]
    fig, ax = plt.subplots(figsize=(8, 7))
    ax.imshow(missing_count[::display_step, ::display_step],
              cmap=ListedColormap(colors), vmin=-.5, vmax=4.5,
              interpolation="nearest")
    ax.set_title("Cape Cod — number of missing bands at each pixel")
    ax.axis("off")
    fig.legend(handles=[Patch(facecolor=colors[k], label=f"{k} missing") for k in range(5)],
               loc="lower center", ncol=5, fontsize=9, frameon=False)
    fig.tight_layout(rect=(0, .06, 1, 1))
    plt.show()
    plt.close(fig)
    return summary, frequency, pairwise


def classify_land_cover(n_clusters=4, training_step=8, random_state=42):
    """Fit four spectral clusters using only pixels complete in every band.

    Numbered clusters are arbitrary. Pixels with missing measurements get
    label 0. The trained model is also returned for later prediction without
    changing the original cluster boundaries.
    """

    if n_clusters != 4:
        raise ValueError("The module uses four groups")
    arrays = [read_band(b) for b in BANDS]
    valid = np.logical_and.reduce([np.isfinite(a) for a in arrays])
    samples = np.stack([a[::training_step, ::training_step].ravel() for a in arrays], axis=1)
    samples = samples[np.isfinite(samples).all(axis=1)]
    model = MiniBatchKMeans(n_clusters=n_clusters, batch_size=2048,
                            n_init=3, random_state=random_state)
    model.fit(samples)
    del samples
    labels = np.zeros(arrays[0].shape, dtype=np.uint8)
    for start in range(0, labels.shape[0], 128):
        stop = min(start + 128, labels.shape[0])
        stripe_valid = valid[start:stop]
        values = np.stack([a[start:stop][stripe_valid] for a in arrays], axis=1)
        labels[start:stop][stripe_valid] = model.predict(values).astype(np.uint8) + 1
    del arrays, valid
    return labels, model



def cluster_reflectance_summary(labels):
    """Summarize per-band median reflectance and suggest a water cluster.

    The lowest near-infrared median is a heuristic for identifying water,
    not a ground-truth label or a broadband albedo measurement.
    """

    rows = []
    for group in range(1, 5):
        rows.append({"group": group, "pixels": int(np.count_nonzero(labels == group))})
    for band in BANDS:
        image = read_band(band)
        for group, row in zip(range(1, 5), rows):
            selected = image[labels == group]
            row[f"band_{band}_median"] = float(np.nanmedian(selected)) if selected.size else np.nan
        del image
    report = pd.DataFrame(rows)
    valid = report.dropna(subset=["band_4_median"])
    if valid.empty:
        raise ValueError("No classified groups have valid near-infrared reflectance")
    water_group = int(valid.loc[valid["band_4_median"].idxmin(), "group"])
    print("Per-group median reflectance (not broadband albedo):")
    print(report.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print(f"Likely water group: {water_group} (lowest median NIR reflectance).")
    print("Verify against the land-cover map: this is a heuristic, not ground truth.")
    return report, water_group


def area_table(labels, names=None):
    """Calculate land-cover group areas and fractions from pixel counts.

    Pixels labeled 0 are excluded from the table. Call configure_data first.
    """

    if PIXEL_AREA_KM2 is None:
        raise RuntimeError("Call configure_data() first")
    counts = np.bincount(labels.ravel(), minlength=5)[1:]
    total = counts.sum()
    rows = []
    for i, count in enumerate(counts, start=1):
        rows.append({"cluster": i, "land_cover": names.get(i, f"Group {i}") if names else f"Group {i}",
                     "area_km2": count * PIXEL_AREA_KM2, "area_proportion": count / total})
    return pd.DataFrame(rows)


def albedo_table(area_df, values=None, incident_sunlight=50):
    """Estimate landscape albedo from user-identified land-cover groups.

    Combine illustrative albedo values with group area fractions and calculate
    reflected radiation for a chosen incoming-sunlight amount.
    """

    defaults = {"Water": 0.07, "Vegetation": 0.15, "Built Environment": 0.30, "Shoreline / sand": 0.40}
    values = defaults if values is None else values
    result = area_df.copy()
    result["albedo"] = result["land_cover"].map(values)
    if result["albedo"].isna().any():
        raise ValueError("Assign each cluster a land-cover name and matching albedo value first")
    result["weighted_albedo"] = result["albedo"] * result["area_proportion"]
    result["reflected_radiation"] = result["weighted_albedo"] * incident_sunlight
    print(f"Estimated scene albedo: {result['weighted_albedo'].sum():.3f}")
    print(f"Reflected radiation ({incident_sunlight} incoming units): {result['reflected_radiation'].sum():.2f}")
    return result


def plot_land_cover_map(labels, names=None, display_step=2, title="Cape Cod — Land-cover groups"):
    """Show a classification map with a descriptive title and map elements.

    ``title`` distinguishes the original classification, water assignment,
    and neighboring-pixel estimation. Only the display is downsampled.
    """

    if PIXEL_AREA_KM2 is None:
        raise RuntimeError("Call configure_data() first")
    colors = ["#222222", "#295e96", "#4c9b65", "#d5a65b", "#b75e65"]
    cmap = ListedColormap(colors)
    fig, ax = plt.subplots(figsize=(10, 8))
    small = labels[::display_step, ::display_step]
    ax.imshow(small, cmap=cmap, vmin=0, vmax=4, interpolation="nearest")
    ax.set_title(title)
    ax.axis("off")
    ax.annotate("N", xy=(.94, .88), xytext=(.94, .78), xycoords="axes fraction",
                textcoords="axes fraction", ha="center", va="center",
                arrowprops={"arrowstyle": "->", "lw": 2}, fontsize=12)
    meters_per_pixel = (PIXEL_AREA_KM2 * 1e6) ** .5 * display_step
    bar_pixels = 10000 / meters_per_pixel
    x0, y0 = small.shape[1] * .07, small.shape[0] * .92
    ax.plot([x0, x0 + bar_pixels], [y0, y0], color="white", lw=6, solid_capstyle="butt")
    ax.plot([x0, x0 + bar_pixels], [y0, y0], color="black", lw=2, solid_capstyle="butt")
    ax.text(x0 + bar_pixels / 2, y0 - small.shape[0] * .018, "10 km", ha="center", color="black",
            fontsize=10, bbox={"facecolor": "white", "alpha": .85, "edgecolor": "none"})
    items = [Patch(color=colors[i], label=(names.get(i, f"Group {i}") if names else f"Group {i}"))
             for i in range(1, 5)]
    # Place all four legend entries below the map, outside the image axes.
    fig.legend(handles=items, loc="lower center", bbox_to_anchor=(0.5, 0.015),
               ncol=4, fontsize=9, frameon=False)
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    plt.show()
    plt.close(fig)


def predict_missing_from_neighbors(baseline_labels, original_model, max_passes=2):
    """Estimate missing band values from neighbors and classify those pixels.

    Each band is filled independently using 3-by-3 neighborhood medians.
    Predictions reuse the original fitted model; labels of originally complete
    pixels are preserved. Source rasters are never modified.
    """

    arrays = []
    for band in BANDS:
        image = read_band(band)
        filled, count, remaining = _fill_missing_neighbor_median(image, max_passes=max_passes)
        arrays.append(filled)
        print(f"Band {band}: imputed {count:,}; still missing {remaining:,}")
    result = baseline_labels.copy()
    need = baseline_labels == 0
    complete = np.logical_and.reduce([np.isfinite(a) for a in arrays])
    target = need & complete
    for start in range(0, result.shape[0], 128):
        stop = min(start + 128, result.shape[0])
        submask = target[start:stop]
        if not np.any(submask):
            continue
        pixel_values = np.stack([a[start:stop][submask] for a in arrays], axis=1)
        result[start:stop][submask] = original_model.predict(pixel_values).astype(np.uint8) + 1
    print(f"Newly classified: {np.count_nonzero(target):,}; "
          f"still unclassified: {np.count_nonzero(result == 0):,}")
    assert np.array_equal(result[~need], baseline_labels[~need])
    return result


