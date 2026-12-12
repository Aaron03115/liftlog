"""End-to-end tests: a real Chromium browser using the real app, database and cache.

The app runs in a background thread with CSRF protection on, exactly as users get it, against
the PostgreSQL test database and the Redis test database. These tests are skipped when no
browser is installed (`python -m playwright install chromium`), unless REQUIRE_E2E=1, as in CI.
"""

import datetime as dt
import os
import re
import threading

import pytest
from werkzeug.serving import make_server

from liftlog import create_app
from liftlog.catalog import CATALOG
from liftlog.models import Exercise

playwright_api = pytest.importorskip("playwright.sync_api")
expect = playwright_api.expect

pytestmark = [pytest.mark.db, pytest.mark.e2e]

REQUIRE_E2E = os.environ.get("REQUIRE_E2E") == "1"
PASSWORD = "correct-horse-battery"


@pytest.fixture(scope="session")
def live_server(db_app):
    """The app served over HTTP on a free local port, sharing the migrated test database."""
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "e2e-test-key",
            "SQLALCHEMY_DATABASE_URI": db_app.config["SQLALCHEMY_DATABASE_URI"],
            "REDIS_URL": os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/1"),
        }
    )
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    thread.join(timeout=5)


@pytest.fixture(scope="session")
def browser():
    with playwright_api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except playwright_api.Error as exc:
            message = f"Chromium isn't installed for Playwright: {exc.message.splitlines()[0]}"
            if REQUIRE_E2E:
                pytest.fail(message)
            pytest.skip(message)
        yield browser
        browser.close()


@pytest.fixture()
def new_page(browser, live_server, database, redis_cache):
    """Opens pages in fresh browser contexts: separate cookies, like separate people.

    `database` empties the tables after each test and `redis_cache` empties the test Redis
    database, so cached summaries never outlive the users they belong to. The shared exercise
    catalog is added back, as migration 0002 does in every real environment.
    """
    database.session.add_all(Exercise(name=name, muscle_group=group) for name, group in CATALOG)
    database.session.commit()
    contexts = []

    def open_page(viewport=None):
        context = browser.new_context(base_url=live_server, viewport=viewport)
        context.set_default_timeout(10_000)
        contexts.append(context)
        return context.new_page()

    yield open_page
    for context in contexts:
        context.close()


@pytest.fixture()
def page(new_page):
    return new_page()


def sign_up(page, name="Sam", email="sam@example.com"):
    page.goto("/signup")
    page.get_by_label("Name").fill(name)
    page.get_by_label("Email").fill(email)
    page.get_by_label("Password", exact=True).fill(PASSWORD)
    page.get_by_label("Confirm password").fill(PASSWORD)
    page.get_by_role("button", name="Sign up").click()
    expect(page.get_by_role("heading", name=f"Welcome back, {name}")).to_be_visible()


def plan_workout(page, title, day, status="Planned"):
    page.goto(f"/workouts/new?date={day.isoformat()}")
    page.get_by_label("Title").fill(title)
    page.get_by_label("Status").select_option(label=status)
    page.get_by_role("button", name="Save workout").click()
    expect(page.get_by_role("heading", name=title, level=1)).to_be_visible()


def log_set(page, exercise, reps, weight):
    page.get_by_label("Exercise", exact=True).select_option(label=exercise)
    page.get_by_label("Reps").fill(str(reps))
    page.get_by_label(re.compile(r"^Weight \(")).fill(str(weight))
    page.get_by_role("button", name="Add set").click()


def test_a_new_user_logs_a_workout_and_sees_their_progress(page):
    sign_up(page)
    expect(page.get_by_text("Nothing planned.")).to_be_visible()

    plan_workout(page, "Leg day", dt.date.today(), status="Completed")
    log_set(page, "Back Squat (Legs)", 5, 225)
    log_set(page, "Back Squat (Legs)", 3, 245)

    rows = page.locator("table tbody tr")
    expect(rows).to_have_count(2)
    expect(rows.nth(0)).to_contain_text("225 lb")
    expect(rows.nth(1)).to_contain_text("245 lb")

    page.get_by_role("link", name="Progress", exact=True).click()
    record = page.get_by_role("row", name=re.compile("Back Squat"))
    # Estimated 1RM (Epley): 225 × (1 + 5/30) = 262.5, 245 × (1 + 3/30) = 269.5, so 245 wins.
    expect(record).to_contain_text("269.5 lb")
    expect(record).to_contain_text("3 × 245 lb")

    # Switching units converts what's shown; the stored kilograms don't change.
    page.get_by_role("button", name="kg").click()
    expect(page.get_by_role("button", name="kg")).to_have_attribute("aria-pressed", "true")
    expect(record).to_contain_text("122.2 kg")


def test_logging_a_set_updates_the_cached_progress_page(page):
    sign_up(page)
    plan_workout(page, "Bench", dt.date.today(), status="Completed")
    log_set(page, "Bench Press (Chest)", 5, 135)
    page.goto("/progress")  # computed and cached
    expect(page.get_by_role("row", name=re.compile("Bench Press"))).to_contain_text("5 × 135 lb")

    page.go_back()
    log_set(page, "Bench Press (Chest)", 5, 185)
    page.goto("/progress")  # must not serve the stale cached summary
    expect(page.get_by_role("row", name=re.compile("Bench Press"))).to_contain_text("5 × 185 lb")


def test_planning_from_the_calendar_and_editing_a_workout(page):
    sign_up(page)
    today = dt.date.today()
    page.get_by_role("link", name="Calendar", exact=True).click()
    expect(page.get_by_role("heading", name=today.strftime("%B %Y"))).to_be_visible()

    day_label = f"Plan a workout on {today.strftime('%A, %B')} {today.day}"
    page.get_by_role("link", name=day_label).click()
    expect(page.get_by_label("Date")).to_have_value(today.isoformat())
    page.get_by_label("Title").fill("Pull day")
    page.get_by_role("button", name="Save workout").click()

    page.get_by_label("Title").fill("Pull day (heavy)")
    page.get_by_role("button", name="Save changes").click()
    expect(page.get_by_text("Workout updated.")).to_be_visible()
    expect(page.get_by_role("heading", name="Pull day (heavy)")).to_be_visible()

    page.get_by_role("link", name="Back to calendar").click()
    expect(page.get_by_role("link", name=re.compile("Pull day \\(heavy\\)"))).to_be_visible()

    page.get_by_role("link", name=re.compile("Pull day \\(heavy\\)")).click()
    page.get_by_role("button", name="Delete workout").click()
    expect(page.get_by_text("Workout deleted.")).to_be_visible()
    expect(page.get_by_role("link", name=re.compile("Pull day"))).to_have_count(0)


def test_invalid_input_is_reported_next_to_the_field(page):
    sign_up(page)
    plan_workout(page, "Arms", dt.date.today())
    log_set(page, "Barbell Curl (Arms)", 0, 60)

    reps = page.get_by_label("Reps")
    expect(reps).to_have_attribute("aria-invalid", "true")
    expect(page.locator("#set-reps-error")).to_be_visible()
    expect(page.get_by_text("No sets logged yet.")).to_be_visible()


def test_people_cannot_see_each_others_workouts(new_page):
    owner = new_page()
    sign_up(owner, "Sam", "sam@example.com")
    plan_workout(owner, "Private session", dt.date.today())
    private_url = owner.url

    other = new_page()
    sign_up(other, "Alex", "alex@example.com")
    response = other.goto(private_url)
    assert response.status == 404
    other.goto("/calendar")
    expect(other.get_by_text("Private session")).to_have_count(0)


def test_logging_out_and_back_in(page):
    sign_up(page)
    page.get_by_role("button", name="Log out").click()
    expect(page.get_by_text("You've been logged out.")).to_be_visible()

    page.goto("/progress")  # needs an account, so it asks to log in and comes back here
    expect(page).to_have_url(re.compile(r"/login\?next="))
    page.get_by_label("Email").fill("SAM@example.com ")  # case and spaces don't matter
    page.get_by_label("Password").fill("wrong password")
    page.get_by_role("button", name="Log in").click()
    expect(page.get_by_text("Incorrect email or password.")).to_be_visible()

    page.get_by_label("Password").fill(PASSWORD)
    page.get_by_role("button", name="Log in").click()
    expect(page.get_by_role("heading", name="Progress")).to_be_visible()


def test_the_calendar_fits_a_phone_screen(new_page):
    page = new_page(viewport={"width": 375, "height": 812})
    sign_up(page)
    plan_workout(page, "Morning run", dt.date.today())
    page.goto("/calendar")

    expect(page.get_by_role("link", name=re.compile("Morning run"))).to_be_visible()
    overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    assert overflow <= 0, f"page is {overflow}px wider than the screen"


def test_form_fields_have_valid_autocomplete_hints(page):
    page.goto("/signup")
    expect(page.locator('[autocomplete="None"]')).to_have_count(0)
    expect(page.get_by_label("Email")).to_have_attribute("autocomplete", "email")
    expect(page.get_by_label("Password", exact=True)).to_have_attribute(
        "autocomplete", "new-password"
    )
