"""SteamCharts CCU via chart-data.json.

Data granularity from SteamCharts varies:
  - Old / mature games: one entry per month (timestamp = 1st of month).
  - Newer games (within ~3 months of launch): one entry per HOUR.

We normalize both to monthly aggregates (avg + peak) so the spec contract
(`ccu_avg`, `ccu_peak`, monthly) holds regardless of upstream granularity.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timezone
import requests

UA = "Mozilla/5.0 (compatible; competitive-data-fetcher/1.0)"


def fetch_pc_ccu(steam_app_id: str, start: date, end: date) -> dict:
    url = f"https://steamcharts.com/app/{steam_app_id}/chart-data.json"
    warnings: list[dict] = []
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=30)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        return {"timeseries": [], "warnings": [
            {"source":"steamcharts","level":"error",
             "message":f"CCU fetch failed: {e}"}]}

    # Bucket all entries into months. For each month, compute avg + peak.
    by_month: dict[date, list[float]] = defaultdict(list)
    for item in data:
        if len(item) < 2:
            continue
        ms, val = item[0], item[1]
        d = datetime.fromtimestamp(ms/1000, tz=timezone.utc).date()
        month_key = d.replace(day=1)
        by_month[month_key].append(float(val))

    # Filter to months within [start..end] and emit avg + peak per month.
    ts: list[dict] = []
    s_month = start.replace(day=1)
    e_month = end.replace(day=1)
    for m, vals in sorted(by_month.items()):
        if m < s_month or m > e_month:
            continue
        if not vals:
            continue
        ts.append({"date": m.isoformat(), "region":"global",
                   "store":"steamcharts", "metric":"ccu_avg",
                   "value": sum(vals) / len(vals)})
        ts.append({"date": m.isoformat(), "region":"global",
                   "store":"steamcharts", "metric":"ccu_peak",
                   "value": max(vals)})
    warnings.append({"source":"steamcharts","level":"info",
        "message":"CCU 粒度为月,Steam 生态无公开日级历史"})
    return {"timeseries": ts, "warnings": warnings}
