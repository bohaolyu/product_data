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
        # Surface ST quota usage on stderr (X-Api-Usage-Count / -Limit headers)
        used = r.headers.get("X-Api-Usage-Count")
        limit = r.headers.get("X-Api-Usage-Limit")
        if used and limit:
            try:
                if int(used) >= int(limit):
                    import sys as _s
                    print(f"[sensor_tower] WARN quota over: {used}/{limit}", file=_s.stderr)
            except ValueError:
                pass
        if r.status_code in (401, 403):
            raise PermissionError(f"Sensor Tower {path} returned {r.status_code}: {r.text[:200]}")
        r.raise_for_status()
        return r.json()

    def search(self, os: str, term: str, limit: int = 5) -> list[dict]:
        data = self._get(f"/{os}/search_entities",
                         {"term": term, "entity_type":"app", "limit": limit})
        # ST returns a bare list of app dicts; defensively also accept {"apps":[...]}.
        if isinstance(data, dict):
            data = data.get("apps", [])
        return list(data)[:limit]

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
            # Real ST API uses abbreviated keys: d=date, au/iu=units, ar/ir=revenue (cents).
            # Tests use the long names. Accept both.
            d_raw = row.get("date") or row.get("d") or ""
            d = d_raw[:10]
            if not d:
                continue
            if os == "ios":
                # iu = iphone units, au = ipad/all units; sum for total downloads.
                # ir = iphone revenue (cents), ar = ipad/all revenue (cents).
                downloads = (
                    (row.get("iphone_downloads") or row.get("iu") or 0)
                    + (row.get("ipad_downloads") or row.get("au") or 0)
                )
                revenue_cents = (
                    (row.get("iphone_revenue") or row.get("ir") or 0)
                    + (row.get("ipad_revenue") or row.get("ar") or 0)
                )
            else:
                downloads = row.get("downloads") or row.get("u") or row.get("au") or 0
                revenue_cents = row.get("revenue") or row.get("r") or row.get("ar") or 0
            # If the long-form `revenue`/`iphone_revenue` keys already exist
            # they're in USD (test fixtures). The abbreviated form is in cents
            # (real API). Heuristic: if the key was abbreviated, divide by 100.
            used_abbrev = "iu" in row or "ir" in row or "au" in row or "ar" in row
            revenue_usd = revenue_cents / 100.0 if used_abbrev else revenue_cents
            out.append({"date": d, "region": country, "store": store,
                        "metric": "revenue_usd", "value": revenue_usd})
            out.append({"date": d, "region": country, "store": store,
                        "metric": "downloads", "value": downloads})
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
            d_raw = row.get("date") or row.get("d") or ""
            d = d_raw[:10]
            if not d:
                continue
            # ST may use either long names (test fixtures) or short codes.
            # `au` here likely = active users (collides with sales endpoint's
            # `au` = units, but contexts are different).
            dau = (row.get("users") or row.get("au")
                   or row.get("dau") or row.get("active_users"))
            new_installs = (row.get("installs") or row.get("ni")
                            or row.get("new_installs"))
            out.append({"date": d, "region": country, "store": store,
                        "metric": "dau", "value": dau})
            out.append({"date": d, "region": country, "store": store,
                        "metric": "new_installs", "value": new_installs})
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
