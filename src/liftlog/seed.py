"""Development seed data: the exercise catalog and a demo account with sample workouts."""

import datetime as dt
from decimal import Decimal

import click
from flask import current_app
from flask.cli import with_appcontext
from werkzeug.security import generate_password_hash

from liftlog.db import db
from liftlog.models import Exercise, User, Workout, WorkoutSet

CATALOG = [
    ("Back Squat", "Legs"),
    ("Front Squat", "Legs"),
    ("Romanian Deadlift", "Legs"),
    ("Leg Press", "Legs"),
    ("Deadlift", "Back"),
    ("Pull-Up", "Back"),
    ("Barbell Row", "Back"),
    ("Lat Pulldown", "Back"),
    ("Bench Press", "Chest"),
    ("Incline Dumbbell Press", "Chest"),
    ("Push-Up", "Chest"),
    ("Overhead Press", "Shoulders"),
    ("Lateral Raise", "Shoulders"),
    ("Barbell Curl", "Arms"),
    ("Triceps Pushdown", "Arms"),
    ("Plank", "Core"),
]

DEMO_EMAIL = "demo@liftlog.test"
# Development-only account; seeding refuses to run in production.
DEMO_PASSWORD = "liftlog-demo"  # noqa: S105

# (days from today, title, status, [(exercise, reps, kg) per set])
DEMO_WORKOUTS = [
    (-9, "Push", "completed", [("Bench Press", 8, "60"), ("Bench Press", 8, "60"),
                               ("Overhead Press", 10, "35")]),
    (-7, "Pull", "completed", [("Deadlift", 5, "100"), ("Barbell Row", 8, "50")]),
    (-5, "Legs", "completed", [("Back Squat", 5, "80"), ("Back Squat", 5, "80"),
                               ("Romanian Deadlift", 8, "60")]),
    (-3, "Push", "skipped", []),
    (-2, "Pull", "planned", []),
    (-1, "Push", "completed", [("Bench Press", 8, "62.5"), ("Bench Press", 7, "62.5"),
                               ("Overhead Press", 10, "35")]),
    (1, "Legs", "planned", []),
    (3, "Push", "planned", []),
]  # fmt: skip


def seed_database(today: dt.date) -> bool:
    """Load the seed data. Safe to run again: returns False if it was already loaded."""
    if current_app.config["APP_ENV"] != "development":
        raise RuntimeError("Seed data may only be loaded in development")

    existing = {e.name for e in db.session.scalars(db.select(Exercise).filter_by(user_id=None))}
    db.session.add_all(
        Exercise(name=name, muscle_group=group) for name, group in CATALOG if name not in existing
    )
    db.session.flush()

    if db.session.scalar(db.select(User).filter_by(email=DEMO_EMAIL)):
        db.session.commit()
        return False

    catalog = {e.name: e for e in db.session.scalars(db.select(Exercise).filter_by(user_id=None))}
    demo = User(
        email=DEMO_EMAIL,
        display_name="Demo Lifter",
        password_hash=generate_password_hash(DEMO_PASSWORD),
    )
    for offset, title, status, sets in DEMO_WORKOUTS:
        workout = Workout(
            title=title, status=status, scheduled_on=today + dt.timedelta(days=offset)
        )
        workout.sets = [
            WorkoutSet(position=i, exercise=catalog[name], reps=reps, weight_kg=Decimal(kg))
            for i, (name, reps, kg) in enumerate(sets, start=1)
        ]
        demo.workouts.append(workout)
    db.session.add(demo)
    db.session.commit()
    return True


@click.command("seed")
@with_appcontext
def seed_command() -> None:
    """Load development seed data into the database."""
    try:
        loaded = seed_database(dt.date.today())
    except RuntimeError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo("Seed data loaded." if loaded else "Seed data was already loaded.")
