"""LiftLog: a gym workout calendar."""

from collections.abc import Mapping
from typing import Any

from flask import Flask

from liftlog.config import load_config
from liftlog.pages import bp as pages_bp


def create_app(overrides: Mapping[str, Any] | None = None) -> Flask:
    """Build the application, with `overrides` replacing environment settings."""
    app = Flask(__name__)
    app.config.update(load_config(overrides))
    app.register_blueprint(pages_bp)
    return app
