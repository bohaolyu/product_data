"""SteamCharts CCU via chart-data.json.

Emits one row per date: `ccu_peak` — the maximum CCU observed on that date.

Upstream granularity varies per game:
  - New/recent releases: one raw sample per HOUR → 24 samples per date,
    we take the max.
  - Mature games: one raw sample per month on the 1st at 00:00 UTC → we
    emit a single daily row at `YYYY-MM-01` with that value.

Consumers see a uniform "daily" schema; older games just happen to have
monthly-spaced rows. `ccu_avg` is intentionally NOT emitted — peak is the
canonical "how big was this game on date X" metric.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timezone

import requests

UA = "Mozilla/5.0 (compatible; competitive-data-fetcher/1.0)"


def parse_chart_data(raw: list, start: date, end: date) -> list[dict]:
    """Turn a SteamCharts chart-data.json payload into daily `ccu_peak` rows."""
    if not isinstance(raw, list):
        return []

    by_date: dict[date, list[float]] = defaultdict(list)
    for item in raw:
        if not isinstance(item, (list, tuple)) or len(item) < 2:
            continue
        ms, val = item[0], item[1]
        try:
            d = datetime.fromtimestamp(ms / 1000, tz=timezone.utc).date()
        except (TypeError, ValueError, OSError):
            continue
        try:
            num = float(val)
        except (TypeError, ValueError):
            continue
        by_date[d].append(num)

    out: list[dict] = []
    for d in sorted(by_date):
        if d < start or d > end:
            continue
        out.append({"date": d.isoformat(), "region": "global",
                    "store": "steamcharts", "metric": "ccu_peak",
                    "value": max(by_date[d])})
    return out


def fetch_pc_ccu(steam_app_id: str, start: date, end: date) -> dict:
    url = f"https://steamcharts.com/app/{steam_app_id}/chart-data.json"
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=30)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        return {"timeseries": [], "warnings": [
            {"source": "steamcharts", "level": "error",
             "message": f"CCU fetch failed: {e}"}]}

    timeseries = parse_chart_data(data, start, end)
    warnings: list[dict] = []
    if not timeseries:
        warnings.append({"source": "steamcharts", "level": "info",
            "message": "CCU 窗口内无数据"})
    else:
        # If rows are all on month-start, the underlying data is monthly —
        # surface that so consumers don't mistake it for truly daily coverage.
        month_start_rows = sum(1 for r in timeseries
                               if r["date"].endswith("-01"))
        total_rows = len(timeseries)
        if month_start_rows == total_rows:
            warnings.append({"source": "steamcharts", "level": "info",
                "message": f"CCU 按日输出({total_rows} 行) — 上游仅月度采样,"
                           f"每月 1 行(落在当月 1 日)"})
        elif month_start_rows > 0:
            warnings.append({"source": "steamcharts", "level": "info",
                "message": f"CCU 按日输出({total_rows} 行) — 近期小时采样转日峰值;"
                           f"老数据仅月度,{month_start_rows} 行落在当月 1 日"})
        else:
            warnings.append({"source": "steamcharts", "level": "info",
                "message": f"CCU 按日输出({total_rows} 行,上游小时采样转日峰值)"})
    return {"timeseries": timeseries, "warnings": warnings}
