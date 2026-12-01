import pytest

from liftlog.config import DEV_SECRET_KEY, load_config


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
    settings = load_config(environ={"APP_ENV": "production", "SECRET_KEY": "real"})
    assert settings["SECRET_KEY"] == "real"
    assert settings["SESSION_COOKIE_SECURE"] is True


def test_unknown_environment_is_rejected():
    with pytest.raises(RuntimeError, match="APP_ENV"):
        load_config(environ={"APP_ENV": "prod"})


def test_overrides_win_over_environment():
    settings = load_config({"SECRET_KEY": "override"}, {"SECRET_KEY": "from-env"})
    assert settings["SECRET_KEY"] == "override"
