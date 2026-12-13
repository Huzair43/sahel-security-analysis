import numpy as np
import pandas as pd
import pytest

from src.analysis import fit_linear_trend, monthly_counts, monthly_trend, posterior_histogram


@pytest.mark.parametrize("values", [[5], [5, 5, 5]])
def test_constant_trends_are_finite(values):
    assert fit_linear_trend(values) == (0.0, 5.0, 1.0)


def test_linear_trend():
    slope, intercept, score = fit_linear_trend([2, 5, 8, 11])
    assert slope == pytest.approx(3)
    assert intercept == pytest.approx(2)
    assert score == pytest.approx(1)


def test_symmetric_incident_counts_have_no_spurious_direction():
    slope, intercept, score = fit_linear_trend([1, 0, 1])
    assert slope == 0
    assert intercept == pytest.approx(2 / 3)
    assert score == 0


@pytest.mark.parametrize("values", [[], [1, float("nan")], [float("inf")]])
def test_invalid_trends_are_rejected(values):
    with pytest.raises(ValueError):
        fit_linear_trend(values)


def test_projection_is_nonnegative_and_does_not_change_the_fit():
    totals = pd.DataFrame({
        "year_month_dt": pd.date_range("2023-10-01", periods=3, freq="MS"),
        "incidents": [8, 6, 4],
    })
    trend = monthly_trend(totals.iloc[::-1])
    assert trend.slope == pytest.approx(-2)
    assert trend.r_squared == pytest.approx(1)
    np.testing.assert_allclose(trend.observations["linear_trend"], [8, 6, 4])
    np.testing.assert_allclose(trend.observations["roll_3"], [8, 7, 6])
    assert trend.projection.index.equals(pd.date_range("2024-01-01", periods=6, freq="MS"))
    assert trend.projection.tolist() == pytest.approx([2, 0, 0, 0, 0, 0])
    assert (trend.projection >= 0).all()


def test_single_month_has_no_projection_or_fit_score(incidents):
    trend = monthly_trend(monthly_counts(incidents.iloc[:1]))
    assert trend.projection.empty
    assert trend.r_squared is None


def test_constant_months_have_a_flat_baseline_without_a_fit_score(incidents):
    trend = monthly_trend(monthly_counts(incidents.iloc[-2:]))
    assert trend.projection.tolist() == [1] * 6
    assert trend.r_squared is None


def test_hdi_density_uses_full_posterior_normalization():
    samples = np.linspace(-5, 5, 1001)
    _, widths, density, hdi_density = posterior_histogram(samples, -4, 4)
    assert np.sum(widths * density) == pytest.approx(1)
    assert np.sum(widths * hdi_density) == pytest.approx(np.mean((samples >= -4) & (samples <= 4)))
    assert np.all(hdi_density <= density)
