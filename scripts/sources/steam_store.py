"""Steam store: search API + Top Selling (Global) chart rank snapshot.

The Top Selling Global chart lives at
    https://store.steampowered.com/charts/topselling/global
and is client-side rendered (no inline data, no JSON XHR). We render it with
Playwright and scrape the rendered `<a href="/app/NNN">` elements in DOM
order — each row has 2-3 links to the same app (cover image, title, badge);
we dedupe by appid while preserving first-seen order.
"""
from __future__ import annotations

from datetime import date
import re
from typing import Iterable

import requests

UA = "Mozilla/5.0 (compatible; competitive-data-fetcher/1.0)"

_TOPSELLING_URL = "https://store.steampowered.com/charts/topselling/global?l=schinese"
_SEARCH_URL = "https://store.steampowered.com/api/storesearch/"

_APPID_HREF_RE = re.compile(r'/app/(\d+)(?:/|\?|$)')


def search_games(term: str, limit: int = 5, cc: str = "us") -> list[dict]:
    r = requests.get(_SEARCH_URL,
                     params={"term": term, "l": "english", "cc": cc},
                     headers={"User-Agent": UA}, timeout=20)
    r.raise_for_status()
    items = r.json().get("items", []) or []
    return items[:limit]


# ---------------------------------------------------------------------------
# Pure parsers (unit-testable)
# ---------------------------------------------------------------------------
def _dedupe_preserve(ids: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for x in ids:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def parse_topselling_hrefs(hrefs: Iterable[str]) -> list[str]:
    """Given an ordered iterable of `<a>` href values on the Top Selling
    page, return unique appids in chart order.

    Each chart row has 2-3 links to the same app (cover image, title,
    sometimes a platform badge); dedupe by appid, preserving first-seen order.
    """
    ids: list[str] = []
    for href in hrefs:
        m = _APPID_HREF_RE.search(href or "")
        if m:
            ids.append(m.group(1))
    return _dedupe_preserve(ids)


def _rank_of(app_id: str | int, ordered_ids: list[str]) -> int | None:
    target = str(app_id)
    return ordered_ids.index(target) + 1 if target in ordered_ids else None


def _ranking_record(rank: int) -> dict:
    return {"date": date.today().isoformat(), "region": "global",
            "store": "steam_store", "chart": "steam_top_seller",
            "rank": rank}


# ---------------------------------------------------------------------------
# Live scrape (Playwright)
# ---------------------------------------------------------------------------
def _fetch_topselling_ordered_appids(timeout_s: int = 25) -> list[str]:
    """Render the Top Selling Global page and return appids in chart order.

    Raises on navigation failure; returns an empty list if no /app/NNN links
    are present (caller treats that as 'page structure changed').
    """
    # Local import so tests mocking the parser don't require Playwright.
    from scripts.common.browser import chromium_context

    hrefs: list[str] = []
    with chromium_context(headless=True) as (_, _, page):
        page.goto(_TOPSELLING_URL, wait_until="domcontentloaded",
                  timeout=45_000)
        # Chart rows render client-side after initial load.
        try:
            page.wait_for_selector('a[href*="/app/"]', timeout=timeout_s * 1000)
        except Exception:
            pass
        page.wait_for_timeout(3_000)
        hrefs = page.evaluate(
            """() => Array.from(document.querySelectorAll('a[href*=\"/app/\"]'))
                .map(a => a.getAttribute('href') || '')"""
        ) or []
    return parse_topselling_hrefs(hrefs)


def fetch_top_sellers_rank(steam_app_id: str, top_n: int = 100) -> dict:
    """Rank on Steam's Top Selling (Global) chart. {rank, rankings, warnings}.

    Note: the chart has no cc/regional variant — `/global/` is global revenue.
    """
    try:
        ids = _fetch_topselling_ordered_appids()
    except Exception as e:
        return {"rank": None, "rankings": [],
                "warnings": [{"source": "steam_store", "level": "error",
                              "message": f"top-sellers fetch failed: {e}"}]}
    if not ids:
        return {"rank": None, "rankings": [],
                "warnings": [{"source": "steam_store", "level": "error",
                    "message": "Top Selling 页面未渲染出任何 app 链接 — "
                               "可能页面结构已变(/app/NNN href 形式不再存在)"}]}
    rank = _rank_of(steam_app_id, ids[:top_n])
    if rank is None:
        return {"rank": None, "rankings": [],
                "warnings": [{"source": "steam_store", "level": "info",
                    "message": f"appid {steam_app_id} 未进入 Steam 全球热销榜 top {top_n}"}]}
    return {"rank": rank,
            "rankings": [_ranking_record(rank)],
            "warnings": []}
