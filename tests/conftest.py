import os
import urllib.parse

import pytest
import redis
from flask_migrate import downgrade, upgrade
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

from liftlog import cache, create_app
from liftlog.db import db

# Tests never touch the development database. Database tests use their own, and its name
# must end in _test because every test empties its tables.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://liftlog:liftlog@localhost:5432/liftlog_test"
)
# Redis tests use their own logical database (not 0, the development one) and empty it.
TEST_REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/1")
# CI sets these to 1 so that a missing service fails the run instead of skipping tests.
REQUIRE_DB = os.environ.get("REQUIRE_DB") == "1"
REQUIRE_REDIS = os.environ.get("REQUIRE_REDIS") == "1"
# Every test app starts with caching off; Redis tests turn it on explicitly.
# CSRF tokens are turned off for most tests; test_auth.py checks they are enforced.
BASE_SETTINGS = {
    "TESTING": True,
    "SECRET_KEY": "test-key",
    "REDIS_URL": None,
    "WTF_CSRF_ENABLED": False,
}


@pytest.fixture()
def client():
    return create_app(BASE_SETTINGS).test_client()


def _database_reachable(url: str) -> bool:
    engine = create_engine(url, connect_args={"connect_timeout": 3})
    try:
        with engine.connect():
            return True
    except OperationalError:
        return False
    finally:
        engine.dispose()


def _empty_tables() -> None:
    tables = ", ".join(t.name for t in db.metadata.sorted_tables)
    db.session.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))  # noqa: S608
    db.session.commit()


@pytest.fixture(scope="session")
def db_app():
    """An app on a freshly migrated test database: downgraded to empty, then upgraded.

    Data that migrations add (the exercise catalog) is then removed, so every test starts
    from empty tables and creates exactly what it needs.
    """
    name = urllib.parse.urlparse(TEST_DATABASE_URL).path.lstrip("/")
    if not name.endswith("_test"):
        pytest.exit(f"Refusing to use database '{name}': its name must end in _test", returncode=2)
    if not _database_reachable(TEST_DATABASE_URL):
        message = f"Test database not reachable at {TEST_DATABASE_URL}"
        if REQUIRE_DB:
            pytest.fail(message)
        pytest.skip(message)

    app = create_app({**BASE_SETTINGS, "SQLALCHEMY_DATABASE_URI": TEST_DATABASE_URL})
    with app.app_context():
        downgrade(revision="base")
        upgrade()
        _empty_tables()
    yield app
    with app.app_context():
        db.engine.dispose()


@pytest.fixture()
def database(db_app):
    """An app context on the test database, with every table emptied afterwards."""
    with db_app.app_context():
        yield db
        db.session.rollback()
        _empty_tables()


@pytest.fixture()
def redis_cache(database, db_app):
    """Turn caching on for the database app, using an emptied test Redis database."""
    if redis.Redis.from_url(TEST_REDIS_URL).connection_pool.connection_kwargs.get("db", 0) == 0:
        pytest.exit("Refusing to use Redis database 0 for tests", returncode=2)
    client = redis.Redis.from_url(TEST_REDIS_URL, socket_connect_timeout=1)
    try:
        client.ping()
    except redis.RedisError:
        message = f"Test Redis not reachable at {TEST_REDIS_URL}"
        if REQUIRE_REDIS:
            pytest.fail(message)
        pytest.skip(message)
    client.flushdb()
    db_app.config["REDIS_URL"] = TEST_REDIS_URL
    cache.init_app(db_app)
    yield client
    client.flushdb()
    db_app.config["REDIS_URL"] = None
    cache.init_app(db_app)


@pytest.fixture()
def web(database, db_app):
    """A browser-like client for the database app."""
    return db_app.test_client()
