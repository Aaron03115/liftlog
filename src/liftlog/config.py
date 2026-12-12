"""Application settings, read from environment variables."""

import os
from collections.abc import Mapping
from typing import Any

ENVIRONMENTS = ("development", "production")
# Placeholder for local development only; load_config() rejects it in production.
DEV_SECRET_KEY = "development-only-key"  # noqa: S105
# Local development services; docker-compose.yml and .env.sample use the same values.
DEV_DATABASE_URL = "postgresql+psycopg://liftlog:liftlog@localhost:5432/liftlog"
DEV_REDIS_URL = "redis://localhost:6379/0"


def normalize_database_url(url: str) -> str:
    """Use the psycopg 3 driver for URLs given as postgres:// or postgresql://.

    Hosting providers usually hand out the bare form, which SQLAlchemy would
    otherwise pair with the psycopg2 driver that is not installed.
    """
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url.removeprefix(prefix)
    return url


def load_config(
    overrides: Mapping[str, Any] | None = None,
    environ: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Return Flask settings.

    Raises RuntimeError if APP_ENV is unknown, or if production lacks SECRET_KEY or
    DATABASE_URL, so that a misconfigured deployment fails at startup.
    """
    env = os.environ if environ is None else environ
    app_env = env.get("APP_ENV", "development")
    if app_env not in ENVIRONMENTS:
        raise RuntimeError(f"APP_ENV must be one of {', '.join(ENVIRONMENTS)}")

    is_production = app_env == "production"
    database_url = env.get("DATABASE_URL") or (None if is_production else DEV_DATABASE_URL)
    settings: dict[str, Any] = {
        "APP_ENV": app_env,
        "SECRET_KEY": env.get("SECRET_KEY") or (None if is_production else DEV_SECRET_KEY),
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_SECURE": is_production,
        # Which commit is running: set by Render, or by hand elsewhere. Shown by /api/health so
        # CI can confirm a deploy went live.
        "APP_VERSION": env.get("APP_VERSION") or env.get("RENDER_GIT_COMMIT") or None,
        "SQLALCHEMY_DATABASE_URI": database_url and normalize_database_url(database_url),
        # Optional in production: without it the app runs uncached.
        "REDIS_URL": env.get("REDIS_URL") or (None if is_production else DEV_REDIS_URL),
        # Reconnect if the database closed an idle connection (common on hosted databases),
        # and give up connecting after 5 seconds so health checks and requests don't hang.
        "SQLALCHEMY_ENGINE_OPTIONS": {
            "pool_pre_ping": True,
            "connect_args": {"connect_timeout": 5},
        },
    }
    settings.update(overrides or {})

    if not settings["SECRET_KEY"]:
        raise RuntimeError("SECRET_KEY must be set in production")
    if is_production and settings["SECRET_KEY"] == DEV_SECRET_KEY:
        raise RuntimeError("SECRET_KEY must not be the development key in production")
    if not settings["SQLALCHEMY_DATABASE_URI"]:
        raise RuntimeError("DATABASE_URL must be set in production")
    return settings
