"""Rules that do not need a database."""

import datetime as dt

import pytest

from liftlog.models import Workout

TODAY = dt.date(2026, 12, 6)


@pytest.mark.parametrize(
    ("status", "days_from_today", "shown"),
    [
        ("planned", -1, "missed"),
        ("planned", 0, "planned"),
        ("planned", 3, "planned"),
        ("completed", -1, "completed"),
        ("skipped", -1, "skipped"),
    ],
)
def test_effective_status(status, days_from_today, shown):
    workout = Workout(status=status, scheduled_on=TODAY + dt.timedelta(days=days_from_today))
    assert workout.effective_status(TODAY) == shown
