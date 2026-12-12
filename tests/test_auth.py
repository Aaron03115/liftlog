"""Sign up, log in, log out, and the rules that keep accounts safe."""

import pytest
from werkzeug.security import check_password_hash

from liftlog.auth import safe_next
from liftlog.models import User

pytestmark = pytest.mark.db

SIGNUP = {
    "display_name": "Sam",
    "email": "Sam@Example.com ",
    "password": "correct horse",
    "confirm": "correct horse",
}


def signup(web, **changes):
    return web.post("/signup", data={**SIGNUP, **changes})


def login(web, email="sam@example.com", password="correct horse", next_=None):
    url = "/login" + (f"?next={next_}" if next_ else "")
    return web.post(url, data={"email": email, "password": password})


def test_signup_stores_a_hashed_password_and_logs_in(web, database):
    response = signup(web)
    assert response.status_code == 302
    user = database.session.scalar(database.select(User))
    assert user.email == "sam@example.com"  # trimmed and lowercased
    assert user.password_hash != SIGNUP["password"]
    assert check_password_hash(user.password_hash, SIGNUP["password"])
    assert "Welcome back, Sam" in web.get("/").text


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"email": "not-an-email"}, "valid email"),
        ({"password": "short", "confirm": "short"}, "at least 8"),
        ({"confirm": "something else"}, "don&#39;t match"),
        ({"display_name": ""}, "This field is required"),
    ],
)
def test_signup_rejects_invalid_input(web, database, changes, message):
    response = signup(web, **changes)
    assert response.status_code == 422
    assert message in response.text
    assert database.session.scalar(database.select(User)) is None


def test_signup_rejects_an_email_already_in_use_in_any_case(web):
    signup(web)
    web.post("/logout")
    response = signup(web, email="SAM@example.COM")
    assert response.status_code == 422
    assert "already exists" in response.text


def test_login_and_logout(web):
    signup(web)
    web.post("/logout")
    assert "Log in" in web.get("/").text

    response = login(web)
    assert response.status_code == 302
    assert "Welcome back, Sam" in web.get("/").text


@pytest.mark.parametrize(
    ("email", "password"),
    [("sam@example.com", "wrong password"), ("nobody@example.com", "correct horse")],
    ids=["wrong-password", "unknown-email"],
)
def test_failed_login_gives_the_same_message_either_way(web, email, password):
    signup(web)
    web.post("/logout")
    response = login(web, email=email, password=password)
    assert response.status_code == 422
    assert "Incorrect email or password." in response.text
    with web.session_transaction() as session:
        assert "user_id" not in session


def test_login_starts_a_fresh_session(web):
    signup(web)
    web.post("/logout")
    with web.session_transaction() as session:
        session["planted"] = "by an attacker"
    login(web)
    with web.session_transaction() as session:
        assert "planted" not in session
        assert "user_id" in session


def test_logout_needs_a_post(web):
    signup(web)
    assert web.get("/logout").status_code == 405
    assert "Welcome back" in web.get("/").text


def test_login_returns_to_a_safe_next_page(web):
    signup(web)
    web.post("/logout")
    response = login(web, next_="/somewhere?x=1")
    assert response.headers["Location"] == "/somewhere?x=1"


def test_login_ignores_an_external_next_page(web):
    signup(web)
    web.post("/logout")
    response = login(web, next_="//evil.example")
    assert response.headers["Location"] == "/"


@pytest.mark.parametrize(
    ("target", "allowed"),
    [
        ("/calendar", True),
        ("/calendar?month=2026-12", True),
        ("//evil.example", False),
        ("https://evil.example", False),
        ("/\\evil.example", False),
        ("calendar", False),
        ("", False),
        (None, False),
    ],
)
def test_safe_next(target, allowed):
    assert (safe_next(target) is not None) == allowed


def test_logged_in_users_skip_the_login_and_signup_pages(web):
    signup(web)
    assert web.get("/login").status_code == 302
    assert web.get("/signup").status_code == 302


def test_a_deleted_account_is_logged_out(web, database):
    signup(web)
    database.session.execute(database.delete(User))
    database.session.commit()
    assert "Log in" in web.get("/").text
    with web.session_transaction() as session:
        assert "user_id" not in session


def test_forms_without_a_csrf_token_are_rejected(web, db_app):
    db_app.config["WTF_CSRF_ENABLED"] = True
    try:
        response = web.post("/login", data={"email": "sam@example.com", "password": "x"})
        logout = web.post("/logout")
    finally:
        db_app.config["WTF_CSRF_ENABLED"] = False
    assert response.status_code == 400
    assert logout.status_code == 400


def test_pages_include_a_csrf_token_when_enabled(web, db_app):
    db_app.config["WTF_CSRF_ENABLED"] = True
    try:
        page = web.get("/signup").text
    finally:
        db_app.config["WTF_CSRF_ENABLED"] = False
    assert 'name="csrf_token"' in page
