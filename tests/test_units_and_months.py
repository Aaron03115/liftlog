import datetime as dt
from decimal import Decimal

import pytest

from liftlog.months import month_weeks, parse_date, parse_month, shift_month
from liftlog.units import display, from_kg, to_kg

TODAY = dt.date(2026, 12, 12)


@pytest.mark.parametrize(
    ("value", "unit", "kg"),
    [("225", "lb", "102.06"), ("45", "lb", "20.41"), ("100", "kg", "100.00"), ("0", "lb", "0.00")],
)
def test_to_kg(value, unit, kg):
    assert to_kg(Decimal(value), unit) == Decimal(kg)


@pytest.mark.parametrize("pounds", ["45", "135", "225", "315", "2.5", "1000"])
def test_pounds_survive_a_round_trip(pounds):
    assert from_kg(to_kg(Decimal(pounds), "lb"), "lb") == Decimal(pounds)


def test_display_uses_the_users_unit_without_trailing_zeros():
    assert display(Decimal("102.06"), "lb") == "225 lb"
    assert display(Decimal("102.06"), "kg") == "102.1 kg"
    assert display(Decimal("100.00"), "kg") == "100 kg"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2026-03", dt.date(2026, 3, 1)),
        ("garbage", dt.date(2026, 12, 1)),
        ("2026-13", dt.date(2026, 12, 1)),
        ("1999-01", dt.date(2026, 12, 1)),
        (None, dt.date(2026, 12, 1)),
    ],
)
def test_parse_month_falls_back_to_this_month(value, expected):
    assert parse_month(value, TODAY) == expected


@pytest.mark.parametrize(
    ("months", "expected"),
    [(1, dt.date(2027, 1, 1)), (-1, dt.date(2026, 11, 1)), (-12, dt.date(2025, 12, 1))],
)
def test_shift_month_crosses_years(months, expected):
    assert shift_month(dt.date(2026, 12, 1), months) == expected


def test_month_weeks_are_whole_monday_to_sunday_weeks():
    weeks = month_weeks(dt.date(2026, 12, 1))
    assert weeks[0][0] == dt.date(2026, 11, 30)  # Monday before December 1 (a Tuesday)
    assert weeks[-1][-1] == dt.date(2027, 1, 3)
    assert all(len(week) == 7 and week[0].weekday() == 0 for week in weeks)


def test_parse_date():
    assert parse_date("2026-12-10") == dt.date(2026, 12, 10)
    assert parse_date("12/10/2026") is None
    assert parse_date(None) is None
