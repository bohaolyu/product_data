"""Aggregate tidy timeseries records into by_month / by_week / overall summaries."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime


def _parse(d: str | date) -> date:
    if isinstance(d, date):
        return d
    return datetime.strptime(d, "%Y-%m-%d").date()


def _stats(values: list[float]) -> dict:
    if not values:
        return {"sum": 0, "avg": 0, "max": None, "min": None, "count": 0}
    s = sum(values)
    return {
        "sum": s,
        "avg": s / len(values),
        "max": max(values),
        "min": min(values),
        "count": len(values),
    }


def _iso_week_key(d: date) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def aggregate(records: list[dict]) -> dict:
    """Input: list of timeseries records. Output: {by_month, by_week, overall}."""
    if not records:
        return {"by_month": [], "by_week": [], "overall": []}

    by_month_groups: dict[tuple, list[float]] = defaultdict(list)
    by_week_groups: dict[tuple, list[float]] = defaultdict(list)
    overall_groups: dict[tuple, list[float]] = defaultdict(list)

    for r in records:
        v = r.get("value")
        if v is None:
            continue
        d = _parse(r["date"])
        key = (r["region"], r["store"], r["metric"])
        month_key = d.strftime("%Y-%m")
        week_key = _iso_week_key(d)
        by_month_groups[(month_key, *key)].append(v)
        by_week_groups[(week_key, *key)].append(v)
        overall_groups[key].append(v)

    by_month = [
        {"month": k[0], "region": k[1], "store": k[2], "metric": k[3], **_stats(vals)}
        for k, vals in sorted(by_month_groups.items())
    ]
    by_week = [
        {"week": k[0], "region": k[1], "store": k[2], "metric": k[3], **_stats(vals)}
        for k, vals in sorted(by_week_groups.items())
    ]
    overall = [
        {"region": k[0], "store": k[1], "metric": k[2], **_stats(vals)}
        for k, vals in sorted(overall_groups.items())
    ]
    return {"by_month": by_month, "by_week": by_week, "overall": overall}
