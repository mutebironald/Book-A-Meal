"""Book-A-Meal API."""
import os

from flask import Flask, send_from_directory
from flask_cors import CORS

from .config import load_config
from .errors import register_error_handlers
from .extensions import db


def create_app(config_name=None, **overrides):
    app = Flask(__name__)
    load_config(app, config_name or os.environ.get("FLASK_ENV_NAME", "development"))
    app.config.update(overrides)
    app.json.sort_keys = False  # keep weekday order etc. as written

    db.init_app(app)
    CORS(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})
    register_error_handlers(app)

    from .routes import auth, dashboard, meals, menu, orders
    for module in (auth, meals, menu, orders, dashboard):
        app.register_blueprint(module.bp)

    @app.get("/api/v1/health")
    def health():
        return {"status": "ok"}

    _serve_frontend(app)

    from .seed import register_cli
    register_cli(app)

    with app.app_context():
        from . import models  # noqa: F401  (register tables)
        db.create_all()

    return app


def _serve_frontend(app):
    """Optionally serve the built React app (FRONTEND_DIST=path/to/dist) from the same origin."""
    dist = os.environ.get("FRONTEND_DIST")
    if not dist or not os.path.isdir(dist):
        @app.get("/")
        def home():
            return {"name": "Book-A-Meal API", "version": "v1", "health": "/api/v1/health"}
        return

    @app.get("/", defaults={"path": ""})
    @app.get("/<path:path>")
    def spa(path):
        if path.startswith("api/"):
            return {"error": {"code": "not_found", "message": "Not found."}}, 404
        if path and os.path.isfile(os.path.join(dist, path)):
            return send_from_directory(dist, path)
        return send_from_directory(dist, "index.html")
