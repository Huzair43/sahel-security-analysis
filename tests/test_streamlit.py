import base64
import importlib
import json
from pathlib import Path

import numpy as np
import pytest
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app"


@pytest.fixture
def streamlit_data(monkeypatch, incidents):
    loader = importlib.import_module("utils.data_loader")
    monkeypatch.setattr(loader, "load_main_data", lambda: incidents)
    return incidents


def figure(at, index):
    return json.loads(at.get("plotly_chart")[index].proto.spec)


def values(array):
    if isinstance(array, dict) and "bdata" in array:
        return np.frombuffer(base64.b64decode(array["bdata"]), dtype=array["dtype"])
    return np.asarray(array)


@pytest.mark.parametrize("page", ["Overview.py", "pages/02_trends.py", "pages/03_hotspots.py", "pages/04_bayesian.py", "pages/05_about.py"])
def test_streamlit_pages_run(page, streamlit_data):
    at = AppTest.from_file(str(APP / page), default_timeout=30).run()
    assert not at.exception


def test_overview_monthly_chart_respects_event_filter(streamlit_data):
    at = AppTest.from_file(str(APP / "Overview.py"), default_timeout=30).run()
    event_filter = next(widget for widget in at.multiselect if widget.label == "Event types")
    event_filter.set_value(["Protests"]).run()
    assert not at.exception
    chart = figure(at, 2)
    assert [trace["name"] for trace in chart["data"]] == ["Mali"]
    assert sum(values(trace["y"]).sum() for trace in chart["data"]) == 1


def test_trends_respect_all_filters_and_handle_a_single_month(streamlit_data):
    at = AppTest.from_file(str(APP / "pages/02_trends.py"), default_timeout=30)
    at.session_state["countries"] = ["Mali"]
    at.session_state["years"] = (2021, 2021)
    at.session_state["event_types"] = ["Protests"]
    at.run()
    assert not at.exception
    assert [trace["name"] for trace in figure(at, 0)["data"]] == ["Mali"]
    assert [trace["name"] for trace in figure(at, 2)["data"]] == ["Protests"]
    assert "markers" in figure(at, 0)["data"][0]["mode"]
    assert [trace["name"] for trace in figure(at, 3)["data"]] == ["Monthly incidents"]
    assert values(figure(at, 3)["data"][0]["y"]).tolist() == [1]
    assert not at.metric
    assert "at least two months" in at.info[0].value


def test_empty_trends_filter_is_handled(streamlit_data):
    at = AppTest.from_file(str(APP / "pages/02_trends.py"), default_timeout=30)
    at.session_state["countries"] = []
    at.run()
    assert not at.exception
    assert at.warning
    assert not at.get("plotly_chart")


def test_single_year_overview_is_handled(streamlit_data, monkeypatch):
    loader = importlib.import_module("utils.data_loader")
    monkeypatch.setattr(loader, "load_main_data", lambda: streamlit_data[streamlit_data["year"] == 2023])
    at = AppTest.from_file(str(APP / "Overview.py"), default_timeout=30).run()
    assert not at.exception


def test_map_layers_run_and_filters_update(streamlit_data):
    at = AppTest.from_file(str(APP / "pages/01_map.py"), default_timeout=30).run()
    assert not at.exception
    at.radio[0].set_value("Heatmap").run()
    assert not at.exception
    at.multiselect[0].set_value(["Mali"]).run()
    assert not at.exception
    assert any("**3**" in caption.value for caption in at.caption)
