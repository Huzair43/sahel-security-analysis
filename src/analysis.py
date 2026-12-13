"""Numerical helpers shared by the dashboards."""

from dataclasses import dataclass

import numpy as np
import pandas as pd


def monthly_counts(df: pd.DataFrame, group: str | None = None) -> pd.DataFrame:
    """Align the selected series from the first to the last month with a record."""
    keys = ["year_month", group] if group else ["year_month"]
    counts = df.groupby(keys, observed=True).agg(
        incidents=("event_id_cnty", "count"), fatalities=("fatalities", "sum")
    )
    if not counts.empty:
        months = pd.period_range(
            df["year_month"].min(), df["year_month"].max(), freq="M", name="year_month"
        ).astype(str)
        index = months
        if group:
            groups = counts.index.get_level_values(group).unique().sort_values()
            index = pd.MultiIndex.from_product([months, groups], names=keys)
        counts = counts.reindex(index, fill_value=0)

    frame = counts.reset_index()
    frame["year_month_dt"] = pd.to_datetime(frame["year_month"], format="%Y-%m")
    return frame


def fit_linear_trend(values):
    """Fit equally spaced observations, including constant and single-point series."""
    y = np.asarray(values, dtype=float)
    if y.ndim != 1 or y.size == 0 or not np.isfinite(y).all():
        raise ValueError("A non-empty, finite series is required.")
    if y.size == 1 or np.all(y == y[0]):
        return 0.0, float(y[0]), 1.0
    # Centering the month indices keeps a zero slope exact for symmetric counts.
    x = np.arange(y.size, dtype=float)
    centered = x - x.mean()
    slope = (centered @ y) / (centered @ centered)
    intercept = y.mean() - slope * x.mean()
    residuals = np.sum((y - (intercept + slope * x)) ** 2)
    total = np.sum((y - np.mean(y)) ** 2)
    return float(slope), float(intercept), float(1 - residuals / total)


@dataclass(frozen=True)
class MonthlyTrend:
    observations: pd.DataFrame
    projection: pd.Series
    slope: float
    r_squared: float | None


def monthly_trend(totals: pd.DataFrame) -> MonthlyTrend:
    """Fit monthly counts, preserving the fitted line and bounding projected counts at zero."""
    observations = totals.sort_values("year_month_dt").reset_index(drop=True)
    counts = observations["incidents"]
    slope, intercept, score = fit_linear_trend(counts)
    observations["linear_trend"] = intercept + slope * np.arange(len(counts))
    for window in (3, 6, 12):
        observations[f"roll_{window}"] = counts.rolling(window, min_periods=1).mean()

    # One observation cannot establish a trend. R² also needs variation in the data.
    horizon = 6 if len(counts) > 1 else 0
    future = pd.date_range(
        observations["year_month_dt"].iloc[-1] + pd.offsets.MonthBegin(),
        periods=horizon, freq="MS",
    )
    estimates = intercept + slope * (len(counts) + np.arange(horizon))
    projection = pd.Series(np.maximum(estimates, 0), index=future)
    return MonthlyTrend(observations, projection, slope, score if counts.nunique() > 1 else None)


def posterior_histogram(samples, hdi_low, hdi_high, bins=100):
    """Use common bins and normalization for the full posterior and its HDI."""
    values = np.asarray(samples, dtype=float)
    if values.ndim != 1 or values.size == 0 or not np.isfinite(values).all():
        raise ValueError("Non-empty, finite posterior samples are required.")
    counts, edges = np.histogram(values, bins=bins)
    hdi_counts, _ = np.histogram(values[(values >= hdi_low) & (values <= hdi_high)], bins=edges)
    widths = np.diff(edges)
    centers = edges[:-1] + widths / 2
    normalizer = values.size * widths
    return centers, widths, counts / normalizer, hdi_counts / normalizer
