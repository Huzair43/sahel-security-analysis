import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask
from flask_compress import Compress

compress = Compress()


def create_app(config=None):
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY") or os.urandom(32),
        CHAT_BACKEND=os.environ.get("CHAT_BACKEND", "groq").strip().lower(),
        MAX_CONTENT_LENGTH=16 * 1024,
    )
    if config:
        app.config.update(config)
    if app.config["CHAT_BACKEND"] not in {"groq", "local"}:
        raise ValueError("CHAT_BACKEND must be 'groq' or 'local'.")
    app.config["COMPRESS_MIMETYPES"] = [
        "text/html", "application/json",
        "text/css", "application/javascript",
    ]
    app.config["COMPRESS_LEVEL"] = 6   # gzip level (1=fast, 9=max)

    compress.init_app(app)

    from flask_app.utils.views import presentation_context
    app.context_processor(presentation_context)

    # ── Design system : template Plotly global ────────────────────────────────
    from flask_app.theme import deferred_chart
    from flask_app.theme import register as register_theme
    register_theme()
    app.add_template_filter(deferred_chart, "plotly_chart")

    # ── Page and API blueprints ────────────────────────────────────────────────
    from flask_app.api.chat import chat_bp
    from flask_app.api.data import data_bp
    from flask_app.routes.about import about_bp
    from flask_app.routes.bayesian import bayesian_bp
    from flask_app.routes.hotspots import hotspots_bp
    from flask_app.routes.main import main_bp
    from flask_app.routes.map import map_bp
    from flask_app.routes.trends import trends_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(map_bp)
    app.register_blueprint(trends_bp)
    app.register_blueprint(hotspots_bp)
    app.register_blueprint(bayesian_bp)
    app.register_blueprint(about_bp)
    app.register_blueprint(data_bp, url_prefix="/api")
    app.register_blueprint(chat_bp, url_prefix="/api")

    return app
