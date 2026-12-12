"""Schema, constraints and seed data, against a real PostgreSQL test database."""

import datetime as dt
from decimal import Decimal

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy.exc import IntegrityError

from liftlog.models import Exercise, User, Workout, WorkoutSet
from liftlog.seed import CATALOG, DEMO_EMAIL, DEMO_WORKOUTS, seed_command, seed_database

pytestmark = pytest.mark.db
TODAY = dt.date(2026, 12, 6)


def make_user(db, email="lifter@example.com"):
    user = User(email=email, display_name="Lifter", password_hash="x")
    db.session.add(user)
    db.session.flush()
    return user


def make_workout(db, user, **fields):
    workout = Workout(user=user, title="Push", scheduled_on=TODAY, **fields)
    db.session.add(workout)
    db.session.flush()
    return workout


def test_migrations_match_the_models(database):
    with database.engine.connect() as conn:
        differences = compare_metadata(MigrationContext.configure(conn), database.metadata)
    assert differences == []


def test_defaults_are_set_by_the_database(database):
    user = make_user(database)
    workout = make_workout(database, user)
    database.session.refresh(user)
    database.session.refresh(workout)
    assert user.weight_unit == "lb"
    assert workout.status == "planned"
    assert workout.created_at is not None


@pytest.mark.parametrize(
    "build",
    [
        lambda db, u, e, w: User(email=u.email, display_name="Copy", password_hash="x"),
        lambda db, u, e, w: User(email="b@x.com", display_name="B", password_hash="x",
                                 weight_unit="st"),
        lambda db, u, e, w: Workout(user=u, title="T", scheduled_on=TODAY, status="done"),
        lambda db, u, e, w: WorkoutSet(workout=w, exercise=e, position=1, reps=0,
                                       weight_kg=Decimal(20)),
        lambda db, u, e, w: WorkoutSet(workout=w, exercise=e, position=1, reps=5,
                                       weight_kg=Decimal(-1)),
    ],
    ids=["duplicate-email", "unknown-unit", "unknown-status", "zero-reps", "negative-weight"],
)  # fmt: skip
def test_invalid_rows_are_rejected(database, build):
    user = make_user(database)
    exercise = Exercise(name="Squat", muscle_group="Legs")
    workout = make_workout(database, user)
    database.session.add(exercise)
    database.session.flush()
    database.session.add(build(database, user, exercise, workout))
    with pytest.raises(IntegrityError):
        database.session.flush()


def test_set_positions_are_unique_within_a_workout(database):
    user = make_user(database)
    exercise = Exercise(name="Squat", muscle_group="Legs")
    workout = make_workout(database, user)
    workout.sets.append(WorkoutSet(exercise=exercise, position=1, reps=5, weight_kg=Decimal(60)))
    database.session.flush()
    database.session.add(
        WorkoutSet(workout=workout, exercise=exercise, position=1, reps=5, weight_kg=Decimal(60))
    )
    with pytest.raises(IntegrityError):
        database.session.flush()


def test_exercise_names_are_unique_per_owner(database):
    alice = make_user(database, "alice@example.com")
    bob = make_user(database, "bob@example.com")
    database.session.add_all(
        [
            Exercise(name="Squat", muscle_group="Legs"),
            Exercise(name="Squat", muscle_group="Legs", user_id=alice.id),
            Exercise(name="Squat", muscle_group="Legs", user_id=bob.id),
        ]
    )
    database.session.flush()  # the same name in the catalog and for two users is fine

    database.session.add(Exercise(name="Squat", muscle_group="Legs"))
    with pytest.raises(IntegrityError):
        database.session.flush()


def test_deleting_a_user_deletes_their_data(database):
    user = make_user(database)
    exercise = Exercise(name="Mine", muscle_group="Legs", user_id=user.id)
    workout = make_workout(database, user)
    workout.sets.append(WorkoutSet(exercise=exercise, position=1, reps=5, weight_kg=Decimal(60)))
    database.session.commit()

    database.session.execute(database.delete(User).where(User.id == user.id))
    database.session.commit()

    for model in (Workout, WorkoutSet, Exercise):
        assert (
            database.session.scalar(database.select(database.func.count()).select_from(model)) == 0
        )


def test_logged_exercises_cannot_be_deleted(database):
    user = make_user(database)
    exercise = Exercise(name="Squat", muscle_group="Legs")
    workout = make_workout(database, user)
    workout.sets.append(WorkoutSet(exercise=exercise, position=1, reps=5, weight_kg=Decimal(60)))
    database.session.commit()

    database.session.execute(database.delete(Exercise).where(Exercise.id == exercise.id))
    with pytest.raises(IntegrityError):  # the check is deferred to commit
        database.session.commit()


def test_sets_come_back_in_order(database):
    user = make_user(database)
    exercise = Exercise(name="Squat", muscle_group="Legs")
    workout = make_workout(database, user)
    for position in (3, 1, 2):
        database.session.add(
            WorkoutSet(
                workout=workout,
                exercise=exercise,
                position=position,
                reps=5,
                weight_kg=Decimal(60),
            )
        )
    database.session.commit()
    database.session.expire_all()
    assert [s.position for s in database.session.get(Workout, workout.id).sets] == [1, 2, 3]


def test_seed_loads_catalog_and_demo_account(database):
    assert seed_database(TODAY) is True

    demo = database.session.scalar(database.select(User).filter_by(email=DEMO_EMAIL))
    assert len(demo.workouts) == len(DEMO_WORKOUTS)
    catalog = database.session.scalars(database.select(Exercise).filter_by(user_id=None)).all()
    assert len(catalog) == len(CATALOG)
    statuses = {w.effective_status(TODAY) for w in demo.workouts}
    assert statuses == {"completed", "skipped", "missed", "planned"}


def test_seed_can_run_twice(database):
    seed_database(TODAY)
    assert seed_database(TODAY) is False
    count = database.session.scalar(database.select(database.func.count()).select_from(Workout))
    assert count == len(DEMO_WORKOUTS)


def test_seed_refuses_outside_development(database, db_app):
    db_app.config["APP_ENV"] = "production"
    try:
        with pytest.raises(RuntimeError, match="development"):
            seed_database(TODAY)
    finally:
        db_app.config["APP_ENV"] = "development"


def test_seed_command_reports_what_it_did(database, db_app):
    runner = db_app.test_cli_runner()
    assert "Seed data loaded." in runner.invoke(seed_command).output
    assert "already loaded" in runner.invoke(seed_command).output


def test_seed_command_fails_cleanly_outside_development(database, db_app):
    db_app.config["APP_ENV"] = "production"
    try:
        result = db_app.test_cli_runner().invoke(seed_command)
    finally:
        db_app.config["APP_ENV"] = "development"
    assert result.exit_code == 1
    assert "only be loaded in development" in result.output


def test_catalog_migration_skips_existing_names_and_keeps_logged_exercises(database, db_app):
    from flask_migrate import downgrade, upgrade

    downgrade(revision="0001")
    database.session.add(Exercise(name="Bench Press", muscle_group="Chest"))
    database.session.commit()

    upgrade()  # must not fail on, or duplicate, the existing Bench Press
    names = database.session.scalars(database.select(Exercise.name)).all()
    assert sorted(names) == sorted(name for name, _ in CATALOG)

    user = make_user(database)
    squat = database.session.scalar(database.select(Exercise).filter_by(name="Back Squat"))
    workout = make_workout(database, user)
    workout.sets.append(WorkoutSet(exercise=squat, position=1, reps=5, weight_kg=Decimal(100)))
    database.session.commit()

    downgrade(revision="0001")  # removes the catalog, except what has been logged
    assert database.session.scalars(database.select(Exercise.name)).all() == ["Back Squat"]
    upgrade()
