import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOKS = ROOT / "notebooks"
PROCESSED = ROOT / "data" / "processed"


def code_cell(name, marker):
    notebook = json.loads((NOTEBOOKS / name).read_text())
    return next(
        "".join(cell["source"]) for cell in notebook["cells"]
        if cell["cell_type"] == "code" and marker in "".join(cell["source"])
    )


@pytest.mark.parametrize("path", sorted(NOTEBOOKS.glob("*.ipynb")), ids=lambda path: path.name)
def test_notebook_code_compiles(path):
    notebook = json.loads(path.read_text())
    for index, cell in enumerate(notebook["cells"]):
        if cell["cell_type"] == "code":
            compile("".join(cell["source"]), f"{path.name}:cell-{index}", "exec")


def test_economic_join_is_executable_and_reproduces_saved_lags():
    expected = pd.read_csv(PROCESSED / "conflict_inflation_joined.csv")
    namespace = {
        "pd": pd,
        "df_inflation": expected[["country", "year", "inflation_pct"]],
        "acled_yearly": pd.read_csv(PROCESSED / "acled_yearly.csv"),
    }
    source = code_cell("04_economic_integration.ipynb", "# --- Join T+0")
    exec(compile(source, "economic-join", "exec"), namespace)
    actual = namespace["df_joined"].sort_values(["country", "year"]).reset_index(drop=True)
    expected = expected.sort_values(["country", "year"]).reset_index(drop=True)
    pd.testing.assert_frame_equal(actual, expected)


def test_bayesian_export_preserves_all_chains_and_draws(tmp_path):
    samples = np.linspace(-3, 2, 2000)
    namespace = {
        "pd": pd, "PROCESSED_PATH": tmp_path, "beta_samples": samples,
        "beta_mean": samples.mean(), "beta_hdi": np.quantile(samples, [0.03, 0.97]),
        "prob_pos": (samples > 0).mean() * 100, "prob_neg": (samples < 0).mean() * 100,
    }
    source = code_cell("05_bayesian_model.ipynb", "# Save posterior samples for dashboard")
    exec(compile(source, "bayesian-export", "exec"), namespace)
    saved = pd.read_csv(tmp_path / "bayesian_posterior.csv")
    np.testing.assert_allclose(saved["beta_samples"], samples)
