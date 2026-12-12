"""Production behavior behind a hosting platform's HTTPS proxy, and the Render Blueprint."""

from pathlib import Path

import pytest
from flask import request

from liftlog import create_app

PRODUCTION = {
    "APP_ENV": "production",
    "SECRET_KEY": "production-test-key",
    "SQLALCHEMY_DATABASE_URI": "postgresql+psycopg://x:x@127.0.0.1:1/missing_test",
    "SQLALCHEMY_ENGINE_OPTIONS": {"connect_args": {"connect_timeout": 1}},
    "REDIS_URL": None,
}
BLUEPRINT = (Path(__file__).resolve().parents[1] / "render.yaml").read_text(encoding="utf-8")


def seen_by_app(settings, headers):
    app = create_app(settings)

    @app.get("/_seen")
    def seen():
        return {"scheme": request.scheme, "remote_addr": request.remote_addr}

    return app.test_client().get("/_seen", headers=headers).get_json()


FORWARDED = {"X-Forwarded-Proto": "https", "X-Forwarded-For": "203.0.113.7"}


def test_production_trusts_the_proxy_for_scheme_and_client_address():
    assert seen_by_app(PRODUCTION, FORWARDED) == {"scheme": "https", "remote_addr": "203.0.113.7"}


def test_development_ignores_forwarded_headers():
    seen = seen_by_app({"TESTING": True, "REDIS_URL": None}, FORWARDED)
    assert seen == {"scheme": "http", "remote_addr": "127.0.0.1"}


def test_health_reports_the_running_version():
    app = create_app({**PRODUCTION, "APP_VERSION": "abc123"})
    body = app.test_client().get("/api/health").get_json()
    assert body["version"] == "abc123"


@pytest.mark.parametrize(
    "line",
    [
        'autoDeployTrigger: "off"',  # CI deploys, only after checks pass
        "healthCheckPath: /api/health",
        'key: RUN_MIGRATIONS\n        value: "1"',  # migrations before serving
        "value: production",
        "generateValue: true",  # a random SECRET_KEY, never committed
        'postgresMajorVersion: "17"',  # same as development and CI
    ],
)
def test_blueprint_keeps_its_safety_settings(line):
    assert line in BLUEPRINT


def test_blueprint_uses_the_images_own_start_command():
    # Render runs dockerCommand without a shell, which broke a quoted `sh -c "..."` command.
    assert "dockerCommand" not in BLUEPRINT
