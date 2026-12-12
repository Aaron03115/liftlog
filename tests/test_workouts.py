"""Workout pages, logged sets, custom exercises, the calendar and the progress page."""

import datetime as dt
import importlib.util
from decimal import Decimal
from pathlib import Path

import pytest

from liftlog import workouts
from liftlog.catalog import CATALOG
from liftlog.models import Exercise, User, Workout, WorkoutSet

pytestmark = pytest.mark.db
TODAY = dt.date(2026, 12, 12)  # a Saturday


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(workouts, "today", lambda: TODAY)


@pytest.fixture()
def bench(database):
    exercise = Exercise(name="Bench Press", muscle_group="Chest")
    database.session.add(exercise)
    database.session.commit()
    return exercise


def sign_up(web, email="sam@example.com", name="Sam"):
    web.post(
        "/signup",
        data={
            "display_name": name,
            "email": email,
            "password": "password1",
            "confirm": "password1",
        },
    )


def create_workout(web, title="Push", day="2026-12-10", status="completed"):
    response = web.post(
        "/workouts/new", data={"title": title, "scheduled_on": day, "status": status}
    )
    assert response.status_code == 302, response.text
    return int(response.headers["Location"].rsplit("/", 1)[1])


def add_set(web, workout_id, exercise_id, reps="5", weight="100"):
    return web.post(
        f"/workouts/{workout_id}/sets",
        data={"set-exercise_id": exercise_id, "set-reps": reps, "set-weight": weight},
    )


@pytest.fixture()
def sam(web):
    sign_up(web)
    return web


@pytest.mark.parametrize("path", ["/calendar", "/progress", "/workouts/new", "/workouts/1"])
def test_pages_require_login(web, path):
    response = web.get(path)
    assert response.status_code == 302
    assert response.headers["Location"].startswith("/login?next=")


def test_creating_a_workout_shows_it_on_the_calendar(sam):
    workout_id = create_workout(sam, title="Leg day", day="2026-12-14", status="planned")
    calendar = sam.get("/calendar?month=2026-12").text
    assert "Leg day" in calendar
    assert f"/workouts/{workout_id}" in calendar


def test_new_workout_form_uses_the_clicked_day(sam):
    assert 'value="2026-12-20"' in sam.get("/workouts/new?date=2026-12-20").text
    assert f'value="{TODAY.isoformat()}"' in sam.get("/workouts/new?date=nonsense").text


def test_a_workout_needs_a_title(sam, database):
    response = sam.post("/workouts/new", data={"title": " ", "scheduled_on": "2026-12-10"})
    assert response.status_code == 422
    assert database.session.scalar(database.select(Workout)) is None


def test_calendar_labels_every_status_in_text(sam):
    create_workout(sam, title="Done", day="2026-12-01", status="completed")
    create_workout(sam, title="Rest", day="2026-12-02", status="skipped")
    create_workout(sam, title="Forgot", day="2026-12-03", status="planned")
    create_workout(sam, title="Soon", day="2026-12-20", status="planned")
    page = sam.get("/calendar?month=2026-12").text
    for label in ("Completed", "Skipped", "Missed", "Planned"):
        assert label in page


def test_calendar_month_navigation_and_bad_months(sam):
    assert "January 2027" in sam.get("/calendar?month=2027-01").text
    assert "December 2026" in sam.get("/calendar?month=not-a-month").text


def test_logging_a_set_in_pounds_stores_kilograms(sam, database, bench):
    workout_id = create_workout(sam)
    assert add_set(sam, workout_id, bench.id, reps="5", weight="225").status_code == 302

    logged = database.session.scalar(database.select(WorkoutSet))
    assert logged.weight_kg == Decimal("102.06")
    assert "225 lb" in sam.get(f"/workouts/{workout_id}").text


@pytest.mark.parametrize(
    ("reps", "weight", "message"),
    [("0", "100", "between 1 and 1000"), ("5", "-5", "between 0 and 2000"), ("", "100", "")],
)
def test_invalid_sets_are_rejected(sam, database, bench, reps, weight, message):
    workout_id = create_workout(sam)
    response = add_set(sam, workout_id, bench.id, reps=reps, weight=weight)
    assert response.status_code == 422
    assert message in response.text
    assert database.session.scalar(database.select(WorkoutSet)) is None


def test_sets_are_numbered_in_order_and_can_be_deleted(sam, database, bench):
    workout_id = create_workout(sam)
    for reps in ("5", "6", "7"):
        add_set(sam, workout_id, bench.id, reps=reps)
    first = database.session.scalar(database.select(WorkoutSet).filter_by(position=1))
    assert sam.post(f"/workouts/{workout_id}/sets/{first.id}/delete").status_code == 302

    add_set(sam, workout_id, bench.id, reps="8")
    positions = database.session.scalars(
        database.select(WorkoutSet.position).order_by(WorkoutSet.position)
    ).all()
    assert positions == [2, 3, 4]  # new sets never reuse a position


def test_editing_and_deleting_a_workout(sam, database):
    workout_id = create_workout(sam, status="planned")
    response = sam.post(
        f"/workouts/{workout_id}/edit",
        data={
            "edit-title": "Push day",
            "edit-scheduled_on": "2026-12-11",
            "edit-status": "completed",
        },
    )
    assert response.status_code == 302
    workout = database.session.get(Workout, workout_id)
    assert (workout.title, workout.status) == ("Push day", "completed")

    assert sam.post(f"/workouts/{workout_id}/delete").status_code == 302
    assert sam.get(f"/workouts/{workout_id}").status_code == 404


def test_other_users_workouts_look_like_they_do_not_exist(web, database, bench):
    sign_up(web, email="alex@example.com", name="Alex")
    alex_workout = create_workout(web, title="Alex's secret workout")
    add_set(web, alex_workout, bench.id)
    alex_set = database.session.scalar(database.select(WorkoutSet))
    web.post("/logout")
    sign_up(web)  # now Sam

    assert web.get(f"/workouts/{alex_workout}").status_code == 404
    assert web.post(f"/workouts/{alex_workout}/edit", data={}).status_code == 404
    assert web.post(f"/workouts/{alex_workout}/delete").status_code == 404
    assert add_set(web, alex_workout, bench.id).status_code == 404
    assert web.post(f"/workouts/{alex_workout}/sets/{alex_set.id}/delete").status_code == 404
    assert "secret" not in web.get("/calendar?month=2026-12").text
    assert database.session.get(Workout, alex_workout) is not None


def test_a_set_id_from_another_workout_is_not_found(sam, database, bench):
    first, second = create_workout(sam), create_workout(sam, title="Other")
    add_set(sam, first, bench.id)
    logged = database.session.scalar(database.select(WorkoutSet))
    assert sam.post(f"/workouts/{second}/sets/{logged.id}/delete").status_code == 404


def test_custom_exercises_are_private_and_unique(web, database, bench):
    sign_up(web, email="alex@example.com", name="Alex")
    form = {"exercise-name": "Cable  Fly", "exercise-muscle_group": "Chest", "next": "/calendar"}
    assert web.post("/exercises", data=form).status_code == 302
    web.post("/exercises", data={**form, "exercise-name": "bench press"})  # catalog name
    web.post("/exercises", data={**form, "exercise-name": "cable fly"})  # own name, any case
    names = database.session.scalars(database.select(Exercise.name).order_by(Exercise.id)).all()
    assert names == ["Bench Press", "Cable Fly"]

    alex_exercise = database.session.scalar(database.select(Exercise).filter_by(name="Cable Fly"))
    web.post("/logout")
    sign_up(web)
    workout_id = create_workout(web)
    assert "Cable Fly" not in web.get(f"/workouts/{workout_id}").text
    response = add_set(web, workout_id, alex_exercise.id)
    assert response.status_code == 422  # not one of Sam's choices


def test_progress_page_shows_records_in_the_chosen_unit(sam, bench):
    workout_id = create_workout(sam, status="completed")
    add_set(sam, workout_id, bench.id, reps="5", weight="225")

    page = sam.get("/progress").text
    assert "262.5 lb" in page  # 225 lb x 5, Epley
    assert sam.post("/settings/unit", data={"unit": "kg"}).status_code == 302
    assert "119.1 kg" in sam.get("/progress").text
    assert sam.post("/settings/unit", data={"unit": "stone"}).status_code == 400


def test_dashboard_lists_upcoming_planned_workouts(sam):
    create_workout(sam, title="Tomorrow", day="2026-12-13", status="planned")
    create_workout(sam, title="Yesterday", day="2026-12-11", status="planned")
    create_workout(sam, title="Done later", day="2026-12-14", status="completed")
    page = sam.get("/").text
    assert "Tomorrow" in page
    assert "Yesterday" not in page
    assert "Done later" not in page


def test_new_accounts_use_pounds(sam, database):
    assert database.session.scalar(database.select(User.weight_unit)) == "lb"


def test_migration_catalog_matches_the_app_catalog():
    path = Path(workouts.__file__).parent / "migrations" / "versions" / "0002_exercise_catalog.py"
    spec = importlib.util.spec_from_file_location("migration_0002", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.CATALOG == CATALOG
