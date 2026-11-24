"""
Groq API backend: Llama 3.1 8B Instant (or any Groq-hosted model).

Environment variables:
  GROQ_API_KEY  : required
  GROQ_MODEL    : default llama-3.1-8b-instant
"""

import os

import requests

GROQ_URL     = "https://api.groq.com/openai/v1/chat/completions"


def model_name() -> str:
    return os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")


def generate(messages: list[dict[str, str]]) -> str:
    """
    Send messages to Groq and return the assistant's reply.
    Uses the OpenAI-compatible Groq endpoint.
    Raises RuntimeError on failure.
    """
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "GROQ_API_KEY is not set. "
            "Add it to your .env file or environment variables."
        )

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type":  "application/json",
    }

    payload = {
        "model":       model_name(),
        "messages":    messages,
        "temperature": 0.3,
        "max_tokens":  512,
    }

    try:
        resp = requests.post(GROQ_URL, json=payload, headers=headers, timeout=30)
        resp.raise_for_status()
    except requests.exceptions.Timeout:
        raise RuntimeError("Groq API request timed out after 30 seconds.")
    except requests.exceptions.HTTPError as e:
        raise RuntimeError(f"Groq API returned HTTP {resp.status_code}.") from e
    except requests.exceptions.ConnectionError:
        raise RuntimeError("Cannot reach Groq API. Check your internet connection.")
    except requests.exceptions.RequestException as e:
        raise RuntimeError("Groq API request failed. Please try again.") from e

    # OpenAI-compatible response: choices[0].message.content
    try:
        answer = resp.json()["choices"][0]["message"]["content"]
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("Missing answer")
        return answer.strip()
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise RuntimeError("Groq returned an invalid or empty response.") from e


def is_available() -> bool:
    """Check whether GROQ_API_KEY is configured."""
    return bool(os.getenv("GROQ_API_KEY", "").strip())
