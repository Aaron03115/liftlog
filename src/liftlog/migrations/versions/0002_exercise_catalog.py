"""Add the shared exercise catalog, so production has exercises to choose from.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-12
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

# A frozen copy: a migration must keep doing the same thing even if the app's catalog changes.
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


def _quote(text):
    return "'" + text.replace("'", "''") + "'"


def upgrade():
    # Literal SQL from the constants above (no user input), so it also works with --sql.
    values = ", ".join(f"({_quote(name)}, {_quote(group)})" for name, group in CATALOG)
    op.execute(
        f"INSERT INTO exercises (name, muscle_group) VALUES {values} "  # noqa: S608
        "ON CONFLICT (name) WHERE user_id IS NULL DO NOTHING"
    )


def downgrade():
    # Remove catalog exercises that nobody has logged; logged ones must stay.
    names = ", ".join(_quote(name) for name, _ in CATALOG)
    op.execute(
        f"DELETE FROM exercises e WHERE e.user_id IS NULL AND e.name IN ({names}) "  # noqa: S608
        "AND NOT EXISTS (SELECT 1 FROM workout_sets s WHERE s.exercise_id = e.id)"
    )
