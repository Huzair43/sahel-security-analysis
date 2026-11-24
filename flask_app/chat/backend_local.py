"""
Local LLM backend: Gemma via Ollama.

Ollama exposes its native /api/chat endpoint on localhost:11434.
In Docker Compose, the Ollama service is reachable at http://ollama:11434.

Environment variables:
  OLLAMA_HOST   : default http://localhost:11434
  OLLAMA_MODEL  : default gemma2:2b
"""

import os

import requests


def _host() -> str:
    return os.getenv("OLLAMA_HOST", "http://localhost:11434").rstrip("/")


def model_name() -> str:
    return os.getenv("OLLAMA_MODEL", "gemma2:2b")


def generate(messages: list[dict[str, str]]) -> str:
    """
    Send messages to Ollama and return the assistant's reply.
    Raises RuntimeError if Ollama is unreachable or returns an error.
    """
    url = f"{_host()}/api/chat"

    payload = {
        "model":    model_name(),
        "messages": messages,
        "stream":   False,
        "options": {
            "temperature": 0.3,
            "num_predict": 512,
        },
    }

    try:
        resp = requests.post(url, json=payload, timeout=60)
        resp.raise_for_status()
    except requests.exceptions.ConnectionError:
        raise RuntimeError(
            "Cannot reach Ollama. Make sure the ollama service is running."
        )
    except requests.exceptions.Timeout:
        raise RuntimeError("Ollama request timed out after 60 seconds.")
    except requests.exceptions.HTTPError as e:
        raise RuntimeError(f"Ollama returned HTTP {resp.status_code}.") from e
    except requests.exceptions.RequestException as e:
        raise RuntimeError("Ollama request failed. Please try again.") from e

    # Ollama /api/chat response: {"message": {"role": "assistant", "content": "..."}}
    try:
        answer = resp.json()["message"]["content"]
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("Missing answer")
        return answer.strip()
    except (ValueError, KeyError, TypeError) as e:
        raise RuntimeError("Ollama returned an invalid or empty response.") from e


def is_available() -> bool:
    """Check that Ollama is reachable and the requested model is installed."""
    try:
        resp = requests.get(f"{_host()}/api/tags", timeout=3)
        resp.raise_for_status()
        names = {model["name"] for model in resp.json()["models"]}
        name = model_name()
        return name in names or (":" not in name and f"{name}:latest" in names)
    except (requests.exceptions.RequestException, ValueError, KeyError, TypeError):
        return False
