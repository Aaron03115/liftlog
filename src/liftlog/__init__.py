"""LiftLog: a gym workout calendar."""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from flask import Flask

# models and progress are imported for their side effects: tables, and cache-invalidation events.
from liftlog import cache, models, progress  # noqa: F401
from liftlog.config import load_config
from liftlog.db import db, migrate
from liftlog.pages import bp as pages_bp
from liftlog.seed import seed_command

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def create_app(overrides: Mapping[str, Any] | None = None) -> Flask:
    """Build the application, with `overrides` replacing environment settings."""
    app = Flask(__name__)
    app.config.update(load_config(overrides))
    db.init_app(app)
    migrate.init_app(app, db, directory=str(MIGRATIONS_DIR))
    cache.init_app(app)
    app.register_blueprint(pages_bp)
    app.cli.add_command(seed_command)
    return app
