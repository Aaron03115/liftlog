"""The workout calendar, workout pages, logged sets, custom exercises and the progress page."""

import datetime as dt
from collections import defaultdict
from decimal import Decimal

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from flask_wtf import FlaskForm
from sqlalchemy import func, or_
from wtforms import (
    DateField,
    DecimalField,
    IntegerField,
    SelectField,
    StringField,
    TextAreaField,
)
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, InputRequired, Length, NumberRange, Optional

from liftlog import progress, units
from liftlog.auth import login_required, safe_next
from liftlog.catalog import MUSCLE_GROUPS
from liftlog.db import db
from liftlog.models import WORKOUT_STATUSES, Exercise, Workout, WorkoutSet
from liftlog.months import month_weeks, parse_date, parse_month, shift_month

bp = Blueprint("workouts", __name__)

STATUS_LABELS = {
    "planned": "Planned",
    "completed": "Completed",
    "skipped": "Skipped",
    "missed": "Missed",
}
# Shown next to the label, so status never depends on color alone.
STATUS_ICONS = {"planned": "○", "completed": "✓", "skipped": "–", "missed": "!"}


def today() -> dt.date:
    """Today's date; tests replace this to get a fixed date."""
    return dt.date.today()


class WorkoutForm(FlaskForm):
    title = StringField("Title", validators=[DataRequired(), Length(max=80)])
    scheduled_on = DateField("Date", validators=[DataRequired()])
    status = SelectField(
        "Status",
        choices=[SelectChoice(s, STATUS_LABELS[s]) for s in WORKOUT_STATUSES],
        default="planned",
    )
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=2000)])


class SetForm(FlaskForm):
    exercise_id = SelectField("Exercise", coerce=int, validators=[DataRequired()])
    reps = IntegerField("Reps", validators=[InputRequired(), NumberRange(min=1, max=1000)])
    weight = DecimalField(
        "Weight", places=2, validators=[InputRequired(), NumberRange(min=0, max=2000)]
    )


class ExerciseForm(FlaskForm):
    name = StringField("Exercise name", validators=[DataRequired(), Length(max=80)])
    muscle_group = SelectField("Muscle group", choices=[SelectChoice(m, m) for m in MUSCLE_GROUPS])


def _template_context() -> dict:
    return {"status_labels": STATUS_LABELS, "status_icons": STATUS_ICONS, "today": today()}


@bp.app_context_processor
def inject_units():
    return {"show_weight": units.display}


def own_workout(workout_id: int) -> Workout:
    """The logged-in user's workout, or 404. Other users' workouts look nonexistent."""
    workout = db.session.scalar(
        db.select(Workout).where(Workout.id == workout_id, Workout.user_id == g.user.id)
    )
    if workout is None:
        abort(404)
    return workout


def exercise_choices() -> list[SelectChoice]:
    """The catalog plus the user's own exercises, by name."""
    rows = db.session.scalars(
        db.select(Exercise)
        .where(or_(Exercise.user_id.is_(None), Exercise.user_id == g.user.id))
        .order_by(func.lower(Exercise.name))
    )
    return [SelectChoice(e.id, f"{e.name} ({e.muscle_group})") for e in rows]


def _set_form() -> SetForm:
    form = SetForm(prefix="set")
    form.exercise_id.choices = exercise_choices()
    return form


def _render_detail(workout, edit_form=None, set_form=None, exercise_form=None, status=200):
    return (
        render_template(
            "workouts/detail.html",
            workout=workout,
            edit_form=edit_form or WorkoutForm(obj=workout, prefix="edit"),
            set_form=set_form or _set_form(),
            exercise_form=exercise_form or ExerciseForm(prefix="exercise"),
            **_template_context(),
        ),
        status,
    )


@bp.get("/calendar")
@login_required
def calendar():
    month_start = parse_month(request.args.get("month"), today())
    weeks = month_weeks(month_start)
    workouts = db.session.scalars(
        db.select(Workout)
        .where(
            Workout.user_id == g.user.id,
            Workout.scheduled_on.between(weeks[0][0], weeks[-1][-1]),
        )
        .order_by(Workout.scheduled_on, Workout.id)
    ).all()
    by_day = defaultdict(list)
    for workout in workouts:
        by_day[workout.scheduled_on].append(workout)
    in_month = any(day.month == month_start.month for day in by_day)
    return render_template(
        "workouts/calendar.html",
        month_start=month_start,
        weeks=weeks,
        by_day=by_day,
        has_workouts=in_month,
        prev_month=shift_month(month_start, -1),
        next_month=shift_month(month_start, 1),
        **_template_context(),
    )


@bp.route("/workouts/new", methods=["GET", "POST"])
@login_required
def new_workout():
    form = WorkoutForm()
    if request.method == "GET":
        form.scheduled_on.data = parse_date(request.args.get("date")) or today()
    if form.validate_on_submit():
        workout = Workout(
            user_id=g.user.id,
            title=form.title.data.strip(),
            scheduled_on=form.scheduled_on.data,
            status=form.status.data,
            notes=form.notes.data or None,
        )
        db.session.add(workout)
        db.session.commit()
        flash("Workout saved. Add your sets below.", "success")
        return redirect(url_for("workouts.workout_detail", workout_id=workout.id))
    status = 422 if request.method == "POST" else 200
    return render_template("workouts/new.html", form=form, **_template_context()), status


@bp.get("/workouts/<int:workout_id>")
@login_required
def workout_detail(workout_id):
    return _render_detail(own_workout(workout_id))


@bp.post("/workouts/<int:workout_id>/edit")
@login_required
def edit_workout(workout_id):
    workout = own_workout(workout_id)
    form = WorkoutForm(prefix="edit")
    if not form.validate_on_submit():
        return _render_detail(workout, edit_form=form, status=422)
    workout.title = form.title.data.strip()
    workout.scheduled_on = form.scheduled_on.data
    workout.status = form.status.data
    workout.notes = form.notes.data or None
    db.session.commit()
    flash("Workout updated.", "success")
    return redirect(url_for("workouts.workout_detail", workout_id=workout.id))


@bp.post("/workouts/<int:workout_id>/delete")
@login_required
def delete_workout(workout_id):
    workout = own_workout(workout_id)
    month = workout.scheduled_on.strftime("%Y-%m")
    db.session.delete(workout)
    db.session.commit()
    flash("Workout deleted.", "info")
    return redirect(url_for("workouts.calendar", month=month))


@bp.post("/workouts/<int:workout_id>/sets")
@login_required
def add_set(workout_id):
    workout = own_workout(workout_id)
    form = _set_form()  # only the catalog and the user's own exercises are valid choices
    if not form.validate_on_submit():
        return _render_detail(workout, set_form=form, status=422)
    next_position = max((s.position for s in workout.sets), default=0) + 1
    workout.sets.append(
        WorkoutSet(
            position=next_position,
            exercise_id=form.exercise_id.data,
            reps=form.reps.data,
            weight_kg=units.to_kg(Decimal(form.weight.data), g.user.weight_unit),
        )
    )
    db.session.commit()
    return redirect(url_for("workouts.workout_detail", workout_id=workout.id) + "#sets")


@bp.post("/workouts/<int:workout_id>/sets/<int:set_id>/delete")
@login_required
def delete_set(workout_id, set_id):
    workout = own_workout(workout_id)
    logged = next((s for s in workout.sets if s.id == set_id), None)
    if logged is None:
        abort(404)
    workout.sets.remove(logged)
    db.session.commit()
    return redirect(url_for("workouts.workout_detail", workout_id=workout.id) + "#sets")


@bp.post("/exercises")
@login_required
def add_exercise():
    form = ExerciseForm(prefix="exercise")
    back = safe_next(request.form.get("next")) or url_for("workouts.calendar")
    if not form.validate_on_submit():
        flash("Enter an exercise name of up to 80 characters.", "error")
        return redirect(back)
    name = " ".join(form.name.data.split())
    taken = db.session.scalar(
        db.select(Exercise.id).where(
            func.lower(Exercise.name) == name.lower(),
            or_(Exercise.user_id.is_(None), Exercise.user_id == g.user.id),
        )
    )
    if taken is not None:
        flash(f"“{name}” is already in your exercise list.", "error")
        return redirect(back)
    db.session.add(Exercise(user_id=g.user.id, name=name, muscle_group=form.muscle_group.data))
    db.session.commit()
    flash(f"Added “{name}” to your exercises.", "success")
    return redirect(back)


@bp.get("/progress")
@login_required
def progress_page():
    summary = progress.get_progress(g.user.id, today())
    volumes = [
        (dt.date.fromisoformat(w["week_start"]), Decimal(w["volume_kg"]))
        for w in summary["weekly_volume_kg"]
    ]
    peak = max((v for _, v in volumes), default=Decimal(0))
    return render_template(
        "workouts/progress.html",
        summary=summary,
        records=[
            {**r, "estimated_1rm_kg": Decimal(r["estimated_1rm_kg"]),
             "weight_kg": Decimal(r["weight_kg"]), "day": dt.date.fromisoformat(r["day"])}
            for r in summary["personal_records"]
        ],
        volumes=[(start, v, int(v * 100 / peak) if peak else 0) for start, v in volumes],
        **_template_context(),
    )  # fmt: skip


@bp.post("/settings/unit")
@login_required
def set_unit():
    unit = request.form.get("unit")
    if unit not in units.UNITS:
        abort(400)
    g.user.weight_unit = unit
    db.session.commit()
    return redirect(safe_next(request.form.get("next")) or url_for("workouts.progress_page"))


def upcoming_workouts(limit: int = 5) -> list[Workout]:
    """The logged-in user's next planned workouts, from today on."""
    return db.session.scalars(
        db.select(Workout)
        .where(
            Workout.user_id == g.user.id,
            Workout.status == "planned",
            Workout.scheduled_on >= today(),
        )
        .order_by(Workout.scheduled_on, Workout.id)
        .limit(limit)
    ).all()
