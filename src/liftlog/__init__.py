"""LiftLog: a gym workout calendar."""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from flask import Flask

from liftlog import models  # noqa: F401  (registers the tables for migrations)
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
    app.register_blueprint(pages_bp)
    app.cli.add_command(seed_command)
    return app
