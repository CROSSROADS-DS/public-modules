"""PRISM precipitation exploration tools for the CROSSROADS module.

Data files should be located in ./data/ alongside the notebook.
The color palette reserves blue/orange for wet/dry extremes and uses
separate series colors for trailing averages and location comparisons.
"""

from pathlib import Path
import calendar
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from IPython.display import display

MONTHS = list(calendar.month_name)[1:]
SEASON_MONTHS = [1, 4, 7, 10]  # Winter, spring, summer, fall
LOCATION_LABELS = {"worcester": "Worcester County point", 
                   "berkshire": "Berkshire County point", 
                   "marion": "Marion County point"}
DATA_DIR = Path("data")

# Shared colors for consistent interpretation across the module.
WET_COLOR = "#1f77b4"   # Blue
DRY_COLOR = "#ff7f0e"   # Orange
SERIES_COLORS = [
    "#2ca02c",  # Green
    "#9467bd",  # Purple
    "#8c564b",  # Brown
    "#e377c2",  # Pink
    "#17becf",  # Cyan
]

plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 105})


def _label(location):
    """Return a readable geographical label for a location identifier.
    
    Unknown identifiers are formatted in title case."""

    return LOCATION_LABELS.get(location.lower(), location.title())


def _read_prism(path):
    """Read a PRISM CSV export, locating its data header automatically.
    
    Raise an informative error for missing files or precipitation columns."""

    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Missing PRISM data: {path}")
    with path.open(encoding="utf-8-sig") as stream:
        header = next((i for i, line in enumerate(stream) if line.strip().startswith("Date,")), None)
    if header is None:
        raise ValueError(f"No data header in {path}")
    frame = pd.read_csv(path, skiprows=header)
    if "ppt (inches)" not in frame:
        raise ValueError(f"Expected 'ppt (inches)' column in {path}")
    return frame


def _load(location, data_dir=DATA_DIR):
    """Load monthly precipitation observations and 1991–2020 monthly normals.
    
    The named location selects two CSV files in the data directory.
    Returns a monthly DataFrame and a Series of twelve normals (inches)."""

    location = location.lower()
    directory = Path(data_dir)
    monthly = _read_prism(directory / f"{location}_monthly_189501_202512.csv")
    normals = _read_prism(directory / f"{location}_30year_monthly_normals.csv")
    monthly = monthly.rename(columns={"ppt (inches)": "ppt"})
    monthly["date"] = pd.to_datetime(monthly["Date"], format="%Y-%m")
    monthly["year"] = monthly["date"].dt.year
    monthly["month"] = monthly["date"].dt.month
    monthly["ppt"] = pd.to_numeric(monthly["ppt"], errors="raise")
    monthly = monthly.sort_values("date")
    if monthly["date"].duplicated().any():
        raise ValueError("Duplicate monthly dates")
    normals = normals.rename(columns={"Date": "month_name", "ppt (inches)": "ppt"})
    normals["ppt"] = pd.to_numeric(normals["ppt"], errors="raise")
    monthly_normals = normals.set_index("month_name")["ppt"].reindex(MONTHS)
    if monthly_normals.isna().any():
        raise ValueError("Missing one or more official monthly normals")
    return monthly, monthly_normals


def _annual(monthly):
    """Aggregate monthly precipitation to annual totals.
    
    Only years containing all twelve monthly observations are returned."""

    grouped = monthly.groupby("year")["ppt"].agg(["sum", "count"])
    return grouped.loc[grouped["count"] == 12, "sum"].rename("ppt")


def _historical_month(monthly, month, start_year=None, end_year=None):
    """Extract the precipitation history for a calendar month.
    
    Optional start and end years restrict the selected interval."""

    subset = monthly.loc[monthly["month"] == month, ["year", "ppt"]].copy()
    if start_year is not None:
        subset = subset[subset["year"] >= start_year]
    if end_year is not None:
        subset = subset[subset["year"] <= end_year]
    if subset.empty:
        raise ValueError("No observations for the selected month and period")
    return subset.set_index("year")["ppt"].sort_index()


def plot_monthly_vs_normal(location, year=2021):
    """Plot one year of monthly precipitation beside official 1991–2020 normals.
    
    Return a table containing the observed and normal monthly values."""

    monthly, normals = _load(location)
    observed = monthly.loc[monthly["year"] == year].set_index("month")["ppt"].reindex(range(1, 13))
    if observed.isna().any():
        raise ValueError(f"Incomplete data for {year}")
    fig, ax = plt.subplots(figsize=(9.6, 4.3))
    ax.plot(range(1, 13), observed.values, "o-", color=SERIES_COLORS[0], lw=2, label=str(year))
    ax.plot(range(1, 13), normals.values, "o-", color=SERIES_COLORS[1], lw=2, label="1991–2020 normal")
    ax.set(xticks=range(1, 13), xticklabels=[m[:3] for m in MONTHS],
           ylabel="Monthly precipitation (in)", title=f"{_label(location)}: {year} vs. 1991–2020 normals")
    ax.grid(axis="y", alpha=.2); ax.legend(); fig.tight_layout(); plt.show()
    return pd.DataFrame({"month": MONTHS, "normal_in": normals.values, "observed_in": observed.values})


def plot_historical_month(location, month=7, end_year=2021, highlight_year=2021):
    """Plot the historical precipitation series for one calendar month.
    
    Optionally mark one year, and return the selected time series."""

    monthly, _ = _load(location)
    series = _historical_month(monthly, month, end_year=end_year)
    fig, ax = plt.subplots(figsize=(9.6, 4.1))
    ax.plot(series.index, series.values, lw=1.25, label="Observed")
    if highlight_year in series.index:
        ax.scatter([highlight_year], [series.loc[highlight_year]], s=65, zorder=4,
                   label=f"{highlight_year}: {series.loc[highlight_year]:.2f} in")
    ax.set(xlabel="Year", ylabel="Precipitation (in)",
           title=f"{_label(location)}: {MONTHS[month-1]} precipitation through {end_year}")
    ax.grid(axis="y", alpha=.2); ax.legend(); fig.tight_layout(); plt.show()
    return series


def plot_four_month_histories(location, end_year=2021, highlight_year=2021):
    """Show precipitation histories for January, April, July, and October.
    
    Highlight a selected year in each of the four panels."""

    monthly, _ = _load(location)
    fig, axes = plt.subplots(2, 2, figsize=(11.3, 7), constrained_layout=True, sharex=True)
    for ax, month in zip(axes.flat, SEASON_MONTHS):
        series = _historical_month(monthly, month, end_year=end_year)
        ax.plot(series.index, series.values, color=SERIES_COLORS[0], lw=1.1)
        if highlight_year in series.index:
            ax.scatter([highlight_year], [series.loc[highlight_year]], color="0.25", s=22, zorder=3) #dark gray
        ax.set(title=MONTHS[month-1], ylabel="Precipitation (in)")
        ax.grid(axis="y", alpha=.2)
    fig.suptitle(f"{_label(location)}: seasonal-month histories through {end_year}")
    plt.show()


def rank_extremes(location, period="annual", month=7, wettest=True, top_n=3,
                  start_year=1895, end_year=2025):
    """Rank wettest or driest years for annual or monthly precipitation.
    
    Return a table of the top observations within the chosen year range."""

    monthly, _ = _load(location)
    if period == "annual":
        series = _annual(monthly)
        period_label = "Annual"
    elif period == "monthly":
        series = _historical_month(monthly, month)
        period_label = MONTHS[month - 1]
    else:
        raise ValueError("period must be 'annual' or 'monthly'")
    series = series.loc[(series.index >= start_year) & (series.index <= end_year)]
    selected = series.sort_values(ascending=not wettest).head(top_n)
    return pd.DataFrame({"rank": range(1, len(selected)+1), "year": selected.index,
                         "precipitation_in": selected.values, "period": period_label})


def plot_seasonal_extremes(location, wettest=True, top_n=3, start_year=1895, end_year=2025):
    """Plot the wettest or driest years for four representative months.
    
    Blue denotes wet extremes and orange denotes dry extremes."""

    fig, axes = plt.subplots(2, 2, figsize=(10.2, 7.1), constrained_layout=True)
    results = []
    for ax, month in zip(axes.flat, SEASON_MONTHS):
        ranked = rank_extremes(location, period="monthly", month=month, wettest=wettest,
                               top_n=top_n, start_year=start_year, end_year=end_year)
        results.append(ranked)
        labels = ranked["year"].astype(str)
        ax.bar(labels, ranked["precipitation_in"], color=WET_COLOR if wettest else DRY_COLOR)
        ax.set(title=MONTHS[month-1], ylabel="Precipitation (in)")
        ax.grid(axis="y", alpha=.18)
        for i, value in enumerate(ranked["precipitation_in"]):
            ax.text(i, value, f" {value:.2f}", ha="center", va="bottom", fontsize=9)
        ax.set_ylim(0, max(0.1, ranked["precipitation_in"].max()) * 1.2)
    fig.suptitle(f"{_label(location)}: {top_n} {'wettest' if wettest else 'driest'} observations, {start_year}–{end_year}")
    plt.show()
    return pd.concat(results, ignore_index=True)


def compare_extremes_to_normals(location, period="annual", month=7, wettest=True, top_n=3,
                                start_year=1991, end_year=2020):
    """Compare ranked precipitation extremes with official 1991–2020 normals.
    
    Return differences in inches and percentage terms."""

    if (start_year, end_year) != (1991, 2020):
        raise ValueError("Official-normal comparison here is restricted to 1991–2020")
    _, normals = _load(location)
    ranked = rank_extremes(location, period=period, month=month, wettest=wettest,
                           top_n=top_n, start_year=start_year, end_year=end_year)
    baseline = normals.sum() if period == "annual" else normals.iloc[month-1]
    ranked["1991_2020_normal_in"] = float(baseline)
    ranked["difference_in"] = ranked["precipitation_in"] - baseline
    ranked["percent_difference"] = 100 * ranked["difference_in"] / baseline
    return ranked


def plot_running_averages(location, period="annual", month=7, windows=(10, 30)):
    """Plot observed precipitation and trailing averages for selected window lengths.
    
    The first windows use green, purple, and subsequent series colors.
    Return the original annual or monthly time series."""

    monthly, normals = _load(location)
    series = _annual(monthly) if period == "annual" else _historical_month(monthly, month)
    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.set_prop_cycle(color=SERIES_COLORS)
    ax.plot(series.index, series.values, color="0.7", linewidth=1.0, label="Observed")
    for window in windows:
        smoothed = series.rolling(window, min_periods=window).mean()
        ax.plot(smoothed.index, smoothed, lw=2, label=f"{window}-year trailing average")
    normal = normals.sum() if period == "annual" else normals.iloc[month-1]
    ax.axhline(normal, ls="--", lw=1.2, color="0.25", label="1991–2020 official normal")
    ax.set(xlabel="Year", ylabel="Precipitation (in)",
           title=f"{_label(location)}: {'annual' if period == 'annual' else MONTHS[month-1]} precipitation and running averages")
    ax.grid(axis="y", alpha=.2); ax.legend(fontsize=9); fig.tight_layout(); plt.show()
    return series


def plot_seasonal_running_averages(location, windows=(10, 30)):
    """Compare trailing precipitation averages for four calendar months.
    
    Use consistent series colors across all four panels."""

    monthly, normals = _load(location)
    fig, axes = plt.subplots(2, 2, figsize=(11.5, 7.7), constrained_layout=True, sharex=True)
    for ax, month in zip(axes.flat, SEASON_MONTHS):
        ax.set_prop_cycle(color=SERIES_COLORS)
        series = _historical_month(monthly, month)
        ax.plot(series.index, series.values, color="0.75", linewidth=.9, label="Observed")
        for window in windows:
            ax.plot(series.index, series.rolling(window, min_periods=window).mean(),
                    lw=1.8, label=f"{window}-year average")
        ax.axhline(normals.iloc[month-1], color="0.3", ls="--", lw=1.1,
                   label="1991–2020 normal")
        ax.set(title=MONTHS[month-1], ylabel="Precipitation (in)")
        ax.grid(axis="y", alpha=.17)
    handles, labels = axes.flat[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=4, bbox_to_anchor=(.5,-.025), fontsize=9)
    fig.suptitle(f"{_label(location)}: precipitation across four seasons")
    plt.show()


def compare_predictions(location, train_end=2000, test_end=2025):
    """Compare two basic annual-precipitation predictions on held-out years.
    
    Return year-by-year results and mean absolute errors; this optional
    legacy helper is not required by the current main investigation."""

    monthly, _ = _load(location)
    series = _annual(monthly)
    train = series.loc[series.index <= train_end]
    test = series.loc[(series.index > train_end) & (series.index <= test_end)]
    if len(train) < 10 or len(test) < 2:
        raise ValueError("Need at least 10 training years and 2 test years")
    average_prediction = np.full(len(test), train.mean())
    slope, intercept = np.polyfit(train.index.to_numpy(dtype=float), train.to_numpy(), 1)
    reg_prediction = slope * test.index.to_numpy(dtype=float) + intercept
    result = pd.DataFrame({"observed": test.values, "historical_mean": average_prediction,
                           "linear_regression": reg_prediction}, index=test.index)
    result.index.name = "year"
    fig, ax = plt.subplots(figsize=(10, 4.6))
    ax.plot(train.index, train.values, color="0.80", lw=1.1, label="Training observations")
    ax.plot(test.index, result["observed"], "o-", lw=1.4, label="Held-out observations")
    ax.plot(test.index, result["historical_mean"], lw=2, label="Historical-mean prediction")
    ax.plot(test.index, result["linear_regression"], lw=2, label="Regression prediction")
    ax.axvline(train_end + .5, color="0.35", ls="--", lw=1)
    ax.set(title=f"{_label(location)}: predicting annual precipitation", xlabel="Year",
           ylabel="Annual precipitation (in)")
    ax.grid(axis="y", alpha=.2); ax.legend(fontsize=9); fig.tight_layout(); plt.show()
    mae = pd.DataFrame({"model": ["Historical average", "Linear regression"],
                        "test_MAE_inches": [np.abs(result["observed"]-result["historical_mean"]).mean(),
                                            np.abs(result["observed"]-result["linear_regression"]).mean()]})
    return result, mae.round(2)


def plot_location_trends(locations=("worcester", "berkshire"), window=30):
    """Compare trailing annual-precipitation averages across locations.
    
    Return a table of aligned observed annual totals."""

    fig, ax = plt.subplots(figsize=(10, 4.7))
    ax.set_prop_cycle(color=SERIES_COLORS)
    tables = []
    for location in locations:
        monthly, _ = _load(location)
        annual = _annual(monthly)
        tables.append(annual.rename(location))
        ax.plot(annual.index, annual.rolling(window, min_periods=window).mean(),
                lw=2, label=f"{_label(location)} ({window}-year avg)")
    ax.set(xlabel="Year", ylabel="Annual precipitation (in)",
           title=f"Multi-location precipitation: {window}-year trailing averages")
    ax.grid(axis="y", alpha=.2); ax.legend(); fig.tight_layout(); plt.show()
    return pd.concat(tables, axis=1, join="inner")


def plot_location_relationship(location_a="worcester", location_b="berkshire"):
    """Plot paired annual precipitation anomalies for two locations.
    
    Return the aligned anomalies and their Pearson correlation."""
    
    annuals = {}
    for location in (location_a, location_b):
        monthly, normals = _load(location)
        annuals[location] = _annual(monthly) - float(normals.sum())
    frame = pd.concat(annuals, axis=1, join="inner").dropna()
    fig, ax = plt.subplots(figsize=(6.3, 5.4))
    ax.scatter(frame[location_a], frame[location_b], alpha=.55, s=28)
    ax.axhline(0, lw=.8, color="0.5"); ax.axvline(0, lw=.8, color="0.5")
    ax.set(xlabel=f"{_label(location_a)} annual anomaly (in)",
           ylabel=f"{_label(location_b)} annual anomaly (in)",
           title="Do unusually wet or dry years coincide?")
    ax.grid(alpha=.15); fig.tight_layout(); plt.show()
    return frame, frame[location_a].corr(frame[location_b])