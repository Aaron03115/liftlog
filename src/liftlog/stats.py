"""Progress calculations. Pure functions over plain data, so they need no database."""

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class LoggedSet:
    """One set from a completed workout."""

    day: dt.date
    exercise: str
    reps: int
    weight_kg: Decimal


@dataclass(frozen=True)
class PersonalRecord:
    exercise: str
    estimated_1rm_kg: Decimal
    weight_kg: Decimal
    reps: int
    day: dt.date


def format_kg(value: Decimal) -> str:
    """Kilograms as text without trailing zeros: 100.00 -> "100", 62.50 -> "62.5".

    PostgreSQL returns NUMERIC(6,2) values with two decimals, which would otherwise
    leak into the cache and the page.
    """
    text = f"{value:f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def estimated_one_rep_max(weight_kg: Decimal, reps: int) -> Decimal:
    """Epley estimate of the most weight that could be lifted once, to 0.01 kg.

    A single rep is its own one-rep max. Pages round for display, after any conversion to
    pounds; rounding to 0.1 kg here first would show 225 lb x 5 as 262.6 lb, not 262.5.
    """
    if reps < 1:
        raise ValueError("reps must be at least 1")
    if reps == 1:
        return weight_kg.quantize(Decimal("0.01"))
    return (weight_kg * (1 + Decimal(reps) / 30)).quantize(Decimal("0.01"))


def personal_records(sets: Iterable[LoggedSet]) -> list[PersonalRecord]:
    """Best estimated one-rep max per exercise, sorted by exercise name.

    Ties go to the earliest set, since that is when the record was first reached.
    Bodyweight sets (0 kg) are ignored.
    """
    best: dict[str, PersonalRecord] = {}
    for s in sorted(sets, key=lambda s: s.day):
        if s.weight_kg <= 0:
            continue
        e1rm = estimated_one_rep_max(s.weight_kg, s.reps)
        current = best.get(s.exercise)
        if current is None or e1rm > current.estimated_1rm_kg:
            best[s.exercise] = PersonalRecord(s.exercise, e1rm, s.weight_kg, s.reps, s.day)
    return [best[name] for name in sorted(best)]


def week_start(day: dt.date) -> dt.date:
    """The Monday of the week containing `day`."""
    return day - dt.timedelta(days=day.weekday())


def weekly_volume(
    sets: Iterable[LoggedSet], today: dt.date, weeks: int = 8
) -> list[tuple[dt.date, Decimal]]:
    """Total volume (reps x kg) for each of the last `weeks` weeks, oldest first.

    Weeks start on Monday and include the current week; weeks without sets are 0.
    """
    starts = [week_start(today) - dt.timedelta(weeks=n) for n in range(weeks - 1, -1, -1)]
    totals = dict.fromkeys(starts, Decimal(0))
    for s in sets:
        start = week_start(s.day)
        if start in totals and s.day <= today:
            totals[start] += s.reps * s.weight_kg
    return list(totals.items())


def weekly_streak(completed_days: Iterable[dt.date], today: dt.date) -> int:
    """Consecutive weeks, up to now, with at least one completed workout.

    The current week counts if it has a workout. If it doesn't yet, the streak is
    still alive and counts back from last week.
    """
    weeks = {week_start(d) for d in completed_days if d <= today}
    start = week_start(today)
    if start not in weeks:
        start -= dt.timedelta(weeks=1)
    streak = 0
    while start in weeks:
        streak += 1
        start -= dt.timedelta(weeks=1)
    return streak
