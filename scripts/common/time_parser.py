"""Parse natural-language date expressions into (start_date, end_date)."""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Tuple

import dateparser


def _today() -> date:
    return date.today()


_QUARTER_RE = re.compile(r"^(\d{4})Q([1-4])$", re.IGNORECASE)
_LAST_N_MONTHS_RE = re.compile(r"^(?:过去|最近)(\d+)个月$")
_LAST_N_DAYS_RE = re.compile(r"^(?:过去|最近)(\d+)天$")


def _quarter_bounds(year: int, q: int) -> tuple[date, date]:
    start_month = (q - 1) * 3 + 1
    start = date(year, start_month, 1)
    if q == 4:
        end = date(year, 12, 31)
    else:
        end_month = start_month + 3
        end = date(year, end_month, 1) - timedelta(days=1)
    return start, end


def parse_date_range(start_expr: str, end_expr: str | None = None) -> Tuple[date, date]:
    """Accept one or two strings. Single-arg form handles quarter / 'past N months/days'."""
    if end_expr is None:
        expr = start_expr.strip()
        m = _QUARTER_RE.match(expr)
        if m:
            return _quarter_bounds(int(m.group(1)), int(m.group(2)))
        m = _LAST_N_MONTHS_RE.match(expr)
        if m:
            today = _today()
            n = int(m.group(1))
            year = today.year
            month = today.month - n
            day = today.day
            while month <= 0:
                month += 12
                year -= 1
            try:
                start = date(year, month, day)
            except ValueError:
                start = date(year, month, 28)
            return start, today
        m = _LAST_N_DAYS_RE.match(expr)
        if m:
            today = _today()
            return today - timedelta(days=int(m.group(1))), today
        raise ValueError(f"Cannot parse single-expr date range: {expr!r}")

    start = dateparser.parse(start_expr, settings={"RETURN_AS_TIMEZONE_AWARE": False})
    end = dateparser.parse(end_expr, settings={"RETURN_AS_TIMEZONE_AWARE": False})
    if not start or not end:
        raise ValueError(f"Cannot parse date range: {start_expr!r} ~ {end_expr!r}")
    s, e = start.date(), end.date()
    if e < s:
        raise ValueError("end before start")
    return s, e
