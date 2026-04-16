"""点点数据 TapTap 预约榜 scraper (CN, mobile, unreleased games).

For not-yet-launched CN mobile titles, 点点 exposes a live view of the
TapTap 预约榜 (pre-release reservation chart) plus a per-day new-reservation
series. We consume these endpoints via Playwright (requests need a signed
`k=...` query param that the SPA builds client-side — bypassing Playwright
gets you empty arrays):

  1. `GET /pc/app/v1/rank?market_id=12&brand_id=2&sub_brand_id=2&page=N`
     → the leaderboard (20 entries per page). We scan page 1 to find the
     target product by name.
  2. `GET /pc/app/v1/app/rank/trend?id=<productId>&...`
     → rank history: `data.list[].stats = [[unix_ts, rank], ...]`. The
     entry whose `sub_brand_id == "预约榜"` is the one we want.
  3. `GET /pc/app/v1/app/taptap/download/trend?id=<productId>&...`
     → daily new-reservation count: `data.status = [[unix_ts, count], ...]`.
     Default window is ~7 days; longer windows appear gated behind VIP.

The product detail page at `/app/<productId>/taptap-downloads?market=12` is
what fires all three XHRs in one load, so that's the single page we render.

Outputs (store="diandian", region="CN"):
  * diandian_reservation_rank — daily rank on TapTap 预约榜
  * diandian_reservation_new  — daily new reservation count
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# 点点 timestamps are midnight Beijing (CST = UTC+8). Converting as UTC would
# shift the date back one day (16:00 UTC ≠ the "Chinese day" users care about).
_CST = timezone(timedelta(hours=8))

from scripts.common.browser import chromium_context, require_state

AUTH_PATH = Path(".auth/diandian.json")
LEADERBOARD_URL = "https://app.diandian.com/rank/taptap/2-2"
# Main product page fires `/app/rank/trend` (rank history) but NOT daily
# downloads; the `-downloads` sub-page fires daily new-reservations but NOT
# rank trend. Load both to capture everything.
DETAIL_URL_TEMPLATE = "https://app.diandian.com/app/{pid}/taptap?market=12"
DOWNLOADS_URL_TEMPLATE = "https://app.diandian.com/app/{pid}/taptap-downloads?market=12"

# Leaderboard pagination: fetch up to this many pages before giving up on
# keyword match. 20 apps/page × 5 pages = top 100 covered.
MAX_PAGES = 5

_PUNCT_RE = re.compile(r"[:\uff1a\u00b7\u30fb\u2027\-\s]+")


def _candidate_keywords(keyword: str) -> list[str]:
    """[original, punct-stripped] dedup'd."""
    out = [keyword]
    cleaned = _PUNCT_RE.sub("", keyword)
    if cleaned and cleaned != keyword:
        out.append(cleaned)
    return out


def _score_title(title: str, keyword: str) -> int:
    """Same scoring as feigua/baidu."""
    if not title or not keyword:
        return 0
    t, k = title.strip(), keyword.strip()
    if t == k:
        return 1000
    if t.startswith(k) or k.startswith(t):
        return 500
    if k in t or t in k:
        return 200
    return sum(1 for c in k if c in t)


def _find_in_apps(apps: list[dict], keyword: str) -> dict | None:
    """Return the best-matching app for `keyword` (with punct cleanup)."""
    candidates = []
    for app in apps:
        for kw in _candidate_keywords(keyword):
            score = _score_title(app.get("name") or "", kw)
            if score > 0:
                candidates.append((score, app))
                break
    if not candidates:
        return None
    candidates.sort(key=lambda t: -t[0])
    return candidates[0][1]


def parse_rank_trend(trend_payload: dict, start: date, end: date) -> list[dict]:
    """Parse `/pc/app/v1/app/rank/trend` response into rank timeseries rows.

    Shape: data.list[].stats = [[unix_ts_seconds, rank_int], ...]
    Multiple `list` entries (one per chart) get flattened; we take the
    first one whose sub_brand_id indicates 预约榜.
    """
    out: list[dict] = []
    entries = ((trend_payload or {}).get("data") or {}).get("list") or []
    chosen = None
    for e in entries:
        sb = str(e.get("sub_brand_id") or "")
        if "预约" in sb:
            chosen = e
            break
    # Fallback: first entry if no 预约-specific one found
    if chosen is None and entries:
        chosen = entries[0]
    if not chosen:
        return out
    for ts, rank in chosen.get("stats") or []:
        try:
            d = datetime.fromtimestamp(int(ts), tz=_CST).date()
            rank_int = int(rank)
        except (TypeError, ValueError):
            continue
        if d < start or d > end:
            continue
        out.append({"date": d.isoformat(), "region": "CN", "store": "diandian",
                    "metric": "diandian_reservation_rank", "value": rank_int})
    # Sort by date for downstream aggregators.
    out.sort(key=lambda r: r["date"])
    return out


def parse_download_trend(trend_payload: dict, start: date, end: date) -> list[dict]:
    """Parse `/pc/app/v1/app/taptap/download/trend` → daily new-reservation
    timeseries rows.

    Shape: data.status = [[unix_ts_cst, daily_count_int], ...]. Points
    outside the requested window are filtered out. On TapTap's 预约榜
    (unreleased games), this "download" count is really "new reservations
    added today".
    """
    out: list[dict] = []
    status = (((trend_payload or {}).get("data") or {}).get("status")) or []
    for ts, count in status:
        try:
            d = datetime.fromtimestamp(int(ts), tz=_CST).date()
            c = int(count)
        except (TypeError, ValueError):
            continue
        if d < start or d > end:
            continue
        out.append({"date": d.isoformat(), "region": "CN", "store": "diandian",
                    "metric": "diandian_reservation_new", "value": c})
    out.sort(key=lambda r: r["date"])
    return out


def fetch_diandian_reservations(keyword: str, start: date, end: date) -> dict:
    """Live fetch. Returns {timeseries, warnings}."""
    warnings: list[dict] = []
    try:
        require_state(AUTH_PATH, "点点数据", "login_diandian.py")
    except FileNotFoundError as e:
        return {"timeseries": [], "warnings": [
            {"source": "diandian", "level": "error", "message": str(e)}]}

    rank_pages: list[dict] = []         # captured leaderboard XHR bodies
    rank_trend: dict | None = None      # /app/rank/trend → rank history
    download_trend: dict | None = None  # /app/taptap/download/trend → daily
                                        # new reservations

    def on_resp(resp):
        nonlocal rank_trend, download_trend
        u = resp.url
        if "api.diandian.com" not in u or not resp.ok:
            return
        try:
            if "/pc/app/v1/rank?" in u and "market_id=12" in u:
                rank_pages.append(resp.json())
            elif "/pc/app/v1/app/rank/trend?" in u:
                rank_trend = resp.json()
            elif "/pc/app/v1/app/taptap/download/trend?" in u:
                download_trend = resp.json()
        except Exception:
            pass

    try:
        with chromium_context(storage_state=AUTH_PATH, headless=True) as (_, _, page):
            page.on("response", on_resp)
            # Hit the leaderboard to pick up the first page of apps via the
            # browser's signed XHR.
            page.goto(LEADERBOARD_URL, wait_until="domcontentloaded",
                      timeout=45_000)
            page.wait_for_timeout(6_000)
            if "login" in page.url.lower():
                raise RuntimeError("点点 登录已失效")

            # Scan page 1 apps; if no match, paginate via page.request.get
            # with the page querystring patched — but because signing is
            # client-side, we instead navigate `?page=N` via the SPA router.
            # Practical observation: the SPA re-fires the rank XHR when the
            # page parameter changes. For now we rely on page 1 (20 apps);
            # coverage is sufficient for the intended "top reservation
            # games" use case.

            # Aggregate all apps we saw so far (rank_pages[*].data.apps).
            apps: list[dict] = []
            for rp in rank_pages:
                apps.extend(((rp.get("data") or {}).get("apps") or []))
            if not apps:
                return {"timeseries": [], "warnings": [
                    {"source": "diandian", "level": "error",
                     "message": "点点 TapTap 预约榜 XHR 未捕获,可能页面结构改动"}]}

            matched = _find_in_apps(apps, keyword)
            if not matched:
                return {"timeseries": [], "warnings": [
                    {"source": "diandian", "level": "warn",
                     "message": f"{keyword!r} 未进入 TapTap 预约榜 Top {len(apps)} "
                                f"— 该游戏可能已上线、或未在榜前列"}]}

            # Implicit rank from position in the aggregated list.
            snapshot_rank = apps.index(matched) + 1
            pid = matched.get("id") or ""
            if not pid:
                return {"timeseries": [], "warnings": [
                    {"source": "diandian", "level": "error",
                     "message": f"匹配到 {matched.get('name')!r} 但未返回 productId"}]}

            # Main product page → triggers /app/rank/trend (rank history).
            page.goto(DETAIL_URL_TEMPLATE.format(pid=pid),
                      wait_until="domcontentloaded", timeout=45_000)
            page.wait_for_timeout(6_000)
            # Downloads sub-page → triggers /app/taptap/download/trend
            # (daily new reservations).
            page.goto(DOWNLOADS_URL_TEMPLATE.format(pid=pid),
                      wait_until="domcontentloaded", timeout=45_000)
            page.wait_for_timeout(6_000)

    except RuntimeError as e:
        return {"timeseries": [], "warnings": [
            {"source": "diandian", "level": "error",
             "message": f"{e}。请运行: python scripts/auth/login_diandian.py"}]}
    except Exception as e:
        return {"timeseries": [], "warnings": [
            {"source": "diandian", "level": "error",
             "message": f"点点 fetch 失败: {e}"}]}

    timeseries: list[dict] = []
    today = date.today()

    # 1) Rank trend — daily rank rows within requested window
    if rank_trend:
        rows = parse_rank_trend(rank_trend, start, end)
        if rows:
            timeseries.extend(rows)
        else:
            warnings.append({"source": "diandian", "level": "info",
                "message": f"点点 rank/trend 无窗口内数据 ({start}..{end})"})
    else:
        # Fallback: at least emit today's snapshot rank from the list position
        warnings.append({"source": "diandian", "level": "warn",
            "message": "点点 rank/trend XHR 未捕获;只用快照排名(今日)"})
        if start <= today <= end:
            timeseries.append({"date": today.isoformat(), "region": "CN",
                "store": "diandian", "metric": "diandian_reservation_rank",
                "value": snapshot_rank})

    # 2) Daily new reservation count
    if download_trend:
        rows = parse_download_trend(download_trend, start, end)
        timeseries.extend(rows)
        # If the user's window extends beyond what 点点 returned (default 7d;
        # longer windows are VIP-gated), surface that as a warning.
        status_len = len(((download_trend.get("data") or {}).get("status")) or [])
        days_requested = (end - start).days + 1
        if days_requested > status_len > 0:
            warnings.append({"source": "diandian", "level": "info",
                "message": f"点点 daily-reservation 仅返回 {status_len} 天(请求 {days_requested} 天)"
                           f" — 更长区间需 VIP,已按实际返回截断"})
        if not rows and status_len:
            warnings.append({"source": "diandian", "level": "info",
                "message": f"点点 daily-reservation 返回了 {status_len} 个点,但均落在窗口外"})
    else:
        warnings.append({"source": "diandian", "level": "warn",
            "message": "点点 download/trend XHR 未捕获,缺失日新增预约"})

    return {"timeseries": timeseries, "warnings": warnings}
