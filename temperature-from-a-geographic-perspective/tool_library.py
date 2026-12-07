"""Library of helper functions for exploring geographic patterns in temperature.

The functions provide monthly temperature visualizations and simple statistics
for cities in Bolivia, Canada, and Massachusetts. They support comparisons
of altitude, continentality, climate normals, and historical sunlight.
"""

from pathlib import Path

from IPython.display import display
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
CITIES = ("La Paz", "Concepción", "Vancouver", "Winnipeg")


def load_temperature_data(path="data/monthly_city_temperatures.csv"):
    """Load the supplied monthly temperature observations and verify their structure.

    Parameters
    ----------
    path : str or Path
        CSV path relative to the notebook working directory.

    Returns
    -------
    pandas.DataFrame
        One row per city and month, ordered from January to December.
    """

    data = pd.read_csv(Path(path), encoding="utf-8")
    required = {"city", "country", "month", "temperature_c"}
    if not required.issubset(data.columns):
        raise ValueError(f"Dataset must contain columns: {sorted(required)}")
    if set(data["city"]) != set(CITIES):
        raise ValueError("Dataset should include La Paz, Concepción, Vancouver and Winnipeg")
    if data.duplicated(["city", "month"]).any():
        raise ValueError("Each city should have exactly one observation per month")
    for city in CITIES:
        subset = data.loc[data["city"] == city]
        if len(subset) != 12 or set(subset["month"]) != set(MONTHS):
            raise ValueError(f"Expected all 12 months for {city}")
    data["temperature_c"] = pd.to_numeric(data["temperature_c"], errors="raise")
    data["month"] = pd.Categorical(data["month"], categories=MONTHS, ordered=True)
    return data.sort_values(["city", "month"]).reset_index(drop=True)


def show_temperature_table(data, cities):
    """Display the twelve monthly values for one or more cities in a compact table.

    Parameters
    ----------
    data : pandas.DataFrame
        Data returned by ``load_temperature_data``.
    cities : sequence of str
        City names to display, in the desired row order.
    """

    subset = data[data["city"].isin(cities)]
    pivot = subset.pivot(index="city", columns="month", values="temperature_c")
    pivot = pivot.reindex(index=list(cities), columns=list(MONTHS))
    display(pivot.rename_axis(index="City", columns="Month").round(1))


def plot_monthly_temperatures(data, cities, y_limits=None, title=None):
    """Plot monthly mean temperatures with markers and labeled axes.

    A single city creates one plot; two or more cities share the same axes so
    seasonal cycles are directly comparable. The y-axis is in degrees Celsius.

    Parameters
    ----------
    data : pandas.DataFrame
        Data returned by ``load_temperature_data``.
    cities : sequence of str
        Names of the cities to plot.
    y_limits : tuple of float, optional
        Shared lower and upper temperature limits in Celsius.
    title : str, optional
        Descriptive figure title; a default is used when omitted.
    """

    fig, ax = plt.subplots(figsize=(9, 4.5))
    for city in cities:
        subset = data[data["city"] == city].sort_values("month")
        if len(subset) != 12:
            plt.close(fig)
            raise ValueError(f"Missing monthly observations for {city}")
        ax.plot(MONTHS, subset["temperature_c"], marker="o", linewidth=2, label=city)
    ax.axhline(0, color="gray", linewidth=0.8, alpha=0.7)
    ax.set_title(title or (cities[0] if len(cities) == 1 else "Monthly temperatures"))
    ax.set_xlabel("Month")
    ax.set_ylabel("Average monthly temperature (°C)")
    if y_limits is not None:
        ax.set_ylim(*y_limits)
    ax.grid(alpha=0.2)
    if len(cities) > 1:
        ax.legend(frameon=False)
    fig.tight_layout()
    plt.show()
    plt.close(fig)


def temperature_summary(data, cities):
    """Calculate mean monthly temperature and the annual monthly-temperature range.

    The mean is the unweighted average of the twelve monthly temperatures,
    matching the exercise's calculation. The range is highest minus lowest
    monthly temperature, not the difference between daily extremes.

    Returns
    -------
    pandas.DataFrame
        Mean, minimum, maximum, and range for the requested cities (°C).
    """

    subset = data[data["city"].isin(cities)]
    summary = subset.groupby("city", observed=True)["temperature_c"].agg(
        mean_temperature_c="mean", min_temperature_c="min", max_temperature_c="max"
    ).reindex(list(cities))
    summary["range_c"] = summary["max_temperature_c"] - summary["min_temperature_c"]
    return summary.round(2).rename_axis(index="City")


def compare_lapse_rate(
    elevation_high_m, elevation_low_m,
    temp_at_high_elevation_c, temp_at_low_elevation_c,
    lapse_rate=6.4,
):
    """Compare an observed temperature difference with the assumed lapse-rate estimate.

    The parameter names distinguish temperatures by the city's elevation,
    not by whether the temperature itself is high or low. Enter elevations
    researched and mean annual temperatures calculated in the activity.
    The assumed lapse rate is a decrease of 6.4 °C per 1000 m.
    This is an explanatory comparison, not a prediction of either city's climate.

    Returns
    -------
    dict
        Elevation difference, observed cooler-minus-warmer temperature gap,
        and the lapse-rate-based expected difference, with units in keys.
    """

    elevation_difference_m = elevation_high_m - elevation_low_m
    observed_difference_c = temp_at_low_elevation_c - temp_at_high_elevation_c
    expected_difference_c = (elevation_difference_m / 1000.0) * lapse_rate
    return {
        "elevation_difference_m": elevation_difference_m,
        "observed_temperature_difference_c": observed_difference_c,
        "lapse_rate_estimate_c": expected_difference_c,
    }


def count_below_freezing_months(data, cities, threshold_c=0):
    """Count months whose listed average temperature is below freezing.

    The default threshold is 0 °C; temperatures exactly equal to 0 °C are not
    counted as below freezing. Returns a Series indexed by city.
    """

    subset = data[data["city"].isin(cities)]
    counts = (subset["temperature_c"] < threshold_c).groupby(subset["city"]).sum()
    return counts.reindex(list(cities)).astype(int).rename("Months below 0 °C")


def display_reference_image(path, width=7, max_height=9):
    """Display an entire reference map or diagram without cropping.

    The image's original aspect ratio is preserved. Width and maximum height
    are specified in inches. This function is intended for local images in
    the module's data folder and works without an internet connection.

    Parameters
    ----------
    path : str or Path
        Path to a local image (PNG or JPEG).
    width : float, optional
        Preferred figure width in inches.
    max_height : float, optional
        Maximum figure height in inches, preventing excessively tall images.
    """

    from PIL import Image

    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(
            f"Reference image not found: {path}. "
            "Place the image in the module's data folder."
        )
    if width <= 0 or max_height <= 0:
        raise ValueError("width and max_height must be positive")
    with Image.open(path) as source:
        image = np.asarray(source.convert("RGB"))
    height_px, width_px = image.shape[:2]
    aspect = height_px / width_px
    figure_height = min(width * aspect, max_height)
    figure_width = figure_height / aspect
    fig = plt.figure(figsize=(figure_width, figure_height), facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1], frameon=False)
    ax.imshow(image, interpolation="nearest", aspect="equal")
    ax.set_xlim(-0.5, width_px - 0.5)
    ax.set_ylim(height_px - 0.5, -0.5)
    ax.set_axis_off()
    plt.show()
    plt.close(fig)


# ---------------------------------------------------------------------------
# NOAA monthly climate normals
# ---------------------------------------------------------------------------


def load_climate_normals(path="data/climate_normals_worcester_boston.csv"):
    """Load NOAA published 30-year monthly mean-temperature normals.

    The three series are Worcester 1981-2010, Worcester 1991-2020, and Boston
    1991-2020. Fahrenheit values are retained from the source; the Celsius
    conversion is computed for plotting and comparison. Normals describe
    typical conditions over a 30-year period, not weather in one year.

    Returns
    -------
    pandas.DataFrame
        Long-format monthly records with temperature in both units.
    """

    df = pd.read_csv(path)
    needed = {"city", "station_id", "normal_period", "month", "month_name", "average_temperature_f"}
    if not needed.issubset(df.columns):
        raise ValueError(f"Expected CSV columns {sorted(needed)}")
    if df.duplicated(["city", "normal_period", "month"]).any():
        raise ValueError("Duplicate station-period-month records")
    expected = {("Worcester", "1981-2010"), ("Worcester", "1991-2020"),
                ("Boston", "1991-2020")}
    actual = set(zip(df.city, df.normal_period))
    if actual != expected or any(len(group) != 12 or set(group.month) != set(range(1, 13))
                                 for _, group in df.groupby(["city", "normal_period"])):
        raise ValueError("Expected twelve monthly records for each of the three NOAA series")
    df["average_temperature_f"] = pd.to_numeric(df["average_temperature_f"], errors="raise")
    df["average_temperature_c"] = (df["average_temperature_f"] - 32) * (5 / 9)
    return df.sort_values(["city", "normal_period", "month"]).reset_index(drop=True)


def show_climate_normals_table(normals, city, period, units="F"):
    """Display twelve published NOAA monthly temperature normals for one station/period.

    Parameters
    ----------
    normals : pandas.DataFrame
        Output of ``load_climate_normals``.
    city, period : str
        Station city and 30-year period.
    units : str
        ``'F'`` for published Fahrenheit or ``'C'`` for converted Celsius.
    """

    if units not in ("F", "C"):
        raise ValueError("units must be 'F' or 'C'")
    subset = normals.loc[(normals.city == city) & (normals.normal_period == period)]
    if len(subset) != 12:
        raise ValueError(f"Missing series for {city}, {period}")
    field = "average_temperature_f" if units == "F" else "average_temperature_c"
    display(pd.DataFrame({"Month": subset.month_name.to_list(),
                          f"Mean temperature (°{units})": subset[field].round(1).to_list()}))


def climate_normals_summary(normals, city, period):
    """Return the annual mean, monthly range, and months below freezing.

    As in the spreadsheet exercise, the annual mean is the unweighted mean
    of twelve monthly normals; a day-weighted annual mean can differ slightly.
    The range is warmest minus coldest monthly normal, not daily extremes.
    """

    subset = normals.loc[(normals.city == city) & (normals.normal_period == period)]
    if len(subset) != 12:
        raise ValueError(f"Missing series for {city}, {period}")
    values = subset.average_temperature_f
    return pd.DataFrame([{
        "city": city, "period": period,
        "mean_temperature_f": round(values.mean(), 2),
        "range_f": round(values.max() - values.min(), 2),
        "months_below_32_f": int((values < 32).sum()),
    }])


def plot_climate_normals(normals, series, title=None, units="C", y_limits=None):
    """Plot one or more monthly NOAA climate-normal series with consistent axes.

    Parameters
    ----------
    normals : pandas.DataFrame
        Output of ``load_climate_normals``.
    series : sequence of tuple(str, str)
        ``(city, period)`` pairs to plot, such as ``('Worcester', '1991-2020')``.
    title : str, optional
        Figure title; descriptive default used if omitted.
    units : {'C', 'F'}
        Temperature unit for plotted values; Celsius is used by default.
    y_limits : tuple, optional
        Explicit limits to standardize comparisons.
    """

    if units not in ("C", "F"):
        raise ValueError("units must be 'C' or 'F'")
    if not series:
        raise ValueError("Provide at least one city-period pair")
    column = "average_temperature_c" if units == "C" else "average_temperature_f"
    fig, ax = plt.subplots(figsize=(9, 4.7))
    for city, period in series:
        subset = normals.loc[(normals.city == city) & (normals.normal_period == period)].sort_values("month")
        if len(subset) != 12:
            plt.close(fig)
            raise ValueError(f"Missing series: {city} {period}")
        ax.plot(MONTHS, subset[column].to_numpy(), marker="o", linewidth=2,
                label=f"{city} ({period})")
    ax.set_title(title or "Monthly average temperature normals")
    ax.set_xlabel("Month")
    ax.set_ylabel(f"Average monthly temperature (°{units})")
    if y_limits is not None:
        ax.set_ylim(*y_limits)
    ax.axhline(0 if units == "C" else 32, linewidth=0.8, color="gray", alpha=0.7)
    ax.grid(alpha=0.2)
    if len(series) > 1:
        ax.legend(frameon=False)
    fig.tight_layout()
    plt.show()
    plt.close(fig)


# ---------------------------------------------------------------------------
# USNO sunrise, solar noon, and sunset times
# ---------------------------------------------------------------------------


def load_sunlight_data(path="data/sunlight_times_2020.csv"):
    """Load historical local sunlight times calculated using the USNO service.

    The prepared data contain four cities on January 15 and July 15, 2020.
    All displayed times are local clock times for the city and date, with
    historical daylight-saving time accounted for in the source data.
    """

    df = pd.read_csv(path, dtype={"sunrise": str, "solar_noon": str,
                                      "sunset": str, "daylength": str})
    required = {"city", "date", "sunrise", "solar_noon", "sunset", "daylength"}
    if not required.issubset(df.columns):
        raise ValueError(f"Expected CSV columns {sorted(required)}")
    if len(df) != 8 or df.duplicated(["city", "date"]).any():
        raise ValueError("Expected eight unique city-date records")
    return df


def show_sunlight_table(sunlight, date, show_daylength=False):
    """Display sunrise, solar noon, and sunset for the specified historical date.

    Daylength is hidden by default so students can calculate it themselves
    before checking their values. Data are shown as local civil times (24-hour).
    """

    rows = sunlight.loc[sunlight.date == date].set_index("city")
    rows = rows.reindex(["La Paz", "Vancouver", "Winnipeg", "Worcester"])
    if rows.isna().any(axis=None):
        raise ValueError(f"Missing city data for {date}")
    cols = ["sunrise", "solar_noon", "sunset"]
    if show_daylength:
        cols.append("daylength")
    display(rows[cols].rename(columns={"sunrise":"Sunrise", "solar_noon":"Solar noon",
                                      "sunset":"Sunset", "daylength":"Daylength"})
            .rename_axis(index="City"))



def load_colorado_stations(path="data/colorado_temperature_elevation.csv"):
    """Load NOAA 1991-2020 annual temperature normals for Colorado stations.

    Each row is one station. Temperature is in degrees Celsius; elevation is
    in meters. All stations with valid values are retained, including those
    NOAA flags as estimated (E).
    """

    stations = pd.read_csv(Path(path))
    needed = {"station_id", "elevation_m", "annual_mean_temp_c"}
    if not needed.issubset(stations.columns):
        raise ValueError(f"Missing required columns: {sorted(needed - set(stations.columns))}")
    if stations[list(needed)].isna().any().any():
        raise ValueError("Missing station IDs, elevations, or temperatures")
    if stations["station_id"].duplicated().any():
        raise ValueError("Station IDs must be unique")
    return stations


def plot_temperature_elevation(stations, show_regression=False):
    """Plot annual mean temperature against station elevation in Colorado.

    Parameters
    ----------
    stations : pandas.DataFrame
        Data returned by ``load_colorado_stations``.
    show_regression : bool
        If True, add the least-squares regression line and report its slope
        (degrees Celsius per 1,000 meters) and R-squared.
    """

    x = stations["elevation_m"].to_numpy(dtype=float)
    y = stations["annual_mean_temp_c"].to_numpy(dtype=float)
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.scatter(x, y, s=24, alpha=0.65)
    ax.set_xlabel("Elevation (m)")
    ax.set_ylabel("1991–2020 mean annual temperature (°C)")
    ax.set_title("Colorado weather stations: temperature and elevation")
    ax.grid(alpha=0.2)
    if show_regression:
        slope, intercept = np.polyfit(x, y, 1)
        x_line = np.array([x.min(), x.max()])
        ax.plot(x_line, intercept + slope * x_line, color="darkorange", linewidth=2,
                label="Linear regression")
        ax.legend(frameon=False)
        r_squared = float(np.corrcoef(x, y)[0, 1] ** 2)
    fig.tight_layout()
    plt.show()
    plt.close(fig)
    if show_regression:
        print(f"Regression slope: {slope * 1000:.2f} °C per 1,000 m")
        print(f"R²: {r_squared:.2f}")
