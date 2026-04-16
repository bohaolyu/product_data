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
If absent, the source attempts auto-discovery by opening Feigua's SPA, typing
the product name into its search input, and parsing the resulting game-list
XHR / DOM for a baseId whose title matches the keyword best. The caller may
read `discovered_base_id` from the result dict to persist it in the cache.
"""
from __future__ import annotations

import json
import re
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


def _score_title(title: str, keyword: str) -> int:
    """Rough match score: exact > prefix > contains > token overlap > 0."""
    if not title or not keyword:
        return 0
    t, k = title.strip(), keyword.strip()
    if t == k:
        return 1000
    if t.startswith(k) or k.startswith(t):
        return 500
    if k in t or t in k:
        return 200
    # token overlap (CN-friendly char overlap fallback)
    return sum(1 for c in k if c in t)


def _discover_from_payload(payload: Any, keyword: str) -> list[tuple[int, int, str]]:
    """Walk a JSON payload and collect (score, baseId, title) candidates."""
    cands: list[tuple[int, int, str]] = []

    def walk(node):
        if isinstance(node, dict):
            # Find baseId + title-like field in this dict
            bid = node.get("BaseId") or node.get("baseId") or node.get("Id")
            title = (node.get("Title") or node.get("GameName")
                     or node.get("Name") or node.get("title") or "")
            if bid and title:
                try:
                    bid_int = int(bid)
                    cands.append((_score_title(str(title), keyword), bid_int, str(title)))
                except (TypeError, ValueError):
                    pass
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(payload)
    return cands


def discover_base_id(keyword: str) -> dict:
    """Discover Feigua baseId for a keyword via /V1/Member/TopSearch.

    Feigua's top-nav search box hits GET /V1/Member/TopSearch?keyword=X which
    returns `Data.GameResult.List[]` = [{BaseId, Title, DeveloperName, ...}].
    We authenticate by opening the persistent browser profile (to pick up
    session cookies), then issue a single page.request.get(...) to the API.

    Returns {"base_id": int|None, "title": str|None, "warnings": [...]}.
    """
    from urllib.parse import quote as _quote

    warnings: list[dict] = []
    if not keyword:
        return {"base_id": None, "title": None, "warnings": [
            {"source": "feigua_bili", "level": "warn",
             "message": "discover_base_id: 未提供关键词"}]}

    if not PROFILE.exists() or not any(PROFILE.iterdir()):
        return {"base_id": None, "title": None, "warnings": [
            {"source": "feigua_bili", "level": "error",
             "message": "feigua profile 不存在,请运行: python -m scripts.auth.login_feigua"}]}

    # Feigua's TopSearch is fragile around punctuation: e.g. `王者荣耀:世界`
    # returns nothing while `王者荣耀世界` matches. Build a list of candidate
    # forms and try them in order until one returns Game results.
    candidates = [keyword]
    cleaned = re.sub(r"[:\uff1a\u00b7\u30fb\u2027\-\s]+", "", keyword)
    if cleaned and cleaned != keyword:
        candidates.append(cleaned)

    payload = None
    used_kw = keyword
    try:
        with chromium_persistent_context(PROFILE, headless=True, stealth=False,
                                         prefer_real_chrome=False) as (_, ctx, page):
            try:
                page.goto("https://bz.feigua.cn/member/", timeout=30_000,
                          wait_until="domcontentloaded")
            except Exception as e:
                warnings.append({"source": "feigua_bili", "level": "warn",
                    "message": f"打开飞瓜首页警告: {e}"})
            page.wait_for_timeout(2_000)
            if "act=reload" in page.url or page.url.rstrip("/") == "https://bz.feigua.cn":
                return {"base_id": None, "title": None, "warnings": [
                    {"source": "feigua_bili", "level": "error",
                     "message": "飞瓜 session 已被挤掉, 请运行: python -m scripts.auth.login_feigua"}]}

            for kw in candidates:
                api_url = (f"https://bz.feigua.cn/V1/Member/TopSearch"
                           f"?keyword={_quote(kw)}")
                try:
                    resp = page.request.get(api_url, headers={
                        "referer": "https://bz.feigua.cn/member/"})
                    if not resp.ok:
                        continue
                    p = resp.json()
                except Exception:
                    continue
                games = ((p.get("Data") or {}).get("GameResult") or {}).get("List") or []
                if games:
                    payload = p
                    used_kw = kw
                    if kw != keyword:
                        warnings.append({"source": "feigua_bili", "level": "info",
                            "message": f"飞瓜原关键词 {keyword!r} 无结果,改用清理后 {kw!r} 命中"})
                    break
            if payload is None:
                # Last-resort: keep the last response (could be empty) for parser path.
                api_url = (f"https://bz.feigua.cn/V1/Member/TopSearch"
                           f"?keyword={_quote(keyword)}")
                try:
                    resp = page.request.get(api_url, headers={
                        "referer": "https://bz.feigua.cn/member/"})
                    payload = resp.json() if resp.ok else {}
                except Exception:
                    payload = {}
    except Exception as e:
        return {"base_id": None, "title": None, "warnings": [
            {"source": "feigua_bili", "level": "error",
             "message": f"飞瓜 discover 失败: {e}"}]}

    games = (((payload or {}).get("Data") or {}).get("GameResult") or {}).get("List") or []
    if not games:
        warnings.append({"source": "feigua_bili", "level": "warn",
            "message": f"飞瓜 TopSearch 无 Game 结果 (尝试: {candidates!r})"})
        return {"base_id": None, "title": None, "warnings": warnings}
    keyword = used_kw  # use the matched form for scoring

    candidates: list[tuple[int, int, str]] = []
    for g in games:
        bid = g.get("BaseId")
        title = g.get("Title") or ""
        if bid is None:
            continue
        try:
            bid_int = int(bid)
        except (TypeError, ValueError):
            continue
        # Feigua wraps matched chars in <em> tags; strip for scoring.
        clean_title = re.sub(r"</?em[^>]*>", "", str(title))
        candidates.append((_score_title(clean_title, keyword), bid_int, clean_title))

    if not candidates:
        warnings.append({"source": "feigua_bili", "level": "warn",
            "message": f"飞瓜 GameResult 无合法条目 ({keyword!r})"})
        return {"base_id": None, "title": None, "warnings": warnings}

    candidates.sort(key=lambda t: -t[0])
    top_score, top_bid, top_title = candidates[0]
    if top_score <= 0:
        warnings.append({"source": "feigua_bili", "level": "warn",
            "message": f"飞瓜候选均不匹配 {keyword!r} (top: {top_title!r}/{top_bid})"})
        return {"base_id": None, "title": top_title, "warnings": warnings}
    warnings.append({"source": "feigua_bili", "level": "info",
        "message": f"飞瓜 discover: {keyword!r} → baseId={top_bid} ({top_title!r})"})
    return {"base_id": top_bid, "title": top_title, "warnings": warnings}


def fetch_feigua_bili(base_id: int | str | None, start: date, end: date,
                      keyword: str | None = None) -> dict:
    """Live fetch via persistent profile. Returns {timeseries, warnings}.

    If `base_id` is falsy but `keyword` is provided, auto-discover via
    discover_base_id() and return the discovered id under key
    `discovered_base_id` so the caller can cache it.
    """
    warnings: list[dict] = []
    discovered_base_id: int | None = None

    if not base_id:
        if keyword:
            disc = discover_base_id(keyword)
            warnings.extend(disc["warnings"])
            if disc["base_id"]:
                base_id = disc["base_id"]
                discovered_base_id = disc["base_id"]
            else:
                return {"timeseries": [], "warnings": warnings,
                        "discovered_base_id": None}
        else:
            return {"timeseries": [], "warnings": [
                {"source": "feigua_bili", "level": "warn",
                 "message": "未提供 feigua_base_id 且无关键词,跳过"}],
                    "discovered_base_id": None}

    if not PROFILE.exists() or not any(PROFILE.iterdir()):
        return {"timeseries": [], "warnings": [
            {"source": "feigua_bili", "level": "error",
             "message": "feigua profile 不存在,请运行: python -m scripts.auth.login_feigua"}],
                "discovered_base_id": discovered_base_id}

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
                                "请运行: python -m scripts.auth.login_feigua"}],
                        "discovered_base_id": discovered_base_id}
    except Exception as e:
        return {"timeseries": [], "warnings": [
            {"source": "feigua_bili", "level": "error",
             "message": f"飞瓜 fetch 失败: {e}"}],
                "discovered_base_id": discovered_base_id}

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
    return {"timeseries": timeseries, "warnings": warnings,
            "discovered_base_id": discovered_base_id}
