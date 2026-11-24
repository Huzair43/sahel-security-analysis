import numpy as np
import pytest

from src.analysis import fit_linear_trend, posterior_histogram


@pytest.mark.parametrize("values", [[5], [5, 5, 5]])
def test_constant_trends_are_finite(values):
    assert fit_linear_trend(values) == (0.0, 5.0, 1.0)


def test_linear_trend():
    slope, intercept, score = fit_linear_trend([2, 5, 8, 11])
    assert slope == pytest.approx(3)
    assert intercept == pytest.approx(2)
    assert score == pytest.approx(1)


@pytest.mark.parametrize("values", [[], [1, float("nan")], [float("inf")]])
def test_invalid_trends_are_rejected(values):
    with pytest.raises(ValueError):
        fit_linear_trend(values)


def test_hdi_density_uses_full_posterior_normalization():
    samples = np.linspace(-5, 5, 1001)
    _, widths, density, hdi_density = posterior_histogram(samples, -4, 4)
    assert np.sum(widths * density) == pytest.approx(1)
    assert np.sum(widths * hdi_density) == pytest.approx(np.mean((samples >= -4) & (samples <= 4)))
    assert np.all(hdi_density <= density)
