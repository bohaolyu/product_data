"""VGI scraper. Splits concerns into:

    parse_vgi_payload(...) — pure parser (tested)
    fetch_vgi(...)         — live Playwright fetch (integration-only)

`fetch_vgi` navigates to the VGI game page, intercepts the data XHR, and
feeds the JSON into `parse_vgi_payload`. If XHR interception fails, falls back
to DOM text extraction (not implemented in MVP — instead emit warning).
"""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from scripts.common.browser import chromium_context, require_state

AUTH_PATH = Path(".auth/vgi.json")
BASE_URL = "https://app.sensortower.com/vgi"


def _in_range(d_str: str, start: date, end: date) -> bool:
    from datetime import datetime
    try:
        d = datetime.strptime(d_str[:10], "%Y-%m-%d").date()
    except ValueError:
        return False
    return start <= d <= end


def parse_vgi_payload(payload: Any, start: date, end: date) -> dict:
    """Turn a VGI game API payload into timeseries + rankings records.

    Defensive: VGI occasionally returns a list (top-level array) or a dict
    wrapping the game data under a top-level key (seen: `{"games": [...]}`
    and `{"countries": [...], "regions": [...]}` which carries no daily
    sales). Both are treated as 'no usable data' rather than crashing.
    """
    timeseries: list[dict] = []
    rankings: list[dict] = []
    if not isinstance(payload, dict):
        return {"timeseries": timeseries, "rankings": rankings}
    sales = payload.get("sales") or {}
    for row in sales.get("daily") or []:
        d = row.get("date","")[:10]
        if not _in_range(d, start, end):
            continue
        if "units_sold" in row:
            timeseries.append({"date": d, "region":"global", "store":"vgi",
                "metric":"units_sold", "value": row["units_sold"]})
        if "revenue_usd" in row:
            timeseries.append({"date": d, "region":"global", "store":"vgi",
                "metric":"revenue_usd", "value": row["revenue_usd"]})

    wl = payload.get("wishlist") or {}
    for row in wl.get("history") or []:
        d = row.get("date","")[:10]
        if not _in_range(d, start, end):
            continue
        if "count" in row:
            timeseries.append({"date": d, "region":"global", "store":"vgi",
                "metric":"wishlists_estimated", "value": row["count"]})
        if "rank" in row:
            rankings.append({"date": d, "region":"global", "store":"vgi",
                "chart":"vgi_wishlist_rank", "rank": row["rank"]})

    if not wl.get("history") and wl.get("rank_current") is not None:
        rankings.append({"date": date.today().isoformat(), "region":"global",
            "store":"vgi", "chart":"vgi_wishlist_rank",
            "rank": wl["rank_current"]})
    return {"timeseries": timeseries, "rankings": rankings}


def fetch_vgi(steam_app_id: str, product_name: str,
              start: date, end: date) -> dict:
    """Live fetch. Returns {timeseries, rankings, warnings}."""
    warnings: list[dict] = []
    try:
        require_state(AUTH_PATH, "VGI", "login_vgi.py")
    except FileNotFoundError as e:
        return {"timeseries":[], "rankings":[],
                "warnings":[{"source":"vgi","level":"error","message":str(e)}]}

    captured: dict[str, Any] = {}

    def _on_response(resp):
        url = resp.url
        if "/vgi/api/" in url and "game" in url and resp.ok:
            try:
                captured["payload"] = resp.json()
            except Exception:
                pass

    final_url = ""
    try:
        with chromium_context(storage_state=AUTH_PATH, headless=True) as (_, _, page):
            page.on("response", _on_response)
            slug = product_name.lower().replace(" ", "-")
            page.goto(f"{BASE_URL}/game/{slug}", wait_until="networkidle",
                      timeout=60_000)
            final_url = page.url
            url_lower = final_url.lower()
            if "/login" in url_lower or "sign_in" in url_lower or "sign-in" in url_lower:
                raise RuntimeError("VGI login state expired")
    except RuntimeError as e:
        return {"timeseries":[], "rankings":[],
                "warnings":[{"source":"vgi","level":"error",
                    "message":f"{e}. Run: python -m scripts.auth.login_vgi"}]}
    except Exception as e:
        return {"timeseries":[], "rankings":[],
                "warnings":[{"source":"vgi","level":"error",
                    "message":f"VGI fetch failed: {e}"}]}

    payload = captured.get("payload")
    if not payload:
        return {"timeseries":[], "rankings":[],
                "warnings":[{"source":"vgi","level":"warn",
                    "message":(f"VGI 未捕获数据 XHR (slug={slug!r}, "
                               f"final_url={final_url}). 产品可能未在 VGI 收录,"
                               f"或 SPA 路由/slug 与产品名不一致。建议在 product_cache.json "
                               f"的 pc 字段加 vgi_slug 或 vgi_game_id 自定义。")}]}

    parsed = parse_vgi_payload(payload, start, end)
    if not parsed["timeseries"] and not parsed["rankings"]:
        warnings.append({"source":"vgi","level":"info",
            "message":(f"VGI 接收到 XHR 但 [{start}..{end}] 区间内无数据 "
                       f"(payload keys: {list(payload.keys())})")})
    return {**parsed, "warnings": warnings}
