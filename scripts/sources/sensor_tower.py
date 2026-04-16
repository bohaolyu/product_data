"""Sensor Tower API client and mobile-data orchestration.

Quota-conscious design:
  * Response cache (`STResponseCache`) memoises GETs by (endpoint, params)
    with date-aware TTL — repeated runs for the same window cost zero credits.
  * Capability flags (`STCapabilities`) remember 403s (e.g. active_users on
    accounts without Usage Intelligence) so we never hit those endpoints again.
  * `fetch_mobile` batches comma-joined `countries` so a 5-region query is
    1 sales call instead of 5.
  * `rankings` is opt-in — typical games aren't on a top-chart, so the call is
    wasted. CLI exposes `--with-rankings`.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Optional, Sequence

import requests

from scripts.common.st_cache import (
    STCapabilities, STResponseCache,
    DEFAULT_CACHE_DIR, DEFAULT_CAPS_PATH,
)

BASE = "https://api.sensortower.com/v1"

# `/v1/{os}/ranking` uses DIFFERENT chart_type names per platform. `category`
# is also different: iOS uses App Store numeric category id, Android uses a
# named string. See https://app.sensortower.com/api/docs/ (endpoints evolve).
_CHART_MAP_IOS = {
    "topfreeapplications":     "top_free_games",
    "topgrossingapplications": "top_grossing_games",
}
_CHART_MAP_ANDROID = {
    "topselling_free":  "top_free_games",
    "topgrossing":      "top_grossing_games",
}
_CATEGORY_IOS = "6014"       # App Store 游戏大类
_CATEGORY_ANDROID = "game"   # Google Play 游戏大类

_CAP_ACTIVE_USERS_IOS = "ios.active_users"
_CAP_ACTIVE_USERS_ANDROID = "android.active_users"

# Sentinel so callers can pass `cache=None` to explicitly disable the
# default disk cache (the bare default constructs one against `output/`).
_DEFAULT = object()


def _join_countries(countries: str | Sequence[str]) -> str:
    if isinstance(countries, str):
        return countries
    return ",".join(countries)


class SensorTowerClient:
    def __init__(self, token: str, session: Optional[requests.Session] = None,
                 timeout: int = 30,
                 cache: Optional[STResponseCache] = None,
                 capabilities: Optional[STCapabilities] = None):
        self.token = token
        self.timeout = timeout
        self.s = session or requests.Session()
        # Default: NO cache and NO capabilities persistence (safe for tests
        # / library-level usage). `fetch_mobile` opts both in.
        self.cache = cache
        self.caps = capabilities

    def _get(self, path: str, params: dict, *, use_cache: bool = True) -> Any:
        if use_cache and self.cache is not None:
            hit = self.cache.get(path, params)
            if hit is not None:
                return hit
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
        data = r.json()
        if use_cache and self.cache is not None:
            self.cache.put(path, params, data)
        return data

    def search(self, os: str, term: str, limit: int = 5) -> list[dict]:
        # Search responses change as ST indexes new apps; cache only briefly
        # (handled by date-aware TTL → no date params → 6h).
        data = self._get(f"/{os}/search_entities",
                         {"term": term, "entity_type": "app", "limit": limit})
        if isinstance(data, dict):
            data = data.get("apps", [])
        return list(data)[:limit]

    def sales(self, os: str, app_id: str,
              countries: str | Sequence[str],
              start: date, end: date) -> list[dict]:
        """Fetch sales (downloads + revenue). `countries` may be one country
        code or a sequence (joined with commas in one ST call)."""
        countries_param = _join_countries(countries)
        data = self._get(f"/{os}/sales_report_estimates",
                         {"app_ids": app_id, "countries": countries_param,
                          "date_granularity": "daily",
                          "start_date": start.isoformat(),
                          "end_date": end.isoformat()})
        out: list[dict] = []
        store = "ios" if os == "ios" else "google_play"
        for row in data:
            d_raw = row.get("date") or row.get("d") or ""
            d = d_raw[:10]
            if not d:
                continue
            # Per-row country: real API uses `cc`, fixtures may use `country`.
            row_cc = row.get("cc") or row.get("country") or countries_param
            if os == "ios":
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
            used_abbrev = "iu" in row or "ir" in row or "au" in row or "ar" in row
            revenue_usd = revenue_cents / 100.0 if used_abbrev else revenue_cents
            out.append({"date": d, "region": row_cc, "store": store,
                        "metric": "revenue_usd", "value": revenue_usd})
            out.append({"date": d, "region": row_cc, "store": store,
                        "metric": "downloads", "value": downloads})
        return out

    def active_users(self, os: str, app_id: str,
                     countries: str | Sequence[str],
                     start: date, end: date) -> list[dict]:
        """DAU + new installs. Raises PermissionError if disabled by
        capabilities flag (set after a previous 403)."""
        cap_key = _CAP_ACTIVE_USERS_IOS if os == "ios" else _CAP_ACTIVE_USERS_ANDROID
        if self.caps is not None and self.caps.disabled(cap_key):
            raise PermissionError(
                f"active_users disabled (cached from prior 403). "
                f"Delete {DEFAULT_CAPS_PATH} to retry.")
        countries_param = _join_countries(countries)
        try:
            data = self._get(f"/{os}/usage/active_users",
                             {"app_ids": app_id, "countries": countries_param,
                              "time_period": "day",
                              "start_date": start.isoformat(),
                              "end_date": end.isoformat()})
        except PermissionError as e:
            if self.caps is not None:
                self.caps.mark_disabled(cap_key, reason=str(e))
            raise
        out: list[dict] = []
        store = "ios" if os == "ios" else "google_play"
        for row in data:
            d_raw = row.get("date") or row.get("d") or ""
            d = d_raw[:10]
            if not d:
                continue
            row_cc = row.get("cc") or row.get("country") or countries_param
            dau = (row.get("users") or row.get("au")
                   or row.get("dau") or row.get("active_users"))
            new_installs = (row.get("installs") or row.get("ni")
                            or row.get("new_installs"))
            out.append({"date": d, "region": row_cc, "store": store,
                        "metric": "dau", "value": dau})
            out.append({"date": d, "region": row_cc, "store": store,
                        "metric": "new_installs", "value": new_installs})
        return out

    def rankings(self, os: str, app_id: str, country: str,
                 start: date, end: date) -> list[dict]:
        """Per-country, per-day top-chart rankings for a game.

        Calls `/v1/{os}/ranking` once per (chart_type × date). That endpoint
        returns `{ranking: [app_id, ...]}` — the target's position in the
        list is its rank (1-indexed). Caller decides whether to invoke
        (opt-in at the orchestrator level).
        """
        out: list[dict] = []
        store = "ios" if os == "ios" else "google_play"
        chart_map = _CHART_MAP_IOS if os == "ios" else _CHART_MAP_ANDROID
        category = _CATEGORY_IOS if os == "ios" else _CATEGORY_ANDROID
        # app_ids in the ranking list come back as integers for iOS, bundle
        # strings for Android. Try both shapes.
        try:
            target_int = int(app_id)
        except (TypeError, ValueError):
            target_int = None
        target_str = str(app_id)

        days = (end - start).days + 1
        for chart_api, chart_name in chart_map.items():
            for i in range(days):
                d = start + timedelta(days=i)
                try:
                    data = self._get(f"/{os}/ranking",
                                     {"chart_type": chart_api,
                                      "country": country,
                                      "category": category,
                                      "date": d.isoformat()})
                except Exception:
                    # Day-level failures (rare 400/500) shouldn't abort the
                    # loop; caller logs the aggregate below.
                    continue
                ranking_list = data.get("ranking") or []
                idx = -1
                if target_int is not None and target_int in ranking_list:
                    idx = ranking_list.index(target_int)
                elif target_str in ranking_list:
                    idx = ranking_list.index(target_str)
                if idx < 0:
                    continue
                out.append({"date": d.isoformat(), "region": country,
                            "store": store, "chart": chart_name,
                            "rank": idx + 1})
        return out


def _regions_for_store(store: str, regions: list[str]) -> list[str]:
    """iOS works in every region; Google Play is unavailable in CN."""
    if store == "ios":
        return list(regions)
    return [r for r in regions if r.upper() != "CN"]


def fetch_mobile(token: str, product: dict, regions: list[str],
                 start: date, end: date,
                 *,
                 with_rankings: bool = False,
                 cache=_DEFAULT,
                 capabilities=_DEFAULT) -> dict:
    """Top-level fetch for mobile. Returns {timeseries, rankings, warnings}.

    Defaults wire response cache + capabilities to disk (`output/.st_*`).
    Pass `cache=None, capabilities=None` to explicitly disable (env
    `ST_NO_CACHE=1` also disables cache).

    `with_rankings=False` (default) skips both top-chart calls per region/store
    — typical games aren't ranked, and rankings are 2 API credits each.
    """
    # Wire defaults *here*, not in the client, so `SensorTowerClient(TOKEN)`
    # in tests / direct callers stays cache-free.
    if cache is _DEFAULT:
        cache = STResponseCache(DEFAULT_CACHE_DIR)
    if capabilities is _DEFAULT:
        capabilities = STCapabilities(DEFAULT_CAPS_PATH)
    client = SensorTowerClient(token, cache=cache, capabilities=capabilities)

    mob = product.get("mobile") or {}
    app_ids = {"ios": mob.get("ios_app_id"),
               "android": mob.get("google_play_id")}

    timeseries: list[dict] = []
    rankings: list[dict] = []
    warnings: list[dict] = []

    # Batched-by-os: one sales + one active_users call per OS, covering ALL
    # applicable regions in a single ST request.
    for store, os_name in (("ios", "ios"), ("google_play", "android")):
        app_id = app_ids[os_name]
        os_regions = _regions_for_store(store, regions)
        if not app_id:
            if os_regions:
                warnings.append({"source": "sensor_tower", "level": "warn",
                    "message": f"No {store} app id; skipped {os_regions}"})
            continue
        if not os_regions:
            continue
        try:
            timeseries.extend(client.sales(os_name, app_id, os_regions, start, end))
        except Exception as e:
            warnings.append({"source": "sensor_tower", "level": "error",
                "message": f"sales ({os_name}/{','.join(os_regions)}) failed: {e}"})
        try:
            timeseries.extend(client.active_users(os_name, app_id, os_regions, start, end))
        except PermissionError as e:
            warnings.append({"source": "sensor_tower", "level": "warn",
                "message": f"DAU/new_installs unavailable ({os_name}): {e}"})
        except Exception as e:
            warnings.append({"source": "sensor_tower", "level": "error",
                "message": f"active_users ({os_name}) failed: {e}"})

    if with_rankings:
        # Rankings is per-country — ST `category_history` doesn't accept comma
        # countries (single rank per country). Loop here.
        for region in regions:
            for store, os_name in (("ios", "ios"), ("google_play", "android")):
                if store == "google_play" and region.upper() == "CN":
                    continue
                app_id = app_ids[os_name]
                if not app_id:
                    continue
                try:
                    rk = client.rankings(os_name, app_id, region, start, end)
                    if not rk:
                        warnings.append({"source": "sensor_tower", "level": "info",
                            "message": f"{app_id} 未进入 {region} {store} 游戏总榜"})
                    rankings.extend(rk)
                except Exception as e:
                    warnings.append({"source": "sensor_tower", "level": "error",
                        "message": f"rankings ({os_name}/{region}) failed: {e}"})
    else:
        warnings.append({"source": "sensor_tower", "level": "info",
            "message": "rankings 默认跳过(需 --with-rankings 启用,每区/商店省 2 次 API)"})

    return {"timeseries": timeseries, "rankings": rankings, "warnings": warnings}
