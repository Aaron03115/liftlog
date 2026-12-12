import pytest

from liftlog.config import DEV_DATABASE_URL, DEV_REDIS_URL, DEV_SECRET_KEY, load_config


def test_development_works_without_any_configuration():
    settings = load_config(environ={})
    assert settings["APP_ENV"] == "development"
    assert settings["SECRET_KEY"] == DEV_SECRET_KEY
    assert settings["SESSION_COOKIE_SECURE"] is False


@pytest.mark.parametrize("key", [None, "", DEV_SECRET_KEY])
def test_production_rejects_missing_or_development_key(key):
    environ = {"APP_ENV": "production"}
    if key is not None:
        environ["SECRET_KEY"] = key
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        load_config(environ=environ)


def test_production_uses_given_key_and_secure_cookies():
    settings = load_config(
        environ={"APP_ENV": "production", "SECRET_KEY": "real", "DATABASE_URL": "postgresql://h/d"}
    )
    assert settings["SECRET_KEY"] == "real"
    assert settings["SESSION_COOKIE_SECURE"] is True


def test_unknown_environment_is_rejected():
    with pytest.raises(RuntimeError, match="APP_ENV"):
        load_config(environ={"APP_ENV": "prod"})


def test_overrides_win_over_environment():
    settings = load_config({"SECRET_KEY": "override"}, {"SECRET_KEY": "from-env"})
    assert settings["SECRET_KEY"] == "override"


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("postgres://u:p@h:5432/d", "postgresql+psycopg://u:p@h:5432/d"),
        ("postgresql://u:p@h/d", "postgresql+psycopg://u:p@h/d"),
        ("postgresql+psycopg://u:p@h/d", "postgresql+psycopg://u:p@h/d"),
    ],
)
def test_database_url_uses_psycopg_driver(given, expected):
    settings = load_config(environ={"DATABASE_URL": given})
    assert settings["SQLALCHEMY_DATABASE_URI"] == expected


def test_development_has_a_default_database():
    assert load_config(environ={})["SQLALCHEMY_DATABASE_URI"] == DEV_DATABASE_URL


def test_production_requires_a_database_url():
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        load_config(environ={"APP_ENV": "production", "SECRET_KEY": "real"})


def test_redis_defaults_to_local_in_development():
    assert load_config(environ={})["REDIS_URL"] == DEV_REDIS_URL


def test_redis_is_optional_in_production():
    environ = {"APP_ENV": "production", "SECRET_KEY": "real", "DATABASE_URL": "postgresql://h/d"}
    assert load_config(environ=environ)["REDIS_URL"] is None
    assert load_config(environ={**environ, "REDIS_URL": "rediss://h:6380"})["REDIS_URL"] == (
        "rediss://h:6380"
    )


@pytest.mark.parametrize(
    ("environ", "expected"),
    [
        ({}, None),
        ({"RENDER_GIT_COMMIT": "abc123"}, "abc123"),
        ({"RENDER_GIT_COMMIT": "abc123", "APP_VERSION": "v1.2"}, "v1.2"),
    ],
)
def test_version_comes_from_app_version_then_render(environ, expected):
    assert load_config(environ=environ)["APP_VERSION"] == expected
