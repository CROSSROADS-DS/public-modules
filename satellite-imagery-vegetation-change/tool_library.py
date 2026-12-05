"""Library of helper functions for displaying and analyzing Rio Branco Landsat images.

All raster processing, visualizations, and diagnostics live here. The notebook
presents only short function calls and investigation prompts. Spectral groups
are NOT verified land-cover categories. 1986/1999 comparisons are exploratory.
"""
from __future__ import annotations
import re
from pathlib import Path

import numpy as np
import numpy.ma as ma
import matplotlib.pyplot as plt
import pandas as pd
import rasterio
from matplotlib.colors import ListedColormap, BoundaryNorm
from sklearn.cluster import MiniBatchKMeans
from sklearn.preprocessing import StandardScaler

import warnings

warnings.filterwarnings(
    "ignore",
    message=r"JsProxy\.as_object_map\(\) is deprecated.*",
    category=RuntimeWarning,
    module=r"threadpoolctl",
)

_YEARS=(1986,1999)
_BANDS=(1,2,3,4)
_BAND_NAMES={1:"Blue",2:"Green",3:"Red",4:"Near-infrared (NIR)"}
_DATA_DIRECTORY=Path("Lab8_resources")
_BAND_FILES=None


def _suggest_band_file(files, year, band):
    """Find one unambiguous raster matching a year and band number."""

    year_tokens=[str(year),str(year)[-2:]]
    matches=[]
    for path in files:
        name=path.stem.lower()
        if any(t in name for t in ("true","false","composite","ndvi","landcover")):
            continue
        has_year=any(re.search(rf"(?<!\d){re.escape(t)}(?!\d)",name) for t in year_tokens)
        has_band=bool(re.search(rf"(?:band|b)[_ -]*0?{band}(?!\d)",name))
        if has_year and has_band: matches.append(path)
    return matches[0] if len(matches)==1 else None

def configure_data(directory="Lab8_resources", band_files=None):
    """Locate input RST files and report 1986/1999 band assignments.

    Provide band_files={1986:{1:'...',...}, 1999:{...}} if autodetection
    cannot unambiguously identify the eight input rasters.
    """

    global _DATA_DIRECTORY,_BAND_FILES
    _DATA_DIRECTORY=Path(directory)
    if band_files is None:
        files=sorted(set(_DATA_DIRECTORY.rglob("*.rst")) | set(_DATA_DIRECTORY.rglob("*.RST")))
        band_files={year:{band:_suggest_band_file(files,year,band) for band in _BANDS} for year in _YEARS}
    else:
        band_files={int(y):{int(b):Path(path) if path is not None else None for b,path in bs.items()} for y,bs in band_files.items()}
    _BAND_FILES=band_files
    print(f"Raster directory: {_DATA_DIRECTORY.resolve()}")
    missing=[]
    for year in _YEARS:
        for band in _BANDS:
            path=_BAND_FILES.get(year,{}).get(band)
            print(f"  {year} / Band {band}: {path if path else 'NOT IDENTIFIED'}")
            if path is None or not Path(path).is_file(): missing.append(f"{year} Band {band}")
    if missing:
        print("Missing or ambiguous inputs: "+", ".join(missing))
        print("Call configure_data(..., band_files={...}) with exact RST filenames.")
    return not missing

def configure_data_tiff(directory="data_tiff", band_files=None):
    """Select eight GeoTIFF bands; existing analysis functions remain shared.

    Use configure_data() to switch back to the original RST files.
    """

    global _DATA_DIRECTORY, _BAND_FILES
    _DATA_DIRECTORY = Path(directory)
    if band_files is None:
        candidates = sorted(p for p in _DATA_DIRECTORY.rglob("*")
                            if p.is_file() and p.suffix.lower() in (".tif", ".tiff"))
        band_files = {year: {band: _suggest_band_file(candidates, year, band)
                             for band in _BANDS} for year in _YEARS}
    else:
        band_files = {int(y): {int(b): Path(path) if path is not None else None
                               for b, path in bands.items()}
                      for y, bands in band_files.items()}
    _BAND_FILES = band_files
    print(f"GeoTIFF directory: {_DATA_DIRECTORY.resolve()}")
    missing = []
    for year in _YEARS:
        for band in _BANDS:
            path = _BAND_FILES.get(year, {}).get(band)
            print(f"  {year} / Band {band}: {path if path else 'NOT IDENTIFIED'}")
            if path is None or not Path(path).is_file():
                missing.append(f"{year} Band {band}")
    if missing:
        print("Missing or ambiguous GeoTIFF inputs: " + ", ".join(missing))
        print("Call configure_data_tiff(..., band_files={...}) with exact TIFF paths.")
    return not missing


def _files():
    """Validate configured raster paths and return the year/band lookup."""

    if _BAND_FILES is None: configure_data()
    missing=[]
    for year in _YEARS:
        for band in _BANDS:
            path=_BAND_FILES.get(year,{}).get(band)
            if path is None or not Path(path).is_file():missing.append(f"{year} Band {band}: {path}")
    if missing:raise FileNotFoundError("Raster files not found; check configure_data():\n"+"\n".join(missing))
    return _BAND_FILES

def read_raster(path):
    """Read a raster band as a masked float32 array with spatial metadata."""

    with rasterio.open(path) as src:
        arr=src.read(1,masked=True).astype(np.float32)
        meta={"shape":src.shape,"crs":src.crs,"transform":src.transform,"nodata":src.nodata,
              "dtype":src.dtypes[0],"driver":src.driver}
    return arr,meta

def transforms_match(t1,t2):
    # Avoid Affine.almost_equals / tuple(Affine), which caused errors locally.
    """Compare six affine coefficients without Affine tuple conversions."""

    keys=("a","b","c","d","e","f")
    return bool(np.allclose([getattr(t1,k) for k in keys], [getattr(t2,k) for k in keys], rtol=0,atol=1e-8))

def load_scene(year):
    """Load four registered Landsat bands and metadata for one year."""

    files=_files()
    if year not in _YEARS:raise ValueError("Choose year=1986 or 1999")
    scene={}; metadata={}
    for band in _BANDS:
        scene[band],metadata[band]=read_raster(files[year][band])
    ref=metadata[1]
    for band in (2,3,4):
        m=metadata[band]
        if m["shape"]!=ref["shape"] or not transforms_match(m["transform"],ref["transform"]) or m["crs"]!=ref["crs"]:
            raise ValueError(f"Year {year}: band {band} is not aligned with band 1")
    return scene,ref

def load_aligned_scenes():
    """Load both study years and verify matching grid geometry."""

    scene86,meta86=load_scene(1986)
    scene99,meta99=load_scene(1999)
    if meta86["shape"]!=meta99["shape"] or not transforms_match(meta86["transform"],meta99["transform"]) or meta86["crs"]!=meta99["crs"]:
        raise ValueError("The 1986 and 1999 rasters are not on the same grid")
    return (scene86,scene99),meta86

def inspect_scene(year):
    """Display grayscale bands and report valid and missing pixels."""

    scene,meta=load_scene(year)
    print(f"{year}: raster shape={meta['shape']}, driver={meta['driver']}, CRS={meta['crs']}")
    fig,axes=plt.subplots(2,2,figsize=(10,9))
    for band,ax in zip(_BANDS,axes.flat):
        values=scene[band].compressed()
        if not len(values): raise ValueError(f"{year} Band {band}: no valid data")
        low,high=np.percentile(values,[2,98]);high=max(high,low+1)
        ax.imshow(scene[band],cmap="gray",vmin=low,vmax=high)
        ax.set_title(f"Band {band}: {_BAND_NAMES[band]}")
        ax.axis("off")
        print(f"  Band {band}: valid={len(values):,}; masked={np.ma.getmaskarray(scene[band]).sum():,}; range={values.min():.1f}–{values.max():.1f}")
    fig.suptitle(f"Landsat TM bands — {year}")
    fig.tight_layout();plt.show();plt.close(fig)

def _stretch_channel(array,low=2,high=98):
    """Scale one masked band to display values using percentile limits."""

    values=array.compressed()
    if not len(values):raise ValueError("No valid pixels")
    vmin,vmax=np.percentile(values,[low,high]);vmax=max(vmax,vmin+1)
    return np.clip((array.filled(np.nan)-vmin)/(vmax-vmin),0,1)

def _composite(scene,kind,stretch):
    """Build a true-color or false-color RGB composite for display."""

    rgb_map={"true":(3,2,1),"false":(4,3,2)}
    if kind not in rgb_map:raise ValueError("Use true or false")
    return np.nan_to_num(np.stack([_stretch_channel(scene[b],*stretch) for b in rgb_map[kind]],axis=-1),nan=0.0)

def plot_composites(stretch=(2,98)):
    """Plot true-color and false-color composites for both study years."""

    fig,axes=plt.subplots(2,2,figsize=(13,12))
    for r,year in enumerate(_YEARS):
        scene,_=load_scene(year)
        for c,kind in enumerate(("true","false")):
            axes[r,c].imshow(_composite(scene,kind,stretch))
            axes[r,c].set_title(f"{year} — {kind.title()} color")
            axes[r,c].axis("off")
    fig.suptitle("Rio Branco: Landsat TM color composites")
    fig.tight_layout();plt.show();plt.close(fig)

def calculate_ndvi(scene):
    """Calculate NDVI in float32 with minimal intermediate memory use.

    Invalid or undefined pixels become NaN instead of masked-array entries.
    The original spectral measurements are not modified.
    """

    red = scene[3]
    nir = scene[4]
    red_data = ma.getdata(red)
    nir_data = ma.getdata(nir)

    ndvi = np.empty(red_data.shape, dtype=np.float32)
    denominator = np.empty(red_data.shape, dtype=np.float32)
    np.subtract(nir_data, red_data, out=ndvi)
    np.add(nir_data, red_data, out=denominator)
    with np.errstate(divide="ignore", invalid="ignore"):
        np.divide(ndvi, denominator, out=ndvi)

    ndvi[ma.getmaskarray(red)] = np.nan
    ndvi[ma.getmaskarray(nir)] = np.nan
    ndvi[~np.isfinite(ndvi)] = np.nan
    return ndvi

def plot_ndvi(display_step=3):
    """Display 1986 and 1999 NDVI maps using browser-friendly image sizes.

    Values are calculated at native resolution; only the displayed maps are
    subsampled to reduce Matplotlib's rendering allocations.
    """

    fig, axes = plt.subplots(1, 2, figsize=(13, 6))
    for ax, year in zip(axes, _YEARS):
        scene, _ = load_scene(year)
        ndvi = calculate_ndvi(scene)
        im = ax.imshow(ndvi[::display_step, ::display_step],
                       cmap="RdYlGn", vmin=-1, vmax=1)
        ax.set_title(f"{year} — NDVI")
        ax.axis("off")
        del scene, ndvi
    fig.colorbar(im, ax=list(axes), shrink=.7, label="NDVI")
    plt.show()
    plt.close(fig)

def calculate_ndvi_change():
    """Compute per-pixel NDVI difference (1999 minus 1986).

    The two dates are required to share the same aligned raster grid. Undefined
    pixels remain NaN, so they are not interpreted as vegetation change.
    """

    scenes, _ = load_aligned_scenes()
    ndvi_1986 = calculate_ndvi(scenes[0])
    ndvi_1999 = calculate_ndvi(scenes[1])
    np.subtract(ndvi_1999, ndvi_1986, out=ndvi_1999)
    return ndvi_1999

def plot_ndvi_change(display_step=3):
    """Show NDVI change and its distribution with memory-limited rendering.

    The histogram samples every display_step-th pixel along each axis to limit
    temporary storage; the change values are computed at full resolution.
    """

    change = calculate_ndvi_change()
    if display_step < 1:
        raise ValueError("display_step must be >= 1")
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))
    im = axes[0].imshow(change[::display_step, ::display_step],
                        cmap="RdBu", vmin=-.5, vmax=.5)
    axes[0].set_title("NDVI change (1999 − 1986)")
    axes[0].axis("off")
    fig.colorbar(im, ax=axes[0], shrink=.7, label="Change in NDVI")

    values = change[::display_step, ::display_step]
    values = values[np.isfinite(values)]
    if len(values) == 0:
        raise ValueError("No pixels have valid NDVI in both years")
    mean_change = float(values.mean())
    axes[1].hist(values, bins=60, color="slategray")
    axes[1].axvline(0, color="black", lw=1)
    axes[1].axvline(mean_change, color="firebrick", linestyle="--",
                    label=f"Mean = {mean_change:.3f}")
    axes[1].set(xlabel="NDVI change", ylabel="Sampled pixels",
                title="Distribution of NDVI change")
    axes[1].legend()
    fig.tight_layout()
    plt.show()
    plt.close(fig)

def _block_mean(values, block_size):
    """Average pixel NDVI changes in nonoverlapping spatial blocks.

    Ignore NaN and masked pixels; trim incomplete edge blocks. A block with
    no valid pixels remains NaN instead of becoming zero.
    """

    if not isinstance(block_size, int) or block_size < 2:
        raise ValueError("block_size must be an integer >= 2")
    h, w = values.shape
    hh, ww = (h // block_size) * block_size, (w // block_size) * block_size
    if not hh or not ww:
        raise ValueError("block_size exceeds image dimensions")
    array = np.asarray(ma.filled(values, np.nan), dtype=np.float32)
    blocks = array[:hh, :ww].reshape(hh // block_size, block_size,
                                    ww // block_size, block_size)
    # Sum and count finite values per block. This avoids treating missing
    # observations as real zeros or propagating NaNs through the mean.
    finite = np.isfinite(blocks)
    counts = finite.sum(axis=(1, 3))
    # Work on the trimmed region, which shares storage with `array`.
    np.copyto(blocks, 0.0, where=~finite)
    sums = blocks.sum(axis=(1, 3), dtype=np.float32)
    np.divide(sums, counts, out=sums, where=counts > 0)
    sums[counts == 0] = np.nan
    return sums

def plot_ndvi_spatial_scale(block_size=100, display_step=3):
    """Compare pixel-level change with block-averaged NDVI change.

    Aggregate full-resolution changes within blocks, but display the fine
    image at reduced resolution to limit browser memory use.
    """

    change = calculate_ndvi_change()
    coarse = _block_mean(change, block_size)
    h, w = change.shape
    hh = (h // block_size) * block_size
    ww = (w // block_size) * block_size
    fig, axes = plt.subplots(1, 2, figsize=(14, 6))
    im = axes[0].imshow(change[::display_step, ::display_step],
                        cmap="RdBu", vmin=-.5, vmax=.5,
                        extent=(0, w, h, 0))
    axes[0].set_title("Pixel-level NDVI change")
    axes[0].axis("off")
    axes[1].imshow(coarse, cmap="RdBu", vmin=-.5, vmax=.5,
                   interpolation="nearest", extent=(0, ww, hh, 0))
    axes[1].set_xlim(0, w)
    axes[1].set_ylim(h, 0)
    axes[1].set_title(f"Mean NDVI change in {block_size} × {block_size}-pixel blocks")
    axes[1].axis("off")
    fig.colorbar(im, ax=list(axes), shrink=.75, label="Change in NDVI")
    fig.suptitle("How does spatial scale change what we see?")
    plt.show()
    plt.close(fig)

def _sample_valid_pairs(scene,pair,number_of_pixels,rng):
    """Draw valid spectral-band pairs for a scatterplot."""

    x=ma.asarray(scene[pair[0]],dtype=np.float32)
    y=ma.asarray(scene[pair[1]],dtype=np.float32)
    good=(~ma.getmaskarray(x))&(~ma.getmaskarray(y))&np.isfinite(x.data)&np.isfinite(y.data)
    indices=np.flatnonzero(good)
    if not len(indices):raise ValueError(f"No valid pixels for bands {pair}")
    selected=rng.choice(indices,size=min(number_of_pixels,len(indices)),replace=False)
    return x.data.ravel()[selected],y.data.ravel()[selected],len(indices)

def plot_spectral_pairs(year,number_of_pixels=5000,seed=42):
    """Six unique band pairs; pairwise-valid pixels sampled separately for each plot."""

    if year not in _YEARS:raise ValueError("Choose 1986 or 1999")
    scene,_=load_scene(year)
    pairs=((1,2),(1,3),(1,4),(2,3),(2,4),(3,4))
    rng=np.random.default_rng(seed)
    fig,axes=plt.subplots(2,3,figsize=(15,9))
    for ax,pair in zip(axes.flat,pairs):
        x,y,count=_sample_valid_pairs(scene,pair,number_of_pixels,rng)
        ax.scatter(x,y,s=3,alpha=.25,rasterized=True,color="steelblue",edgecolors="none")
        ax.set_xlabel(f"Band {pair[0]} — {_BAND_NAMES[pair[0]]}")
        ax.set_ylabel(f"Band {pair[1]} — {_BAND_NAMES[pair[1]]}")
        ax.set_title(f"Bands {pair[0]} and {pair[1]}")
        ax.grid(alpha=.15)
        # Only pertinent for interpretation: Band 1 in 1999 has many masked pixels.
        if year==1999 and 1 in pair:
            ax.text(.02,.98,f"Valid pixels: {count:,}",transform=ax.transAxes,va="top",fontsize=8,
                    bbox=dict(facecolor="white",alpha=.75,edgecolor="none"))
    fig.suptitle(f"{year}: six pairwise spectral relationships (sampled pixels)")
    fig.tight_layout();plt.show();plt.close(fig)

def raster_diagnostics():
    """Concise optional diagnostic printout, including masked/zero counts."""

    for year in _YEARS:
        scene,_=load_scene(year)
        print(f"\n{year} band quality:")
        for band in _BANDS:
            a=scene[band]; raw=ma.getdata(a)
            print(f"  Band {band}: masked={ma.getmaskarray(a).sum():,}; zeros={np.count_nonzero(raw==0):,}; nonfinite={np.count_nonzero(~np.isfinite(raw)):,}")

def _pixel_features(scene,bands):
    """Flatten selected bands into feature rows and validity flags."""

    arrays=[ma.asarray(scene[b],dtype=np.float32) for b in bands]
    good=np.logical_and.reduce([~ma.getmaskarray(a)&np.isfinite(a.filled(np.nan)) for a in arrays])
    # Only assemble N x B once per date, avoid extra full-resolution copies.
    features=np.stack([a.filled(np.nan) for a in arrays],axis=-1)
    return features.reshape(-1,len(bands)),good.ravel()

def compare_independent_clustering(number_of_groups=4, sample_each_year=12000, seed=42, display_step=3):
    """Fit separate four-band clustering models in 1986 and 1999.

    Display fixed colors and independent spectral centers, demonstrating
    that identical group numbers have no guaranteed cross-year meaning.
    Invalid pixels remain unclassified (black).
    """

    if display_step < 1:
        raise ValueError("display_step must be at least 1")
    bands = (1, 2, 3, 4)
    if number_of_groups != 4:
        raise ValueError("This demonstration uses four groups")
    colors = ["#ff0050", "#ffffbb", "#249d29", "#ff9800"]
    cmap = ListedColormap(colors)
    cmap.set_bad("black")
    norm = BoundaryNorm(np.arange(0.5, 5.5), cmap.N)
    fig, axes = plt.subplots(1, 2, figsize=(13, 6))
    all_centers = {}
    for year, ax in zip(_YEARS, axes):
        scene, meta = load_scene(year)
        features, valid = _pixel_features(scene, bands)
        valid_indices = np.flatnonzero(valid)
        if len(valid_indices) < number_of_groups:
            raise ValueError(f"Too few valid pixels in {year}")
        rng = np.random.default_rng(seed)
        selected = rng.choice(valid_indices,
                              size=min(sample_each_year, len(valid_indices)),
                              replace=False)
        scaler = StandardScaler().fit(features[selected])
        model = MiniBatchKMeans(n_clusters=number_of_groups,
                                random_state=seed, batch_size=2048, n_init=5)
        model.fit(scaler.transform(features[selected]))
        labels = np.zeros(len(valid), dtype=np.uint8)
        for start in range(0, len(valid_indices), 150000):
            ids = valid_indices[start:start + 150000]
            labels[ids] = model.predict(scaler.transform(features[ids])) + 1
        centers = pd.DataFrame(
            scaler.inverse_transform(model.cluster_centers_),
            columns=[f"Band {b}" for b in bands],
            index=pd.Index(range(1, number_of_groups + 1), name="Spectral group")
        )
        all_centers[year] = centers
        print(f"\n{year} — independent clustering")
        print(f"Valid pixels: {len(valid_indices):,} / {len(valid):,} "
              f"({len(valid_indices)/len(valid):.1%})")
        print("Spectral-group centers:")
        print(centers.round(2).to_string())
        classified = labels.reshape(meta["shape"])
        im = ax.imshow(ma.masked_equal(classified[::display_step, ::display_step], 0), cmap=cmap,
                       norm=norm, interpolation="nearest")
        ax.set_title(f"{year} — independent clustering")
        ax.axis("off")
        del scene, features, valid, classified, labels
    cbar = fig.colorbar(im, ax=list(axes), ticks=range(1, 5), shrink=.75)
    cbar.set_label("Spectral group")
    fig.suptitle("Independent four-band clustering — black = unclassified; "
                 "labels are not aligned")
    plt.show()
    plt.close(fig)
    return all_centers


def cluster_spectral_groups(bands=(1,2,3,4),number_of_groups=4,sample_each_year=12000,batch_size=150000,seed=42):
    """Shared MiniBatchKMeans model for both years; 0 remains unclassified.

    Refit for each band choice; group IDs are comparable between years within
    a model, but NOT between the distinct 3-band and 4-band models.
    """

    bands=tuple(bands)
    if len(set(bands))!=len(bands) or any(b not in _BANDS for b in bands):raise ValueError("bands must be unique values from 1–4")
    scenes,meta=load_aligned_scenes()
    rng=np.random.default_rng(seed)
    X_by_year={};valid_by_year={};samples=[]
    for year,scene in zip(_YEARS,scenes):
        X,valid=_pixel_features(scene,bands)
        available=np.flatnonzero(valid)
        if len(available)<number_of_groups:raise ValueError(f"Too few valid pixels for {year}")
        selected=rng.choice(available,size=min(sample_each_year,len(available)),replace=False)
        samples.append(X[selected])
        X_by_year[year]=X;valid_by_year[year]=valid
    sample=np.concatenate(samples,axis=0)
    scaler=StandardScaler().fit(sample)
    model=MiniBatchKMeans(n_clusters=number_of_groups,random_state=seed,batch_size=2048,n_init=5)
    model.fit(scaler.transform(sample))
    maps={}
    for year in _YEARS:
        X=X_by_year[year];valid=valid_by_year[year]
        labels=np.zeros(len(valid),dtype=np.uint8)
        selected=np.flatnonzero(valid)
        for start in range(0,len(selected),batch_size):
            ids=selected[start:start+batch_size]
            labels[ids]=model.predict(scaler.transform(X[ids])).astype(np.uint8)+1
        maps[year]=labels.reshape(meta["shape"])
        print(f"  {year}: {len(selected):,} / {len(valid):,} pixels classified ({len(selected)/len(valid):.1%}) — Bands {bands}")
    centers=pd.DataFrame(scaler.inverse_transform(model.cluster_centers_),columns=[f"Band {b}" for b in bands])
    centers.index=np.arange(1,number_of_groups+1);centers.index.name="Spectral group"
    return maps,centers

def vegetation_group_colors(centers):
    """Assign display colors using an NDVI-like score at each cluster center.

    This is only a visual ordering of spectral signatures, NOT identification of
    forest, pasture, or other ecological land-cover classes. Group numbers retain
    the assignments generated by their own fitted shared model.
    """

    if "Band 3" not in centers or "Band 4" not in centers:
        raise ValueError("Color ranking requires Band 3 (red) and Band 4 (NIR).")
    if len(centers) != 4:
        raise ValueError("The four-color exploratory palette requires four groups.")
    red = centers["Band 3"].astype(float)
    nir = centers["Band 4"].astype(float)
    score = (nir - red) / (nir + red).replace(0, np.nan)
    if not np.isfinite(score.to_numpy()).all():
        raise ValueError("Cannot rank clusters with undefined red/NIR ratios.")
    order = score.sort_values(ascending=False).index.tolist()
    palette = ("#1b7837", "#5ab4ac", "#e78ac3", "#d95f0e")
    return dict(zip(order, palette))


def plot_spectral_groups(maps, centers, bands, display_step=3):
    """Show both years with stable group IDs and vegetation-informed colors."""

    if display_step < 1:
        raise ValueError("display_step must be at least 1")
    group_colors = vegetation_group_colors(centers)
    n = len(centers)
    colors = [group_colors[group] for group in range(1, n + 1)]
    cmap = ListedColormap(colors)
    cmap.set_bad("white")
    norm = BoundaryNorm(np.arange(.5, n + 1.5), cmap.N)
    fig, axes = plt.subplots(1, 2, figsize=(14, 6))
    for ax, year in zip(axes, _YEARS):
        image = ma.masked_equal(maps[year][::display_step, ::display_step], 0)
        im = ax.imshow(image, cmap=cmap, norm=norm, interpolation="nearest")
        ax.set_title(f"{year} — Bands {', '.join(map(str, bands))}")
        ax.axis("off")
    cbar = fig.colorbar(im, ax=list(axes), ticks=range(1, n + 1), shrink=.75)
    cbar.set_label("Spectral group (vegetation-informed colors)")
    fig.suptitle("White = unclassified; colors suggest relative spectral greenness, not land-cover types")
    plt.show()
    plt.close(fig)


def compare_clustering(number_of_groups=4, sample_each_year=12000):
    """Compare four- and three-band models; return three-band maps for transition plots.

    Shared models preserve group identity between years *within* a band choice.
    Distinct models have independently numbered spectral groups.
    """

    if number_of_groups != 4:
        raise ValueError("This exploratory version uses four spectral groups.")
    three_band_maps = None
    for bands in ((1, 2, 3, 4), (2, 3, 4)):
        print("\nSpectral clustering using Bands", bands)
        maps, centers = cluster_spectral_groups(
            bands=bands, number_of_groups=number_of_groups,
            sample_each_year=sample_each_year
        )
        plot_spectral_groups(maps, centers=centers, bands=bands)
        print("Spectral-group centers:")
        print(centers.round(2).to_string())
        if bands == (2, 3, 4):
            three_band_maps = maps
    return three_band_maps


def spectral_transition_table(maps):
    """Count transitions on pixels valid in both years; zero is unclassified."""

    earlier = np.asarray(maps[1986])
    later = np.asarray(maps[1999])
    if earlier.shape != later.shape:
        raise ValueError("The two classification maps must have matching shapes.")
    n = int(max(earlier.max(), later.max()))
    if n != 4:
        raise ValueError("Expected four spectral groups, numbered 1 to 4.")
    usable = (earlier > 0) & (later > 0)
    if not usable.any():
        raise ValueError("No pixels are classified in both years.")
    # Accumulate a 4 x 4 table without a large row-wise dataframe.
    indices = (earlier[usable].astype(np.int32) - 1) * n + (later[usable].astype(np.int32) - 1)
    counts = np.bincount(indices, minlength=n*n).reshape(n, n)
    return pd.DataFrame(counts, index=range(1, n+1), columns=range(1, n+1))


def plot_spectral_transitions(maps):
    """Plot row-percent transitions between shared three-band spectral groups.

    The diagonal is spectral-group persistence, not verified land-cover stability.
    0/unclassified pixels are excluded. Rows may have different counts.
    """

    counts = spectral_transition_table(maps)
    row_totals = counts.sum(axis=1)
    percentages = counts.div(row_totals.replace(0, np.nan), axis=0) * 100
    fig, ax = plt.subplots(figsize=(7.7, 6.3))
    im = ax.imshow(percentages.to_numpy(), cmap="Blues", vmin=0, vmax=100)
    ax.set_xticks(range(4), [f"Group {i}" for i in range(1, 5)])
    ax.set_yticks(range(4), [f"Group {i}" for i in range(1, 5)])
    ax.set_xlabel("1999 spectral group")
    ax.set_ylabel("1986 spectral group")
    ax.set_title("Spectral-group transitions, 1986 to 1999 (Bands 2–4)")
    for i in range(4):
        for j in range(4):
            value = percentages.iat[i, j]
            label = f"{value:.1f}%" if np.isfinite(value) else "—"
            ax.text(j, i, label, ha="center", va="center",
                    color="white" if np.isfinite(value) and value >= 55 else "black",
                    fontsize=10)
    fig.colorbar(im, ax=ax, label="Percent of 1986 group (row)", shrink=.82)
    fig.text(.5, .01,
             "Only pixels classified in both years; groups are spectral, not verified land cover.",
             ha="center", fontsize=9)
    fig.tight_layout(rect=(0, .04, 1, 1))
    plt.show()
    plt.close(fig)
