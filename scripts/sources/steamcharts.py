"""SteamCharts monthly CCU (avg) via chart-data.json."""
from __future__ import annotations

from datetime import date, datetime, timezone
import requests

UA = "Mozilla/5.0 (compatible; 竞品取数/1.0)"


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

    ts: list[dict] = []
    for item in data:
        if len(item) < 2:
            continue
        ms, avg = item[0], item[1]
        d = datetime.fromtimestamp(ms/1000, tz=timezone.utc).date().replace(day=1)
        if d < start.replace(day=1) or d > end.replace(day=1):
            continue
        ts.append({"date": d.isoformat(), "region":"global",
                   "store":"steamcharts", "metric":"ccu_avg",
                   "value": float(avg)})
    warnings.append({"source":"steamcharts","level":"info",
        "message":"CCU 粒度为月,Steam 生态无公开日级历史"})
    return {"timeseries": ts, "warnings": warnings}
