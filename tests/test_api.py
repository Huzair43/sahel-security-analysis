import gzip
import json
from unittest.mock import Mock

import pytest
from plotly.offline import get_plotlyjs_version

from flask_app import create_app
from flask_app.chat import backend_groq, backend_local
from flask_app.utils.data_loader import load_main_data


@pytest.mark.parametrize("url", ["/", "/map", "/trends", "/hotspots", "/bayesian", "/about"])
def test_pages_render_with_matching_plotly(client, url):
    response = client.get(url)
    assert response.status_code == 200
    assert f"/assets/plotly.min.js?v={get_plotlyjs_version()}" in response.text
    assert "cdn.plot.ly/plotly-2.32.0" not in response.text


def test_plotly_bundle_is_cacheable(client):
    response = client.get("/assets/plotly.min.js")
    assert response.status_code == 200
    assert response.mimetype == "application/javascript"
    assert get_plotlyjs_version() in response.text[:200]
    assert client.get("/assets/plotly.min.js", headers={"If-None-Match": response.headers["ETag"]}).status_code == 304


@pytest.mark.parametrize("endpoint", ["summary", "monthly", "monthly-type", "monthly-total", "map-points"])
def test_data_apis_return_strict_json(client, endpoint):
    response = client.get(f"/api/data/{endpoint}")
    assert response.status_code == 200

    def reject_constant(value):
        raise ValueError(f"Invalid JSON constant: {value}")

    assert json.loads(response.text, parse_constant=reject_constant)


@pytest.mark.parametrize("encoding", ["identity", "gzip"])
def test_map_response_can_be_revalidated_without_retransmitting_points(client, encoding):
    url = "/api/data/map-points"
    headers = {"Accept-Encoding": encoding}
    response = client.get(url, headers=headers)
    assert response.status_code == 200
    assert "Accept-Encoding" in response.vary
    assert response.headers.get("Content-Encoding", "identity") == encoding
    body = gzip.decompress(response.data) if encoding == "gzip" else response.data
    assert len(json.loads(body)) == len(load_main_data())
    etag = response.headers["ETag"]
    cached = client.get(url, headers={**headers, "If-None-Match": etag})
    assert cached.status_code == 304
    assert cached.data == b""
    assert cached.headers["ETag"] == etag
    stale = client.get(url, headers={"If-None-Match": '"older-snapshot"'})
    assert stale.status_code == 200
    assert stale.data == body


@pytest.mark.parametrize("query", [
    "year_start=oops", "year_end=", "year_start=2024&year_end=2020",
    "year_start=0", "year_end=10000", "map_type=unknown", "countries=Atlantis",
])
def test_map_rejects_invalid_filters(client, query):
    response = client.get(f"/api/map/chart?{query}")
    assert response.status_code == 400
    assert response.json["error"]


@pytest.mark.parametrize("layer", ["incidents", "heatmap"])
def test_map_chart_renders_valid_filters(client, layer):
    response = client.get(f"/api/map/chart?countries=Mali&year_start=2023&year_end=2023&map_type={layer}")
    assert response.status_code == 200
    assert "Plotly.newPlot" in response.text


@pytest.mark.parametrize("payload", [
    None, [], [1], "hello", 123, True, {}, {"question": None}, {"question": 42},
    {"question": ["hello"]}, {"question": {}}, {"question": "  "}, {"question": "a" * 501},
])
def test_chat_rejects_invalid_input(client, payload):
    response = client.post("/api/chat/message", json=payload)
    assert response.status_code == 400
    assert response.json["error"]


def test_chat_rejects_malformed_json(client):
    assert client.post("/api/chat/message", data="{", content_type="application/json").status_code == 400


def test_chat_limits_request_size(client):
    response = client.post("/api/chat/message", json={"question": "x" * 20_000})
    assert response.status_code == 413
    assert response.is_json


def test_chat_retrieves_data_and_returns_answer(client, monkeypatch):
    generate = Mock(return_value="Answer")
    monkeypatch.setattr(backend_groq, "generate", generate)
    response = client.post("/api/chat/message", json={"question": "  Mali in 2023?  "})
    assert response.status_code == 200
    assert response.json["answer"] == "Answer"
    df = load_main_data()
    assert response.json["context"]["total_incidents"] == len(df[(df["country"] == "Mali") & (df["year"] == 2023)])
    assert generate.call_args.args[0][-1]["content"].endswith("Question: Mali in 2023?")


def test_chat_backend_errors_are_controlled(client, monkeypatch):
    monkeypatch.setattr(backend_groq, "generate", Mock(side_effect=RuntimeError("Service unavailable")))
    response = client.post("/api/chat/message", json={"question": "Mali?"})
    assert response.status_code == 503
    assert response.json == {"error": "Service unavailable"}


def test_chat_does_not_disclose_internal_exceptions(client, monkeypatch, caplog):
    monkeypatch.setattr(backend_groq, "generate", Mock(side_effect=ValueError("private-detail")))
    response = client.post("/api/chat/message", json={"question": "Mali?"})
    assert response.status_code == 500
    assert "private-detail" not in response.text
    assert "private-detail" in caplog.text


def test_backend_selection_is_per_app(monkeypatch):
    monkeypatch.setattr(backend_groq, "is_available", lambda: True)
    monkeypatch.setattr(backend_local, "is_available", lambda: True)
    for name, backend in [("local", backend_local), ("groq", backend_groq)]:
        app = create_app({"TESTING": True, "CHAT_BACKEND": name})
        response = app.test_client().get("/api/chat/status")
        assert response.json["backend"] == name
        assert response.json["model"] == backend.model_name()


def test_unknown_chat_backend_is_rejected():
    with pytest.raises(ValueError, match="CHAT_BACKEND"):
        create_app({"CHAT_BACKEND": "typo"})
