"""The progress summary, its Redis cache, and cache invalidation."""

import datetime as dt
from decimal import Decimal

import pytest

from liftlog import cache, progress
from liftlog.models import Exercise, User, Workout, WorkoutSet

pytestmark = pytest.mark.db
TODAY = dt.date(2026, 12, 6)  # Sunday


@pytest.fixture()
def lifter(database):
    """A user with one completed bench workout this week, one skipped and one planned."""
    bench = Exercise(name="Bench Press", muscle_group="Chest")
    user = User(email="lifter@example.com", display_name="Lifter", password_hash="x")
    done = Workout(title="Push", scheduled_on=dt.date(2026, 12, 2), status="completed")
    done.sets = [
        WorkoutSet(position=1, exercise=bench, reps=5, weight_kg=Decimal(100)),
        WorkoutSet(position=2, exercise=bench, reps=8, weight_kg=Decimal(90)),
    ]
    skipped = Workout(title="Push", scheduled_on=dt.date(2026, 11, 25), status="skipped")
    skipped.sets = [WorkoutSet(position=1, exercise=bench, reps=1, weight_kg=Decimal(200))]
    planned = Workout(title="Push", scheduled_on=dt.date(2026, 12, 9))
    user.workouts = [done, skipped, planned]
    database.session.add(user)
    database.session.commit()
    return user


@pytest.fixture()
def count_computations(monkeypatch):
    calls = []
    real = progress.compute_progress

    def counting(user_id, today):
        calls.append(user_id)
        return real(user_id, today)

    monkeypatch.setattr(progress, "compute_progress", counting)
    return calls


def add_set(database, user, reps, kg):
    workout = database.session.scalar(
        database.select(Workout).filter_by(user_id=user.id, status="completed")
    )
    bench = database.session.scalar(database.select(Exercise).filter_by(name="Bench Press"))
    workout.sets.append(
        WorkoutSet(position=len(workout.sets) + 1, exercise=bench, reps=reps, weight_kg=kg)
    )


def test_summary_counts_only_completed_workouts(lifter):
    summary = progress.compute_progress(lifter.id, TODAY)
    assert summary["completed_workouts"] == 1
    assert summary["weekly_streak"] == 1
    # 100 kg x 5 (est. 116.67) beats 90 kg x 8 (est. 114.00); the skipped 200 kg single is ignored.
    assert summary["personal_records"] == [
        {
            "exercise": "Bench Press",
            "estimated_1rm_kg": "116.67",
            "weight_kg": "100",
            "reps": 5,
            "day": "2026-12-02",
        }
    ]
    assert summary["weekly_volume_kg"][-1] == {"week_start": "2026-11-30", "volume_kg": "1220"}


def test_summary_is_served_from_the_cache(lifter, redis_cache, count_computations):
    first = progress.get_progress(lifter.id, TODAY)
    second = progress.get_progress(lifter.id, TODAY)
    assert first == second
    assert count_computations == [lifter.id]
    assert redis_cache.exists(progress.cache_key(lifter.id))


def test_logging_a_set_clears_the_cached_summary(lifter, redis_cache, database):
    progress.get_progress(lifter.id, TODAY)
    add_set(database, lifter, reps=3, kg=Decimal(120))
    database.session.commit()

    assert not redis_cache.exists(progress.cache_key(lifter.id))
    record = progress.get_progress(lifter.id, TODAY)["personal_records"][0]
    assert record["estimated_1rm_kg"] == "132"  # 120 kg x 3


def test_rolled_back_changes_keep_the_cache(lifter, redis_cache, database):
    progress.get_progress(lifter.id, TODAY)
    add_set(database, lifter, reps=3, kg=Decimal(120))
    database.session.flush()
    database.session.rollback()
    assert redis_cache.exists(progress.cache_key(lifter.id))


def test_changes_for_one_user_keep_other_users_cached(lifter, redis_cache, database):
    other = User(email="other@example.com", display_name="Other", password_hash="x")
    database.session.add(other)
    database.session.commit()
    progress.get_progress(other.id, TODAY)

    add_set(database, lifter, reps=3, kg=Decimal(120))
    database.session.commit()
    assert redis_cache.exists(progress.cache_key(other.id))


def test_a_summary_from_yesterday_is_recomputed(lifter, redis_cache, count_computations):
    progress.get_progress(lifter.id, TODAY - dt.timedelta(days=1))
    progress.get_progress(lifter.id, TODAY)
    assert count_computations == [lifter.id, lifter.id]


def test_progress_works_when_redis_is_down(lifter, db_app, count_computations):
    db_app.config["REDIS_URL"] = "redis://127.0.0.1:1/1"
    cache.init_app(db_app)
    try:
        first = progress.get_progress(lifter.id, TODAY)
        progress.get_progress(lifter.id, TODAY)
    finally:
        db_app.config["REDIS_URL"] = None
        cache.init_app(db_app)
    assert first["completed_workouts"] == 1
    assert count_computations == [lifter.id, lifter.id]  # computed each time, no errors
