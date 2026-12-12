"""A user's progress summary, cached in Redis and invalidated when their workouts change."""

import datetime as dt
from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import Session

from liftlog import cache, stats
from liftlog.db import db
from liftlog.models import Exercise, Workout, WorkoutSet

CACHE_TTL_SECONDS = 24 * 60 * 60
_PENDING_KEY = "liftlog_progress_invalidate"


def cache_key(user_id: int) -> str:
    return f"progress:v1:{user_id}"


def compute_progress(user_id: int, today: dt.date) -> dict[str, Any]:
    """Calculate the summary from the database, in a JSON-ready form."""
    rows = db.session.execute(
        db.select(Workout.scheduled_on, Exercise.name, WorkoutSet.reps, WorkoutSet.weight_kg)
        .join(WorkoutSet.workout)
        .join(WorkoutSet.exercise)
        .where(Workout.user_id == user_id, Workout.status == "completed")
    ).all()
    sets = [stats.LoggedSet(day, name, reps, kg) for day, name, reps, kg in rows]
    completed_days = db.session.scalars(
        db.select(Workout.scheduled_on).where(
            Workout.user_id == user_id, Workout.status == "completed"
        )
    ).all()

    return {
        "as_of": today.isoformat(),
        "personal_records": [
            {
                "exercise": r.exercise,
                "estimated_1rm_kg": stats.format_kg(r.estimated_1rm_kg),
                "weight_kg": stats.format_kg(r.weight_kg),
                "reps": r.reps,
                "day": r.day.isoformat(),
            }
            for r in stats.personal_records(sets)
        ],
        "weekly_volume_kg": [
            {"week_start": start.isoformat(), "volume_kg": stats.format_kg(volume)}
            for start, volume in stats.weekly_volume(sets, today)
        ],
        "weekly_streak": stats.weekly_streak(completed_days, today),
        "completed_workouts": len(completed_days),
    }


def get_progress(user_id: int, today: dt.date) -> dict[str, Any]:
    """The summary from the cache if it was computed today, otherwise freshly computed.

    The date check matters because the streak and weekly volume depend on today's date.
    """
    cached = cache.get_json(cache_key(user_id))
    if cached is not None and cached.get("as_of") == today.isoformat():
        return cached
    summary = compute_progress(user_id, today)
    cache.set_json(cache_key(user_id), summary, CACHE_TTL_SECONDS)
    return summary


# Invalidation: note whose workouts changed during a flush, and clear their cached
# summaries only after the transaction commits (a rollback changes nothing).
# Bulk statements such as session.execute(delete(...)) bypass these events; entries
# still expire after CACHE_TTL_SECONDS.


@event.listens_for(Session, "after_flush")
def _collect_changed_users(session: Session, _context) -> None:
    pending: set[int] = session.info.setdefault(_PENDING_KEY, set())
    with session.no_autoflush:
        for obj in (*session.new, *session.dirty, *session.deleted):
            if isinstance(obj, Workout):
                pending.add(obj.user_id)
            elif isinstance(obj, WorkoutSet):
                workout = obj.workout or session.get(Workout, obj.workout_id)
                if workout is not None:
                    pending.add(workout.user_id)


@event.listens_for(Session, "after_commit")
def _invalidate_after_commit(session: Session) -> None:
    user_ids = session.info.pop(_PENDING_KEY, set())
    if user_ids:
        cache.delete(*(cache_key(uid) for uid in user_ids))


@event.listens_for(Session, "after_rollback")
def _forget_after_rollback(session: Session) -> None:
    session.info.pop(_PENDING_KEY, None)
