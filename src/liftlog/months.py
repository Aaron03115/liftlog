"""Month arithmetic for the calendar. Weeks start on Monday."""

import calendar
import datetime as dt


def parse_month(value: str | None, today: dt.date) -> dt.date:
    """The first day of a 'YYYY-MM' month, or of today's month if the value is invalid."""
    try:
        first = dt.datetime.strptime(value or "", "%Y-%m").date()
    except ValueError:
        return today.replace(day=1)
    return first if 2000 <= first.year <= 2100 else today.replace(day=1)


def shift_month(first: dt.date, months: int) -> dt.date:
    """The first day of the month `months` before or after `first`'s month."""
    year, month0 = divmod(first.year * 12 + first.month - 1 + months, 12)
    return dt.date(year, month0 + 1, 1)


def month_weeks(first: dt.date) -> list[list[dt.date]]:
    """The calendar grid: whole Monday-to-Sunday weeks covering the month."""
    return calendar.Calendar(firstweekday=0).monthdatescalendar(first.year, first.month)


def parse_date(value: str | None) -> dt.date | None:
    """An ISO 'YYYY-MM-DD' date, or None if missing or invalid."""
    try:
        return dt.date.fromisoformat(value or "")
    except ValueError:
        return None
