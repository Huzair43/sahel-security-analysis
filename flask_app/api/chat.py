"""
Chat API blueprint.

POST /api/chat/message
  Body  : {"question": "How many incidents in Mali in 2023?"}
  Reply : {"answer": "...", "backend": "groq|local", "context": {...}}

GET /api/chat/status
  Reply : {"backend": "groq|local|unavailable", "model": "..."}

Backend selection via CHAT_BACKEND environment variable:
  "groq"  : Groq API (default, recommended for deployment)
  "local" : Gemma via Ollama (local Docker setup)
"""

from flask import Blueprint, current_app, jsonify, request
from werkzeug.exceptions import RequestEntityTooLarge

from flask_app.chat.rag import get_rag_prompt

chat_bp = Blueprint("chat", __name__)

def _get_backend():
    if current_app.config["CHAT_BACKEND"] == "local":
        from flask_app.chat import backend_local as backend
    else:
        from flask_app.chat import backend_groq as backend
    return backend


# ── Status ─────────────────────────────────────────────────────────────────────

@chat_bp.route("/chat/status")
def status():
    backend = _get_backend()
    available = backend.is_available()

    return jsonify({
        "backend":   current_app.config["CHAT_BACKEND"] if available else "unavailable",
        "model":     backend.model_name(),
        "available": available,
    })


# ── Chat ───────────────────────────────────────────────────────────────────────

@chat_bp.route("/chat/message", methods=["POST"])
def message():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Expected a JSON object with a question."}), 400

    question = data.get("question")
    if not isinstance(question, str):
        return jsonify({"error": "Question must be a string."}), 400
    question = question.strip()

    if not question:
        return jsonify({"error": "No question provided."}), 400

    if len(question) > 500:
        return jsonify({"error": "Question too long (max 500 characters)."}), 400

    try:
        messages, context = get_rag_prompt(question)
        backend = _get_backend()
        answer  = backend.generate(messages)
    except RuntimeError as e:
        return jsonify({"error": str(e)}), 503
    except Exception:
        current_app.logger.exception("Chat request failed")
        return jsonify({"error": "Unable to process the question. Please try again."}), 500

    return jsonify({
        "answer":  answer,
        "backend": current_app.config["CHAT_BACKEND"],
        "context": {
            "total_incidents":  context.get("total_incidents"),
            "total_fatalities": context.get("total_fatalities"),
            "date_range":       context.get("date_range"),
        },
    })


@chat_bp.errorhandler(RequestEntityTooLarge)
def request_too_large(error):
    return jsonify({"error": "Request too large (max 16 KiB)."}), 413
