import os
import urllib.parse

import pytest
from flask_migrate import downgrade, upgrade
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

from liftlog import create_app
from liftlog.db import db

# Tests never touch the development database. Database tests use their own, and its name
# must end in _test because every test empties its tables.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://liftlog:liftlog@localhost:5432/liftlog_test"
)
# CI sets REQUIRE_DB=1 so that a missing database fails the run instead of skipping tests.
REQUIRE_DB = os.environ.get("REQUIRE_DB") == "1"


@pytest.fixture()
def client():
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key"})
    return app.test_client()


def _database_reachable(url: str) -> bool:
    engine = create_engine(url, connect_args={"connect_timeout": 3})
    try:
        with engine.connect():
            return True
    except OperationalError:
        return False
    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def db_app():
    """An app on a freshly migrated test database: downgraded to empty, then upgraded."""
    name = urllib.parse.urlparse(TEST_DATABASE_URL).path.lstrip("/")
    if not name.endswith("_test"):
        pytest.exit(f"Refusing to use database '{name}': its name must end in _test", returncode=2)
    if not _database_reachable(TEST_DATABASE_URL):
        message = f"Test database not reachable at {TEST_DATABASE_URL}"
        if REQUIRE_DB:
            pytest.fail(message)
        pytest.skip(message)

    app = create_app(
        {"TESTING": True, "SECRET_KEY": "test-key", "SQLALCHEMY_DATABASE_URI": TEST_DATABASE_URL}
    )
    with app.app_context():
        downgrade(revision="base")
        upgrade()
    yield app
    with app.app_context():
        db.engine.dispose()


@pytest.fixture()
def database(db_app):
    """An app context on the test database, with every table emptied afterwards."""
    with db_app.app_context():
        yield db
        db.session.rollback()
        tables = ", ".join(t.name for t in db.metadata.sorted_tables)
        db.session.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))  # noqa: S608
        db.session.commit()
