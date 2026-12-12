import datetime as dt
from decimal import Decimal

import pytest

from liftlog.stats import (
    LoggedSet,
    estimated_one_rep_max,
    format_kg,
    personal_records,
    week_start,
    weekly_streak,
    weekly_volume,
)

# A Sunday, so the current week started on Monday 2026-11-30.
TODAY = dt.date(2026, 12, 6)


def logged(day, exercise="Bench Press", reps=5, kg="100"):
    return LoggedSet(day, exercise, reps, Decimal(kg))


@pytest.mark.parametrize(
    ("kg", "reps", "expected"),
    [("100", 1, "100.00"), ("100", 5, "116.67"), ("60", 10, "80.00"), ("62.5", 8, "79.17")],
)
def test_estimated_one_rep_max(kg, reps, expected):
    assert estimated_one_rep_max(Decimal(kg), reps) == Decimal(expected)


def test_estimated_one_rep_max_rejects_zero_reps():
    with pytest.raises(ValueError, match="reps"):
        estimated_one_rep_max(Decimal(100), 0)


def test_personal_records_keep_the_best_estimate_per_exercise():
    records = personal_records(
        [
            logged(dt.date(2026, 11, 1), reps=5, kg="100"),  # 116.67
            logged(dt.date(2026, 11, 8), reps=1, kg="115"),  # 115.00, heavier but lower
            logged(dt.date(2026, 11, 15), reps=8, kg="95"),  # 120.33, the record
            logged(dt.date(2026, 11, 3), exercise="Back Squat", reps=5, kg="140"),
        ]
    )
    assert [(r.exercise, r.estimated_1rm_kg, r.day) for r in records] == [
        ("Back Squat", Decimal("163.33"), dt.date(2026, 11, 3)),
        ("Bench Press", Decimal("120.33"), dt.date(2026, 11, 15)),
    ]


def test_personal_record_ties_go_to_the_first_time():
    later, earlier = dt.date(2026, 11, 20), dt.date(2026, 11, 10)
    records = personal_records([logged(later), logged(earlier)])
    assert records[0].day == earlier


def test_personal_records_ignore_bodyweight_sets():
    assert personal_records([logged(TODAY, exercise="Pull-Up", kg="0")]) == []


def test_week_start_is_monday():
    assert week_start(dt.date(2026, 12, 6)) == dt.date(2026, 11, 30)
    assert week_start(dt.date(2026, 11, 30)) == dt.date(2026, 11, 30)


def test_weekly_volume_fills_empty_weeks_and_ignores_older_or_future_sets():
    volume = weekly_volume(
        [
            logged(dt.date(2026, 12, 1), reps=5, kg="100"),  # this week: 500
            logged(dt.date(2026, 12, 6), reps=10, kg="20"),  # this week: 200
            logged(dt.date(2026, 11, 18), reps=3, kg="50"),  # two weeks ago: 150
            logged(dt.date(2026, 10, 1), reps=5, kg="100"),  # before the window
            logged(dt.date(2026, 12, 7), reps=5, kg="100"),  # tomorrow
        ],
        TODAY,
        weeks=3,
    )
    assert volume == [
        (dt.date(2026, 11, 16), Decimal(150)),
        (dt.date(2026, 11, 23), Decimal(0)),
        (dt.date(2026, 11, 30), Decimal(700)),
    ]


@pytest.mark.parametrize(
    ("days", "expected"),
    [
        ([], 0),
        ([dt.date(2026, 12, 2)], 1),  # this week only
        ([dt.date(2026, 11, 25), dt.date(2026, 11, 18)], 2),  # none yet this week: still alive
        ([dt.date(2026, 12, 1), dt.date(2026, 11, 24), dt.date(2026, 11, 10)], 2),  # gap
        ([dt.date(2026, 11, 11)], 0),  # last workout three weeks ago
        ([dt.date(2026, 12, 1), dt.date(2026, 12, 3), dt.date(2026, 12, 5)], 1),  # same week
        ([dt.date(2026, 12, 8)], 0),  # future workouts don't count
    ],
)
def test_weekly_streak(days, expected):
    assert weekly_streak(days, TODAY) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("100.00", "100"),
        ("62.50", "62.5"),
        ("116.7", "116.7"),
        ("0.00", "0"),
        ("1220.0000", "1220"),
        ("100", "100"),
        ("1E+2", "100"),
    ],
)
def test_format_kg_drops_trailing_zeros(value, expected):
    assert format_kg(Decimal(value)) == expected
