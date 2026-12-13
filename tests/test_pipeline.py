from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pandas as pd
import pytest
import requests

from src.acled_pipeline import ACLEDPipeline


def response(payload, status=200):
    result = Mock(status_code=status)
    result.json.return_value = payload
    if status >= 400:
        result.raise_for_status.side_effect = requests.HTTPError(f"HTTP {status}")
    return result


@pytest.fixture
def pipeline(tmp_path):
    result = object.__new__(ACLEDPipeline)
    result.settings = SimpleNamespace(
        acled_username="test", acled_password="test", acled_token_url="https://example.test/token",
        acled_base_url="https://example.test/data", start_date="2020-01-01", end_date="2025-03-31",
        request_timeout_s=30, countries=["Mali", "Niger"],
        data_raw_path=str(tmp_path / "raw"), data_processed_path=str(tmp_path / "processed"),
    )
    result.token = "old-access-token"
    result.refresh_token = "refresh-token"
    result.session = Mock()
    return result


def test_unauthorized_retry_uses_new_token(pipeline):
    pipeline.session.request.side_effect = [response({}, 401), response({"status": 200, "data": []})]
    pipeline.session.post.return_value = response({"access_token": "new-access-token"})
    pipeline._request_json("GET", pipeline.settings.acled_base_url, headers=pipeline._headers)
    first, second = pipeline.session.request.call_args_list
    assert first.kwargs["headers"]["Authorization"] == "Bearer old-access-token"
    assert second.kwargs["headers"]["Authorization"] == "Bearer new-access-token"
    assert pipeline.refresh_token == "refresh-token"


def test_unauthorized_without_refresh_token_reauthenticates(pipeline):
    pipeline.refresh_token = None
    pipeline.session.request.side_effect = [response({}, 401), response({"data": []})]
    pipeline.session.post.return_value = response({"access_token": "new-token"})
    pipeline._request_json("GET", pipeline.settings.acled_base_url, headers=pipeline._headers)
    assert pipeline.session.post.call_args.kwargs["data"]["grant_type"] == "password"
    assert pipeline.session.request.call_args.kwargs["headers"]["Authorization"] == "Bearer new-token"


def test_unauthorized_retry_is_bounded(pipeline):
    pipeline.session.request.side_effect = [response({}, 401), response({}, 401)]
    pipeline.session.post.return_value = response({"access_token": "new-token"})
    with pytest.raises(requests.HTTPError):
        pipeline._request_json("GET", pipeline.settings.acled_base_url, headers=pipeline._headers)
    assert pipeline.session.request.call_count == 2


def test_api_error_does_not_silently_return_partial_data(pipeline):
    pipeline._request_json = Mock(side_effect=[
        {"status": 200, "data": [{"event_id_cnty": "A"}]},
        {"status": 500, "error": "failed"},
    ])
    with pytest.raises(RuntimeError, match="page 2"):
        pipeline.fetch_country("Mali", page_size=1)


def test_pagination_accepts_numeric_string_status(pipeline):
    pipeline._request_json = Mock(side_effect=[
        {"status": "200", "data": [{"event_id_cnty": "A"}]},
        {"status": 200, "data": [{"event_id_cnty": "B"}]},
        {"status": 200, "data": []},
    ])
    result = pipeline.fetch_country("Mali", page_size=1)
    assert result["event_id_cnty"].tolist() == ["A", "B"]
    assert [call.kwargs["params"]["page"] for call in pipeline._request_json.call_args_list] == [1, 2, 3]


def test_pagination_stops_when_a_full_page_has_no_new_ids(pipeline):
    rows = [{"event_id_cnty": "A"}, {"event_id_cnty": "B"}]
    pipeline._request_json = Mock(side_effect=[
        {"status": 200, "data": rows},
        {"status": 200, "data": rows[::-1]},
        {"status": 200, "data": []},
    ])
    with pytest.raises(RuntimeError, match="page 2 for Mali"):
        pipeline.fetch_country("Mali", page_size=2)
    assert pipeline._request_json.call_count == 2


@pytest.mark.parametrize("size", [0, -1, True, "5000"])
def test_invalid_page_size_is_rejected(pipeline, size):
    with pytest.raises(ValueError, match="page_size"):
        pipeline.fetch_country("Mali", size)


@pytest.mark.parametrize("data", [None, {}, [1]])
def test_malformed_page_is_rejected(pipeline, data):
    pipeline._request_json = Mock(return_value={"status": 200, "data": data})
    with pytest.raises(RuntimeError, match="Invalid ACLED data"):
        pipeline.fetch_country("Mali")


def test_cleaning_preserves_raw_and_handles_invalid_rows(pipeline, incidents):
    raw = incidents.copy()
    raw.loc[0, "event_date"] = pd.Timestamp("2021-01-01")
    raw = raw.astype({"event_date": str, "fatalities": str})
    raw.loc[1, "event_date"] = "invalid"
    raw.loc[2, "latitude"] = 91
    raw.loc[3, "fatalities"] = "invalid"
    raw.loc[4, "fatalities"] = "-5"
    raw = pd.concat([raw, raw.iloc[[0]]], ignore_index=True)
    original = raw.copy(deep=True)
    clean = pipeline.clean_data(raw)
    pd.testing.assert_frame_equal(raw, original)
    assert clean["event_id_cnty"].tolist() == ["A", "D", "E"]
    assert clean.loc[0, "year_week"] == "2020-W53"
    assert clean["fatalities"].tolist() == [2, 0, 0]


def test_saving_uses_directories_and_refreshes_dashboard_aggregates(pipeline, incidents, tmp_path):
    raw = incidents.drop(columns=["year", "year_month"])
    pipeline.save_data(incidents, raw_df=raw)
    snapshots = list((tmp_path / "raw").glob("acled_raw_*.csv"))
    assert len(snapshots) == 1
    assert pd.read_csv(snapshots[0]).columns.tolist() == raw.columns.tolist()
    processed = tmp_path / "processed"
    assert len(pd.read_csv(processed / "acled_processed.csv")) == len(incidents)
    for name in ["monthly_total", "monthly_by_country", "monthly_by_type"]:
        saved = pd.read_csv(processed / f"{name}.csv")
        assert saved["incidents"].sum() == len(incidents)
        assert saved["fatalities"].sum() == incidents["fatalities"].sum()


def test_empty_collection_cannot_overwrite_dataset(pipeline, incidents, tmp_path):
    with pytest.raises(ValueError, match="empty dataset"):
        pipeline.save_data(incidents.iloc[:0])
    assert not (tmp_path / "processed" / "acled_processed.csv").exists()


@pytest.mark.parametrize("column", ["actor1", "country", "event_type", "year_month"])
def test_invalid_dashboard_data_cannot_replace_existing_files(pipeline, incidents, tmp_path, column):
    pipeline.save_data(incidents)
    path = tmp_path / "processed" / "acled_processed.csv"
    original = path.read_bytes()
    with pytest.raises(ValueError, match=column):
        pipeline.save_data(incidents.drop(columns=column))
    assert path.read_bytes() == original


@pytest.mark.parametrize("stage", ["write", "replace"])
@pytest.mark.parametrize("first_run", [True, False])
def test_failed_refresh_leaves_no_partial_processed_files(
    pipeline, incidents, tmp_path, monkeypatch, stage, first_run
):
    processed = tmp_path / "processed"

    def contents():
        return {path.name: path.read_bytes() for path in processed.glob("*.csv")}

    if not first_run:
        pipeline.save_data(incidents)
    original = contents()
    to_csv = pd.DataFrame.to_csv
    replace = Path.replace

    def fail_write(frame, path, **kwargs):
        if Path(path).name == "monthly_by_type.csv":
            Path(path).write_text("truncated")
            raise OSError("write failed")
        return to_csv(frame, path, **kwargs)

    def fail_replace(path, target):
        if target == processed / "monthly_by_type.csv":
            raise OSError("replace failed")
        return replace(path, target)

    if stage == "write":
        monkeypatch.setattr(pd.DataFrame, "to_csv", fail_write)
    else:
        monkeypatch.setattr(Path, "replace", fail_replace)
    with pytest.raises(OSError, match=f"{stage} failed"):
        pipeline.save_data(incidents.iloc[:2])
    assert contents() == original
    assert not [path for path in processed.iterdir() if path.is_dir()]


@pytest.mark.parametrize(("column", "value"), [
    ("country", None), ("event_type", "  "), ("year_month", None), ("event_id_cnty", ""),
])
def test_missing_group_keys_cannot_silently_exclude_incidents(pipeline, incidents, tmp_path, column, value):
    incidents.loc[0, column] = value
    with pytest.raises(ValueError, match=column):
        pipeline.save_data(incidents)
    assert not (tmp_path / "processed").exists()
