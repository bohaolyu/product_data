"""Sensor Tower web XHR fallback — bypasses public API quota.

Strategy: navigate the ST SPA to its built-in `/app-analysis/active-users`
page with all parameters encoded in the URL query string. The SPA will then
make the `/api/apps/timeseries/apps` POST itself (with proper CSRF + cookies),
and we just intercept the JSON response.

Returns the same tidy timeseries records as `sensor_tower.fetch_mobile`,
so the orchestrator can use it as a fallback when the public API is
quota-exhausted.

Notes:
  * One navigation per (region, store) combination because the SPA aggregates
    all `country=` params into a single timeseries.
  * `units` field maps to `downloads`, `revenue` (in cents) → `revenue_usd`,
    `dau` → `dau`. New installs are not in this endpoint.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from scripts.common.browser import chromium_persistent_context

PROFILE = Path(".auth/profile_st_web")
BASE = "https://app.sensortower.com"


def _devices_for_store(store: str) -> list[str]:
    if store == "ios":
        return ["iphone", "ipad"]
    return ["android"]


def _build_spa_url(*, unified_id: str, ios_app_id, gp_app_id,
                   region: str, devices: list[str],
                   start: date, end: date) -> str:
    """Build the SPA active-users URL with all params the SPA expects.
    The SPA reads these and triggers /api/apps/timeseries/apps with them.
    """
    params = [
        ("os", "unified"),
        ("duration", "P30D"),
        ("granularity", "auto"),
        ("start_date", start.isoformat()),
        ("end_date", end.isoformat()),
        ("country", region),
        ("category", "6014"),  # Games on iOS
        ("breakdown_attribute", "unifiedAppId"),
        ("metricType", "absolute"),
        ("time_period", "day"),
        ("retention_period", "day"),
        ("measure", "revenue"),
        ("rolling_days", "0"),
        ("selected_tab", "0"),
        ("active_user_measure", "DAU"),
        ("chart_plotting_type", "line"),
        ("uai", unified_id),
    ]
    for d in devices:
        params.append(("device", d))
    if ios_app_id:
        params.append(("sia", str(ios_app_id)))
    if gp_app_id:
        params.append(("saa", str(gp_app_id)))
    return f"{BASE}/app-analysis/active-users?" + urlencode(params)


def fetch_mobile_via_web(product: dict, regions: list[str],
                         start: date, end: date) -> dict:
    """Drop-in fallback for `sensor_tower.fetch_mobile`."""
    from scripts.common.region_mapper import stores_for_region

    if not PROFILE.exists() or not any(PROFILE.iterdir()):
        return {"timeseries": [], "rankings": [], "warnings": [
            {"source": "sensor_tower_web", "level": "error",
             "message": "ST web profile missing. Run: python -m scripts.auth.login_st_web"}]}

    mob = product.get("mobile") or {}
    ios_id = mob.get("ios_app_id")
    gp_id = mob.get("google_play_id")
    unified_id = mob.get("unified_app_id")  # if present in cache

    if not ios_id and not gp_id:
        return {"timeseries": [], "rankings": [], "warnings": [
            {"source": "sensor_tower_web", "level": "error",
             "message": "no ios/google_play app id available"}]}

    timeseries: list[dict] = []
    warnings: list[dict] = []

    try:
        with chromium_persistent_context(PROFILE, headless=True) as (_, ctx, page):
            # If unified_id not cached, discover it via /api/ios/apps/<app_id>
            # which returns {"unified_app_id": "..."} in the JSON body.
            if not unified_id:
                bootstrap_id = ios_id or gp_id
                api_path = ("/api/ios/apps/" if str(bootstrap_id).isdigit()
                            else "/api/android/apps/")
                discovered: dict = {}

                def _on_resp(resp):
                    if api_path in resp.url and resp.ok:
                        try:
                            j = resp.json()
                            if isinstance(j, dict):
                                uid = (j.get("unified_app_id") or
                                       j.get("unified_id") or
                                       (j.get("unified_app") or {}).get("id"))
                                if uid:
                                    discovered["uid"] = uid
                        except Exception:
                            pass

                page.on("response", _on_resp)
                # The /ios/US/x/app/x/<id>/overview path triggers a server-side
                # 301 → /overview/<unified_id>/<app_id>, so the final page.url
                # carries the id even in headless without SPA execution.
                slug_path = ("ios" if str(bootstrap_id).isdigit()
                             else "android")
                page.goto(
                    f"{BASE}/{slug_path}/US/x/app/x/{bootstrap_id}/overview",
                    timeout=45_000, wait_until="load")
                page.wait_for_timeout(5_000)
                page.remove_listener("response", _on_resp)

                if "/sign_in" in page.url:
                    return {"timeseries": [], "rankings": [], "warnings": [
                        {"source": "sensor_tower_web", "level": "error",
                         "message": "ST web login expired. Run: python -m scripts.auth.login_st_web"}]}

                # Try URL extraction first (works when SPA route updated)
                import re
                m = re.search(r"/overview/([0-9a-f]{24})/", page.url)
                if m:
                    unified_id = m.group(1)
                elif discovered.get("uid"):
                    unified_id = discovered["uid"]
                else:
                    return {"timeseries": [], "rankings": [], "warnings": [
                        {"source": "sensor_tower_web", "level": "error",
                         "message": f"could not extract unified_id (page URL: {page.url})"}]}
                warnings.append({"source": "sensor_tower_web", "level": "info",
                    "message": f"discovered unified_app_id={unified_id}"})

            # Attach the listener ONCE before the loop to avoid frame-detach
            # flakiness caused by rapid page.on/remove_listener cycles during
            # page.goto. Use a mutable holder the callback writes into.
            latest: dict[str, Any] = {"payload": None}

            def on_resp(resp):
                if "/api/apps/timeseries/apps" in resp.url and resp.ok:
                    try:
                        latest["payload"] = resp.json()
                    except Exception:
                        pass
            page.on("response", on_resp)

            for region in regions:
                for store in stores_for_region(region):
                    app_id = ios_id if store == "ios" else gp_id
                    if not app_id:
                        warnings.append({"source":"sensor_tower_web","level":"warn",
                            "message":f"no {store} app id for {region}, skipped"})
                        continue
                    latest["payload"] = None  # reset for this iteration
                    try:
                        url = _build_spa_url(
                            unified_id=unified_id,
                            ios_app_id=ios_id if store == "ios" else None,
                            gp_app_id=gp_id if store == "google_play" else None,
                            region=region,
                            devices=_devices_for_store(store),
                            start=start, end=end)
                        # Use "load" + retry-on-abort: some SPA navigations
                        # abort themselves mid-flight when a prior timeseries
                        # XHR is still pending.
                        for attempt in range(2):
                            try:
                                page.goto(url, timeout=45_000, wait_until="load")
                                break
                            except Exception as e:
                                if "ERR_ABORTED" in str(e) and attempt == 0:
                                    page.wait_for_timeout(2_000)
                                    continue
                                raise
                        page.wait_for_timeout(8_000)
                    except Exception as e:
                        warnings.append({"source":"sensor_tower_web","level":"error",
                            "message":f"navigation failed ({store}/{region}): {e}"})
                        continue

                    if not latest["payload"]:
                        warnings.append({"source":"sensor_tower_web","level":"error",
                            "message":f"no timeseries response for {store}/{region}"})
                        continue
                    timeseries.extend(_parse_response(latest["payload"],
                        target_app_id=str(app_id), region=region, store=store))
    except Exception as e:
        return {"timeseries": [], "rankings": [], "warnings": [
            {"source": "sensor_tower_web", "level": "error",
             "message": f"unexpected error: {e}"}]}

    return {"timeseries": timeseries, "rankings": [], "warnings": warnings}


def _parse_response(payload: dict, *, target_app_id: str,
                    region: str, store: str) -> list[dict]:
    """Emit tidy records. Prefer the app whose id matches `target_app_id`;
    if not present (common for region-specific variants in CN / JP stores),
    fall back to the app with the most timeseries data.
    revenue is in cents → /100 for USD.
    """
    apps = payload.get("apps") or []
    if not apps:
        return []

    match = next((a for a in apps if str(a.get("app_id")) == target_app_id), None)
    if match is None:
        # Pick the app with the most timeseries rows — likely the primary one.
        match = max(apps, key=lambda a: len(a.get("timeseries") or []))

    out: list[dict] = []
    for row in match.get("timeseries") or []:
        d = (row.get("date") or "")[:10]
        if not d:
            continue
        if "units" in row:
            out.append({"date": d, "region": region, "store": store,
                        "metric": "downloads", "value": row["units"]})
        if "revenue" in row:
            out.append({"date": d, "region": region, "store": store,
                        "metric": "revenue_usd",
                        "value": (row["revenue"] or 0) / 100.0})
        if "dau" in row:
            out.append({"date": d, "region": region, "store": store,
                        "metric": "dau", "value": row["dau"]})
    return out
