from pathlib import Path

import pytest

from config.settings import REPO_ROOT, get_settings


@pytest.fixture(autouse=True)
def pipeline_environment(monkeypatch):
    monkeypatch.setenv("ACLED_USERNAME", "test-user")
    monkeypatch.setenv("ACLED_PASSWORD", "test-password")
    for name in ("START_DATE", "END_DATE", "COUNTRIES", "REQUEST_TIMEOUT_S", "DATA_RAW_PATH", "DATA_PROCESSED_PATH"):
        monkeypatch.delenv(name, raising=False)


@pytest.mark.parametrize(("name", "value"), [
    ("START_DATE", "invalid"), ("END_DATE", "2020-99-99"), ("COUNTRIES", " , "),
    ("REQUEST_TIMEOUT_S", "0"), ("REQUEST_TIMEOUT_S", "-1"), ("REQUEST_TIMEOUT_S", "abc"),
])
def test_invalid_pipeline_configuration(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError):
        get_settings()


def test_reversed_collection_dates_are_rejected(monkeypatch):
    monkeypatch.setenv("START_DATE", "2025-01-01")
    monkeypatch.setenv("END_DATE", "2020-01-01")
    with pytest.raises(ValueError, match="must not be after"):
        get_settings()


def test_data_paths_are_independent_of_working_directory(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATA_RAW_PATH", "data/custom-raw")
    settings = get_settings()
    assert Path(settings.data_raw_path) == REPO_ROOT / "data" / "custom-raw"
    assert Path(settings.data_processed_path) == REPO_ROOT / "data" / "processed"


def test_pipeline_credentials_are_required(monkeypatch):
    monkeypatch.delenv("ACLED_PASSWORD", raising=False)
    with pytest.raises(RuntimeError, match="ACLED_PASSWORD"):
        get_settings()
