"""Numerical helpers shared by the dashboards."""

import numpy as np


def fit_linear_trend(values):
    """Fit equally spaced observations, including constant and single-point series."""
    y = np.asarray(values, dtype=float)
    if y.ndim != 1 or y.size == 0 or not np.isfinite(y).all():
        raise ValueError("A non-empty, finite series is required.")
    if y.size == 1 or np.all(y == y[0]):
        return 0.0, float(y[0]), 1.0
    x = np.arange(y.size)
    slope, intercept = np.polyfit(x, y, 1)
    residuals = np.sum((y - (intercept + slope * x)) ** 2)
    total = np.sum((y - np.mean(y)) ** 2)
    return float(slope), float(intercept), float(1 - residuals / total)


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
