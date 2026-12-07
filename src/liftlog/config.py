"""Application settings, read from environment variables."""

import os
from collections.abc import Mapping
from typing import Any

ENVIRONMENTS = ("development", "production")
# Placeholder for local development only; load_config() rejects it in production.
DEV_SECRET_KEY = "development-only-key"  # noqa: S105


def load_config(
    overrides: Mapping[str, Any] | None = None,
    environ: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Return Flask settings.

    Raises RuntimeError if APP_ENV is unknown, or if production has no SECRET_KEY,
    so that a misconfigured deployment fails at startup.
    """
    env = os.environ if environ is None else environ
    app_env = env.get("APP_ENV", "development")
    if app_env not in ENVIRONMENTS:
        raise RuntimeError(f"APP_ENV must be one of {', '.join(ENVIRONMENTS)}")

    is_production = app_env == "production"
    settings: dict[str, Any] = {
        "APP_ENV": app_env,
        "SECRET_KEY": env.get("SECRET_KEY") or (None if is_production else DEV_SECRET_KEY),
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_SECURE": is_production,
    }
    settings.update(overrides or {})

    if not settings["SECRET_KEY"]:
        raise RuntimeError("SECRET_KEY must be set in production")
    if is_production and settings["SECRET_KEY"] == DEV_SECRET_KEY:
        raise RuntimeError("SECRET_KEY must not be the development key in production")
    return settings
