import pytest

from liftlog import create_app


@pytest.fixture()
def client():
    app = create_app({"TESTING": True, "SECRET_KEY": "test-key"})
    return app.test_client()
