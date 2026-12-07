"""Database tables. Every change here needs a migration in migrations/versions/."""

import datetime as dt
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from liftlog.db import db

WEIGHT_UNITS = ("lb", "kg")
WORKOUT_STATUSES = ("planned", "completed", "skipped")


class User(db.Model):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("weight_unit IN ('lb', 'kg')", name="weight_unit"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(80))
    weight_unit: Mapped[str] = mapped_column(String(2), server_default="lb")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    workouts: Mapped[list["Workout"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )


class Exercise(db.Model):
    """An exercise in the shared catalog (user_id is NULL) or a user's own exercise."""

    __tablename__ = "exercises"
    __table_args__ = (
        # Names are unique within the catalog, and within each user's own exercises.
        Index(
            "uq_exercises_catalog_name",
            "name",
            unique=True,
            postgresql_where=text("user_id IS NULL"),
        ),
        Index(
            "uq_exercises_user_name",
            "user_id",
            "name",
            unique=True,
            postgresql_where=text("user_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(80))
    muscle_group: Mapped[str] = mapped_column(String(40))


class Workout(db.Model):
    """One workout on one day."""

    __tablename__ = "workouts"
    __table_args__ = (
        CheckConstraint("status IN ('planned', 'completed', 'skipped')", name="status"),
        Index("ix_workouts_user_id_scheduled_on", "user_id", "scheduled_on"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(80))
    scheduled_on: Mapped[dt.date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10), server_default="planned")
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    user: Mapped[User] = relationship(back_populates="workouts")
    sets: Mapped[list["WorkoutSet"]] = relationship(
        back_populates="workout",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="WorkoutSet.position",
    )

    def effective_status(self, today: dt.date) -> str:
        """Status to show: a planned workout whose day has passed counts as missed."""
        if self.status == "planned" and self.scheduled_on < today:
            return "missed"
        return self.status


class WorkoutSet(db.Model):
    """One set of one exercise. Weight is stored in kilograms and converted for display."""

    __tablename__ = "workout_sets"
    __table_args__ = (
        UniqueConstraint("workout_id", "position", name="uq_workout_sets_workout_id_position"),
        CheckConstraint("reps > 0", name="reps_positive"),
        CheckConstraint("weight_kg >= 0", name="weight_not_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    workout_id: Mapped[int] = mapped_column(ForeignKey("workouts.id", ondelete="CASCADE"))
    # An exercise that has been logged cannot be deleted on its own. The check is deferred
    # to commit because deleting a user cascades to their exercises and, separately, to
    # their workouts and sets; checked any earlier, the exercises step can run while the
    # sets still exist and the user cannot be deleted.
    exercise_id: Mapped[int] = mapped_column(
        ForeignKey("exercises.id", deferrable=True, initially="DEFERRED")
    )
    position: Mapped[int] = mapped_column(Integer)
    reps: Mapped[int] = mapped_column(Integer)
    weight_kg: Mapped[Decimal] = mapped_column(Numeric(6, 2))

    workout: Mapped[Workout] = relationship(back_populates="sets")
    exercise: Mapped[Exercise] = relationship()
