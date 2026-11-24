from unittest.mock import Mock

import pytest
import requests

from flask_app.chat import backend_groq, backend_local


@pytest.fixture(params=[backend_groq, backend_local], ids=["groq", "ollama"])
def backend(request, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    return request.param


def test_generates_answer(backend, monkeypatch):
    response = Mock()
    payload = {"choices": [{"message": {"content": "  Answer  "}}]} if backend is backend_groq else {
        "message": {"content": "  Answer  "}
    }
    response.json.return_value = payload
    post = Mock(return_value=response)
    monkeypatch.setattr(backend.requests, "post", post)
    assert backend.generate([{"role": "user", "content": "Question"}]) == "Answer"
    assert post.call_args.kwargs["timeout"] > 0


@pytest.mark.parametrize("payload", [None, [], {}, {"choices": []}, {"message": {"content": None}},
    {"choices": [{"message": {"content": []}}]}, {"message": {"content": " "}},
    {"choices": [{"message": {"content": " "}}]}])
def test_malformed_provider_responses_are_controlled(backend, monkeypatch, payload):
    response = Mock()
    response.json.return_value = payload
    monkeypatch.setattr(backend.requests, "post", Mock(return_value=response))
    with pytest.raises(RuntimeError, match="invalid or empty response"):
        backend.generate([])


def test_non_json_response_is_controlled(backend, monkeypatch):
    response = Mock()
    response.json.side_effect = ValueError("provider HTML, private details")
    monkeypatch.setattr(backend.requests, "post", Mock(return_value=response))
    with pytest.raises(RuntimeError, match="invalid or empty response"):
        backend.generate([])


@pytest.mark.parametrize("error", [requests.Timeout, requests.ConnectionError, requests.RequestException])
def test_network_failures_are_controlled(backend, monkeypatch, error):
    monkeypatch.setattr(backend.requests, "post", Mock(side_effect=error("private details")))
    with pytest.raises(RuntimeError) as exc:
        backend.generate([])
    assert "private details" not in str(exc.value)


def test_http_errors_do_not_echo_response_body(backend, monkeypatch):
    response = Mock(status_code=429)
    response.raise_for_status.side_effect = requests.HTTPError("private details")
    monkeypatch.setattr(backend.requests, "post", Mock(return_value=response))
    with pytest.raises(RuntimeError, match="HTTP 429") as exc:
        backend.generate([])
    assert "private details" not in str(exc.value)


def test_groq_reads_configuration_at_call_time(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert not backend_groq.is_available()
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("GROQ_MODEL", "configured-model")
    assert backend_groq.is_available()
    assert backend_groq.model_name() == "configured-model"


@pytest.mark.parametrize(("models", "available"), [
    ([], False), ([{"name": "another-model"}], False), ([{"name": "gemma2:2b"}], True),
])
def test_ollama_status_requires_installed_model(monkeypatch, models, available):
    monkeypatch.setenv("OLLAMA_MODEL", "gemma2:2b")
    response = Mock()
    response.json.return_value = {"models": models}
    monkeypatch.setattr(backend_local.requests, "get", Mock(return_value=response))
    assert backend_local.is_available() is available
