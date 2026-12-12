import pytest

from liftlog import cache, create_app


def test_landing_page_renders(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "<h1>LiftLog</h1>" in response.text


@pytest.mark.db
def test_health_reports_ok_when_the_database_answers(database, db_app):
    response = db_app.test_client().get("/api/health")
    assert response.status_code == 200
    assert response.get_json() == {
        "status": "ok",
        "database": "ok",
        "cache": "disabled",
        "version": None,
    }


@pytest.mark.db
def test_health_stays_ok_when_redis_is_down(database, db_app):
    db_app.config["REDIS_URL"] = "redis://127.0.0.1:1/1"
    cache.init_app(db_app)
    try:
        response = db_app.test_client().get("/api/health")
    finally:
        db_app.config["REDIS_URL"] = None
        cache.init_app(db_app)
    assert response.status_code == 200
    assert response.get_json()["cache"] == "unavailable"


def test_health_reports_unavailable_without_a_database():
    # Nothing listens on port 1, so the connection fails.
    app = create_app(
        {
            "TESTING": True,
            "REDIS_URL": None,
            "SQLALCHEMY_DATABASE_URI": "postgresql+psycopg://x:x@127.0.0.1:1/missing_test",
            "SQLALCHEMY_ENGINE_OPTIONS": {"connect_args": {"connect_timeout": 1}},
        }
    )
    response = app.test_client().get("/api/health")
    assert response.status_code == 503
    assert response.get_json() == {
        "status": "error",
        "database": "unreachable",
        "cache": "disabled",
        "version": None,
    }


def test_unknown_page_is_404(client):
    assert client.get("/missing").status_code == 404
