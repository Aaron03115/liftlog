"""LiftLog: a gym workout calendar."""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from flask import Flask
from flask_wtf.csrf import CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix

# models and progress are imported for their side effects: tables, and cache-invalidation events.
from liftlog import cache, models, progress  # noqa: F401
from liftlog.auth import bp as auth_bp
from liftlog.config import load_config
from liftlog.db import db, migrate
from liftlog.pages import bp as pages_bp
from liftlog.seed import seed_command
from liftlog.workouts import bp as workouts_bp

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
# Rejects any form submission (POST) without a valid token, including log out.
csrf = CSRFProtect()


def create_app(overrides: Mapping[str, Any] | None = None) -> Flask:
    """Build the application, with `overrides` replacing environment settings."""
    app = Flask(__name__)
    app.config.update(load_config(overrides))
    if app.config["APP_ENV"] == "production":
        # Hosting platforms terminate HTTPS at a proxy; trust its headers for the client's
        # address and scheme, so logs show real IPs and generated URLs use https.
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    db.init_app(app)
    migrate.init_app(app, db, directory=str(MIGRATIONS_DIR))
    cache.init_app(app)
    csrf.init_app(app)
    app.register_blueprint(pages_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(workouts_bp)
    app.cli.add_command(seed_command)
    return app
