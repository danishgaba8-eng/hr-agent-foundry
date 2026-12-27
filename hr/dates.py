"""Working-day and notice calculations, done in code (never by the model)."""
from __future__ import annotations

from datetime import date, timedelta


def parse(d) -> date:
    return d if isinstance(d, date) else date.fromisoformat(str(d)[:10])


def add_working_days(start: date, days: int) -> date:
    """End date of a leave of `days` working days (Mon-Fri) starting on `start`."""
    n, cur = 0, start
    while True:
        if cur.weekday() < 5:
            n += 1
            if n == days:
                return cur
        cur += timedelta(days=1)


def overlaps(a_start: date, a_end: date, b_start: date, b_end: date) -> bool:
    return not (a_end < b_start or a_start > b_end)


def months_between(earlier: date, later: date) -> int:
    m = (later.year - earlier.year) * 12 + later.month - earlier.month
    return m - (1 if later.day < earlier.day else 0)
