"""Steam store: search + top-sellers snapshot rank (games-only, top 100)."""
from __future__ import annotations

from datetime import date
import re
import requests

UA = "Mozilla/5.0 (compatible; competitive-data-fetcher/1.0)"

_TOP_URL = "https://store.steampowered.com/search/results/"
_SEARCH_URL = "https://store.steampowered.com/api/storesearch/"


def search_games(term: str, limit: int = 5, cc: str = "us") -> list[dict]:
    r = requests.get(_SEARCH_URL,
                     params={"term": term, "l":"english", "cc": cc},
                     headers={"User-Agent": UA}, timeout=20)
    r.raise_for_status()
    items = r.json().get("items", []) or []
    return items[:limit]


_APPID_RE = re.compile(r'data-ds-appid="(\d+)"')


def fetch_top_sellers_rank(steam_app_id: str, top_n: int = 100) -> dict:
    """Return {rank, rankings, warnings}. rank is 1-based or None if not in top_n."""
    r = requests.get(_TOP_URL,
        params={"filter":"topsellers","category1":"998","count":str(top_n),"json":"1"},
        headers={"User-Agent": UA}, timeout=30)
    try:
        r.raise_for_status()
        html = r.json().get("results_html","")
    except Exception as e:
        return {"rank": None, "rankings": [],
                "warnings":[{"source":"steam_store","level":"error",
                             "message":f"top-sellers fetch failed: {e}"}]}
    ids = _APPID_RE.findall(html)
    target = str(steam_app_id)
    if target in ids:
        rank = ids.index(target) + 1
        return {"rank": rank,
                "rankings":[{"date": date.today().isoformat(), "region":"global",
                             "store":"steam_store","chart":"steam_top_seller","rank":rank}],
                "warnings":[]}
    return {"rank": None, "rankings":[],
            "warnings":[{"source":"steam_store","level":"info",
                "message":f"appid {target} 未进入 Steam 热销榜 top {top_n}"}]}
