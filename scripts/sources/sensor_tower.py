"""Sensor Tower API client and mobile-data orchestration."""
from __future__ import annotations

from datetime import date
from typing import Any, Optional

import requests

BASE = "https://api.sensortower.com/v1"

_CHART_MAP = {
    "topfree": "top_free_games",
    "topgrossing": "top_grossing_games",
}


class SensorTowerClient:
    def __init__(self, token: str, session: Optional[requests.Session] = None, timeout: int = 30):
        self.token = token
        self.timeout = timeout
        self.s = session or requests.Session()

    def _get(self, path: str, params: dict) -> Any:
        p = dict(params)
        p["auth_token"] = self.token
        r = self.s.get(f"{BASE}{path}", params=p, timeout=self.timeout)
        if r.status_code in (401, 403):
            raise PermissionError(f"Sensor Tower {path} returned {r.status_code}: {r.text[:200]}")
        r.raise_for_status()
        return r.json()

    def search(self, os: str, term: str, limit: int = 5) -> list[dict]:
        data = self._get(f"/{os}/search_entities",
                         {"term": term, "entity_type":"app", "limit": limit})
        return data.get("apps", [])[:limit]

    def sales(self, os: str, app_id: str, country: str,
              start: date, end: date) -> list[dict]:
        data = self._get(f"/{os}/sales_report_estimates",
                         {"app_ids": app_id, "countries": country,
                          "date_granularity":"daily",
                          "start_date": start.isoformat(),
                          "end_date": end.isoformat()})
        out: list[dict] = []
        store = "ios" if os == "ios" else "google_play"
        for row in data:
            d = row["date"][:10]
            rev = (row.get("iphone_revenue") or 0) + (row.get("ipad_revenue") or 0) \
                  if os == "ios" else (row.get("revenue") or 0)
            dl  = (row.get("iphone_downloads") or 0) + (row.get("ipad_downloads") or 0) \
                  if os == "ios" else (row.get("downloads") or 0)
            out.append({"date": d, "region": country, "store": store,
                        "metric": "revenue_usd", "value": rev})
            out.append({"date": d, "region": country, "store": store,
                        "metric": "downloads", "value": dl})
        return out

    def active_users(self, os: str, app_id: str, country: str,
                     start: date, end: date) -> list[dict]:
        data = self._get(f"/{os}/usage/active_users",
                         {"app_ids": app_id, "countries": country,
                          "time_period":"day",
                          "start_date": start.isoformat(),
                          "end_date": end.isoformat()})
        out: list[dict] = []
        store = "ios" if os == "ios" else "google_play"
        for row in data:
            d = row["date"][:10]
            out.append({"date": d, "region": country, "store": store,
                        "metric": "dau", "value": row.get("users")})
            out.append({"date": d, "region": country, "store": store,
                        "metric": "new_installs", "value": row.get("installs")})
        return out

    def rankings(self, os: str, app_id: str, country: str,
                 start: date, end: date) -> list[dict]:
        out: list[dict] = []
        store = "ios" if os == "ios" else "google_play"
        for chart_api, chart_name in _CHART_MAP.items():
            data = self._get(f"/{os}/category/category_history",
                             {"app_ids": app_id, "countries": country,
                              "category":"6014",
                              "chart_type": chart_api,
                              "start_date": start.isoformat(),
                              "end_date": end.isoformat()})
            for row in data:
                rank = row.get("rank")
                if rank is None:
                    continue
                out.append({"date": row["date"][:10], "region": country,
                            "store": store, "chart": chart_name, "rank": rank})
        return out


def fetch_mobile(token: str, product: dict, regions: list[str],
                 start: date, end: date) -> dict:
    """Top-level fetch for mobile. Returns {timeseries, rankings, warnings}."""
    from scripts.common.region_mapper import stores_for_region

    client = SensorTowerClient(token)
    mob = product.get("mobile") or {}
    ios_id = mob.get("ios_app_id")
    gp_id = mob.get("google_play_id")

    timeseries: list[dict] = []
    rankings: list[dict] = []
    warnings: list[dict] = []

    for region in regions:
        stores = stores_for_region(region)
        for store in stores:
            os = "ios" if store == "ios" else "android"
            app_id = ios_id if store == "ios" else gp_id
            if not app_id:
                warnings.append({"source":"sensor_tower","level":"warn",
                    "message":f"No {store} app id for {region}, skipped"})
                continue
            try:
                timeseries.extend(client.sales(os, app_id, region, start, end))
            except Exception as e:
                warnings.append({"source":"sensor_tower","level":"error",
                    "message":f"sales ({os}/{region}) failed: {e}"})
            try:
                timeseries.extend(client.active_users(os, app_id, region, start, end))
            except PermissionError:
                warnings.append({"source":"sensor_tower","level":"warn",
                    "message":"DAU/new_installs requires Usage Intelligence plan — skipped"})
            except Exception as e:
                warnings.append({"source":"sensor_tower","level":"error",
                    "message":f"active_users ({os}/{region}) failed: {e}"})
            try:
                rk = client.rankings(os, app_id, region, start, end)
                if not rk:
                    warnings.append({"source":"sensor_tower","level":"info",
                        "message":f"{app_id} 未进入 {region} {store} 游戏总榜,跳过排名"})
                rankings.extend(rk)
            except Exception as e:
                warnings.append({"source":"sensor_tower","level":"error",
                    "message":f"rankings ({os}/{region}) failed: {e}"})

    return {"timeseries": timeseries, "rankings": rankings, "warnings": warnings}
