"""飞瓜 B 站版 — 游戏聚合数据源 (国内通用,CN only).

Strategy: navigate the SPA's gameDetail URL with the cached baseId; the page
auto-fires `/v1/Game/GetFlowTrend` and `/v1/Game/RelationTrend` XHRs; we
intercept the JSON responses and parse them.

Metrics emitted (store="feigua_bili", region="CN"):
  * bili_new_followers   — daily new followers (GetFlowTrend.IncFollowerNum)
  * bili_video_count     — daily video count (RelationTrend.VideoCount)
  * bili_video_plays     — daily video plays (RelationTrend.ViewCount)
  * bili_engagement      — daily engagement (RelationTrend.HudongLiang)
  * bili_blogger_count   — daily UP主 count (RelationTrend.BloggerCount, info)

baseId discovery: stored in product_cache.json under
    product[name]["bili"] = {"feigua_base_id": 103496}
If absent, the source skips with a warning. Discovery via a search API can be
added later.
"""
from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from scripts.common.browser import chromium_persistent_context

PROFILE = Path(".auth/profile_feigua_v2")


def _datecode_to_date(dc) -> date | None:
    """DateCode is int like 20260315 OR string like '03.15' (year missing)."""
    s = str(dc)
    try:
        if len(s) == 8 and s.isdigit():
            return datetime.strptime(s, "%Y%m%d").date()
    except ValueError:
        pass
    return None


def parse_flow_trend(payload: dict, start: date, end: date) -> list[dict]:
    """Parse GetFlowTrend response → bili_new_followers timeseries."""
    out: list[dict] = []
    for row in (payload or {}).get("Data") or []:
        d = _datecode_to_date(row.get("DateCode"))
        if not d or d < start or d > end:
            continue
        out.append({"date": d.isoformat(), "region": "CN",
                    "store": "feigua_bili", "metric": "bili_new_followers",
                    "value": row.get("IncFollowerNum")})
    return out


def parse_relation_trend(payload: dict, start: date, end: date) -> list[dict]:
    """Parse RelationTrend response → bili_video_count / plays / engagement."""
    out: list[dict] = []
    for row in (payload or {}).get("Data") or []:
        d = _datecode_to_date(row.get("DateCode"))
        if not d or d < start or d > end:
            continue
        for key, metric in (
            ("VideoCount",   "bili_video_count"),
            ("ViewCount",    "bili_video_plays"),
            ("HudongLiang",  "bili_engagement"),
            ("BloggerCount", "bili_blogger_count"),
        ):
            v = row.get(key)
            if v is None:
                continue
            out.append({"date": d.isoformat(), "region": "CN",
                        "store": "feigua_bili", "metric": metric,
                        "value": v})
    return out


def fetch_feigua_bili(base_id: int | str, start: date, end: date) -> dict:
    """Live fetch via persistent profile. Returns {timeseries, warnings}."""
    warnings: list[dict] = []

    if not base_id:
        return {"timeseries": [], "warnings": [
            {"source": "feigua_bili", "level": "warn",
             "message": "未提供 feigua_base_id,跳过(在 product_cache.json 的 bili 字段中设置)"}]}

    if not PROFILE.exists() or not any(PROFILE.iterdir()):
        return {"timeseries": [], "warnings": [
            {"source": "feigua_bili", "level": "error",
             "message": "feigua profile 不存在,请运行: python -m scripts.auth.login_feigua"}]}

    # Feigua's UI lets you pick fixed presets (7/30/90 days). Compute the
    # smallest preset that contains the requested range.
    span = (end - start).days + 1
    period = next(p for p in (7, 30, 90, 180, 365) if span <= p)
    if period > span:
        warnings.append({"source": "feigua_bili", "level": "info",
            "message": f"飞瓜固定窗口({period}天),实际请求{span}天 — 取较大窗口后过滤"})

    captured = {"flow": None, "relation": None}

    def on_resp(resp):
        u = resp.url
        if "/v1/Game/GetFlowTrend" in u and resp.ok:
            try: captured["flow"] = resp.json()
            except Exception: pass
        elif "/v1/Game/RelationTrend" in u and resp.ok:
            try: captured["relation"] = resp.json()
            except Exception: pass

    try:
        with chromium_persistent_context(PROFILE, headless=True, stealth=False,
                                         prefer_real_chrome=False) as (_, ctx, page):
            page.on("response", on_resp)
            url = (f"https://bz.feigua.cn/member/#/ContentV2/gameDetail"
                   f"?baseId={quote(str(base_id))}&period={period}")
            page.goto(url, timeout=45_000, wait_until="load")
            page.wait_for_timeout(8_000)
            if "act=reload" in page.url or page.url.rstrip("/") == "https://bz.feigua.cn":
                return {"timeseries": [], "warnings": [
                    {"source": "feigua_bili", "level": "error",
                     "message": "飞瓜 session 已被挤掉(账号在另一处登录?),"
                                "请运行: python -m scripts.auth.login_feigua"}]}
    except Exception as e:
        return {"timeseries": [], "warnings": [
            {"source": "feigua_bili", "level": "error",
             "message": f"飞瓜 fetch 失败: {e}"}]}

    timeseries: list[dict] = []
    if captured["flow"]:
        timeseries.extend(parse_flow_trend(captured["flow"], start, end))
    else:
        warnings.append({"source": "feigua_bili", "level": "warn",
            "message": "未捕获 GetFlowTrend 响应"})
    if captured["relation"]:
        timeseries.extend(parse_relation_trend(captured["relation"], start, end))
    else:
        warnings.append({"source": "feigua_bili", "level": "warn",
            "message": "未捕获 RelationTrend 响应"})
    return {"timeseries": timeseries, "warnings": warnings}
