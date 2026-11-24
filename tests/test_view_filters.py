import pandas as pd
import plotly.graph_objects as go
import pytest

from flask_app.utils.data_loader import load_main_data
from flask_app.utils.views import filtered_data, monthly_views


@pytest.mark.parametrize("path", ["/", "/trends", "/hotspots", "/map"])
def test_analytical_pages_accept_the_same_filters(client, path):
    response = client.get(path, query_string={"country": "Mali", "year": "2023"})
    assert response.status_code == 200
    assert 'country=Mali' in response.text
    assert 'year=2023' in response.text


@pytest.mark.parametrize("query", ["country=Atlantis", "year=invalid", "year=2030"])
def test_invalid_view_filters_are_rejected(client, query):
    assert client.get(f"/trends?{query}").status_code == 400


def test_filtered_statistics_and_monthly_totals_agree(app):
    with app.test_request_context("/?country=Mali&year=2023"):
        data = filtered_data()
        monthly, by_type, total = monthly_views(data)
    expected = load_main_data().query("country == 'Mali' and year == 2023")
    pd.testing.assert_frame_equal(data, expected)
    for frame in (monthly, by_type, total):
        assert frame["incidents"].sum() == len(expected)
        assert frame["fatalities"].sum() == expected["fatalities"].sum()
    assert monthly["country"].unique().tolist() == ["Mali"]


def test_an_empty_selection_has_a_useful_recovery_page(app, client, monkeypatch):
    data = load_main_data()
    monkeypatch.setattr("flask_app.routes.main.filtered_data", lambda: data.iloc[:0])
    response = client.get("/?country=Mali&year=2023")
    assert response.status_code == 200
    assert "No incidents in this view" in response.text
    assert "Reset filters" in response.text


def test_plotly_is_deferred_so_the_page_can_paint_first(client):
    response = client.get("/")
    assert '<script defer src="/assets/plotly.min.js?' in response.text
    assert 'type="application/sahel-chart"' in response.text


def test_truncated_actor_labels_do_not_merge_categories(client, monkeypatch):
    figures = []

    def capture(figure, **kwargs):
        figures.append(figure)
        return "chart"

    monkeypatch.setattr(go.Figure, "to_html", capture)
    client.get("/hotspots")
    actors = list(figures[2].data[0].y)
    assert len(actors) == len(set(actors)) == 10
    assert set(actors) == set(load_main_data()["actor1"].value_counts().head(10).index)
