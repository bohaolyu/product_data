"""抖音指数 (巨量算数) scraper.

As of 2026-04 the service has migrated from `trendinsight.oceanengine.com`
to `creator.douyin.com/creator-micro/creator-count/arithmetic-index`. The
data endpoint is `POST /api/v2/index/get_multi_keyword_hot_trend` and the
response body is an **encrypted** string (same cipher is used across all
meta endpoints on this SPA).

Strategy: rather than reverse the JS cipher, we monkey-patch `JSON.parse`
inside the SPA via `add_init_script`. The SPA's decrypt path eventually
calls `JSON.parse(plaintext)`, so every decrypted object passes through our
hook. We scan the captured objects for the `{hot_list:[{keyword, hot_list:
[{datetime, index}]}]}` shape and return its timeseries.

Shape observed:
```
{
  "hot_list": [
    {"keyword": "原神",
     "hot_list": [{"datetime": "20260314", "index": "379161"}, ...]}
  ],
  "BaseResp": {...}
}
```
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

from scripts.common.browser import chromium_context, require_state

_PUNCT_RE = re.compile(r"[:\uff1a\u00b7\u30fb\u2027\-\s]+")

AUTH_PATH = Path(".auth/douyin.json")
BASE_URL = "https://creator.douyin.com/creator-micro/creator-count/arithmetic-index"

# JS init script: monkey-patch JSON.parse to capture decrypted objects.
# Installed before any page script runs (via context.add_init_script).
_CAPTURE_INIT_SCRIPT = r"""
(() => {
  const _parse = JSON.parse;
  window.__douyin_parses__ = [];
  JSON.parse = function(...args) {
    const r = _parse.apply(this, args);
    try {
      if (r && typeof r === 'object') {
        const s = (typeof args[0] === 'string') ? args[0] : '';
        if (s.length > 200) {
          window.__douyin_parses__.push(r);
          if (window.__douyin_parses__.length > 200) {
            window.__douyin_parses__.shift();
          }
        }
      }
    } catch (e) {}
    return r;
  };
})();
"""


def _find_trend_payload(parses: list[Any], keyword: str) -> dict | None:
    """Scan captured JSON.parse results for the trend shape.

    The real trend result has shape `{hot_list: [{keyword, hot_list: [...]}]}`.
    Pick the one whose inner `keyword` matches.
    """
    for obj in parses:
        if not isinstance(obj, dict):
            continue
        outer = obj.get("hot_list")
        if not isinstance(outer, list):
            continue
        for entry in outer:
            if not isinstance(entry, dict):
                continue
            if entry.get("keyword") != keyword:
                continue
            inner = entry.get("hot_list")
            if isinstance(inner, list) and inner:
                return entry
    return None


def parse_douyin_payload(payload: dict, start: date, end: date) -> dict:
    """Parse a decrypted trend entry into tidy timeseries records.

    Accepts two shapes:
      1. New (post-2026-04): `{keyword, hot_list: [{datetime:"YYYYMMDD",
         index:"123"}]}` — extracted from JSON.parse-hooked decrypt result.
      2. Legacy: `{status_code, data:{trends:[{datetime:"YYYY-MM-DD",value}]}}`
         — preserved so older test fixtures keep working.
    """
    # Legacy shape: refuse non-zero status_code, unwrap `data`.
    if "status_code" in payload:
        if payload.get("status_code") not in (0, None):
            return {"timeseries": []}
        inner = payload.get("data") or {}
        if isinstance(inner, dict):
            payload = inner

    ts: list[dict] = []
    rows = (payload.get("hot_list")
            or payload.get("trends")
            or payload.get("list")
            or payload.get("items")
            or [])
    for row in rows:
        if not isinstance(row, dict):
            continue
        d_str = (row.get("datetime") or row.get("date") or "")
        d = None
        if len(d_str) == 8 and d_str.isdigit():
            try:
                d = datetime.strptime(d_str, "%Y%m%d").date()
            except ValueError:
                pass
        elif len(d_str) >= 10:
            try:
                d = datetime.strptime(d_str[:10], "%Y-%m-%d").date()
            except ValueError:
                pass
        if not d or d < start or d > end:
            continue
        raw = row.get("index") if "index" in row else row.get("value")
        try:
            value = int(raw) if raw is not None and str(raw).strip() else None
        except (TypeError, ValueError):
            value = None
        ts.append({"date": d.isoformat(), "region": "CN", "store": "douyin",
                   "metric": "search_index", "value": value})
    return {"timeseries": ts}


def _search_with_keyword(page, keyword: str, warnings: list[dict]) -> list[Any]:
    """Clear the existing search box (if any), type `keyword`, submit, then
    return the currently-captured JSON.parse results."""
    try:
        # Reset parse buffer so we can tell new results from the prior attempt.
        page.evaluate("() => { window.__douyin_parses__ = []; }")
        ok = page.evaluate("""() => {
            const i = Array.from(document.querySelectorAll('input'))
                .find(n => (n.placeholder||'').includes('关键词')
                         || (n.placeholder||'').includes('输入'));
            if (!i) return false;
            i.focus(); i.click();
            // Select current value so the next `type` overwrites instead of appending.
            i.select && i.select();
            return true;
        }""")
        if not ok:
            raise RuntimeError("找不到搜索输入框")
        # Hard clear via keyboard (Select All + Delete) to avoid residue.
        page.keyboard.press("Control+A")
        page.keyboard.press("Delete")
        page.keyboard.type(keyword, delay=60)
        page.wait_for_timeout(500)
        page.keyboard.press("Enter")
        page.wait_for_timeout(10_000)
    except Exception as e:
        warnings.append({"source": "douyin_index", "level": "warn",
                         "message": f"触发搜索 {keyword!r} 失败: {e}"})
    return page.evaluate("window.__douyin_parses__ || []") or []


def fetch_douyin_index(keyword: str, start: date, end: date) -> dict:
    try:
        require_state(AUTH_PATH, "抖音指数", "login_douyin.py")
    except FileNotFoundError as e:
        return {"timeseries":[], "warnings":[
            {"source":"douyin_index","level":"error","message":str(e)}]}

    # Same punctuation-retry pattern as baidu/feigua: if original keyword has
    # `:` / `·` / `-` etc. and returns nothing, try a cleaned form.
    candidates = [keyword]
    cleaned = _PUNCT_RE.sub("", keyword)
    if cleaned and cleaned != keyword:
        candidates.append(cleaned)

    warnings: list[dict] = []
    found_entry: dict | None = None
    matched_kw = keyword
    try:
        with chromium_context(storage_state=AUTH_PATH, headless=True) as (_, ctx, page):
            ctx.add_init_script(_CAPTURE_INIT_SCRIPT)
            for kw in candidates:
                # Always start from the base URL — after a successful search,
                # URL becomes /arithmetic-index/analysis and the search input's
                # selector / placeholder changes.
                page.goto(BASE_URL, wait_until="networkidle", timeout=60_000)
                page.wait_for_timeout(3_000)
                if "/login" in page.url.lower() or "passport/web/" in page.url:
                    raise RuntimeError("抖音指数 登录已失效(重定向到登录页)")
                parses = _search_with_keyword(page, kw, warnings)
                entry = _find_trend_payload(parses, kw)
                if entry:
                    found_entry = entry
                    matched_kw = kw
                    if kw != keyword:
                        warnings.append({"source": "douyin_index", "level": "info",
                            "message": f"原关键词 {keyword!r} 无结果,改用清理后 {kw!r} 命中"})
                    break
    except RuntimeError as e:
        return {"timeseries":[], "warnings":[
            {"source":"douyin_index","level":"error",
             "message":f"{e}。请运行: python scripts/auth/login_douyin.py"}]}
    except Exception as e:
        return {"timeseries":[], "warnings":[
            {"source":"douyin_index","level":"error","message":f"抖音指数 fetch 失败: {e}"}]}

    if not found_entry:
        warnings.append({"source": "douyin_index", "level": "warn",
            "message": f"未捕获到 {keyword!r}(含候选 {candidates!r})的 trend 数据 — 可能词不在抖音索引库"})
        return {"timeseries": [], "warnings": warnings}

    parsed = parse_douyin_payload(found_entry, start, end)
    return {**parsed, "warnings": warnings}
