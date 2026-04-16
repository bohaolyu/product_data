"""百度指数 scraper.

Splits into:
  parse_baidu_plain(...)   — pure parser on already-decrypted plaintext (tested)
  _decrypt(cipher, key)    — decryption of baidu's custom cipher (isolated)
  fetch_baidu_index(...)   — Playwright live fetch: get cipher+key via XHR, decrypt, parse

The decryption algorithm uses a published community technique (character-pair
substitution with a key from `/Interface/ptbk?uniqid=...`).

Keyword punctuation: Baidu's `/api/AddWordApi/checkWordsExists` returns
`status: 10003` for words containing `:`/`：`/`·` etc. — when this happens the
SPA suppresses the SearchApi/index XHR. We automatically retry with a cleaned
(punctuation-stripped) form of the keyword.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote

from scripts.common.browser import chromium_context, require_state

AUTH_PATH = Path(".auth/baidu.json")

_PUNCT_RE = re.compile(r"[:\uff1a\u00b7\u30fb\u2027\-\s]+")


def _candidate_keywords(keyword: str) -> list[str]:
    """Return [original, cleaned] (dedup'd, non-empty)."""
    out = [keyword]
    cleaned = _PUNCT_RE.sub("", keyword)
    if cleaned and cleaned != keyword:
        out.append(cleaned)
    return out


def parse_baidu_plain(plain: dict, start: date, end: date) -> dict:
    """Parse a decrypted baidu index payload into tidy timeseries records."""
    all_str = plain.get("all") or ""
    if not all_str:
        return {"timeseries": []}
    values_raw = all_str.split(",")
    sd_str = plain.get("startDate") or start.isoformat()
    sd = datetime.strptime(sd_str, "%Y-%m-%d").date()

    ts: list[dict] = []
    for i, v in enumerate(values_raw):
        d = sd + timedelta(days=i)
        if d < start or d > end:
            continue
        try:
            val = int(v)
        except ValueError:
            val = None
        ts.append({"date": d.isoformat(), "region":"CN", "store":"baidu",
                   "metric":"search_index", "value": val})
    return {"timeseries": ts}


def _decrypt(cipher: str, key: str) -> str:
    """Baidu index cipher: key is two halves; first half = chars, second = replacements."""
    half = len(key) // 2
    a, b = key[:half], key[half:]
    table = dict(zip(a, b))
    return "".join(table.get(ch, ch) for ch in cipher)


def _baidu_days(start: date, end: date) -> int:
    """Map a requested range to one of baidu's supported window sizes.

    Baidu's date picker has fixed presets; passing arbitrary `days=N` to the
    SPA URL works for these presets but custom ranges require date-picker
    interaction. We pick the smallest preset that contains the requested range.
    """
    span = (end - start).days + 1
    for preset in (7, 30, 90, 180, 365):
        if span <= preset:
            return preset
    return 365


def _try_fetch_one(page, keyword: str, days: int,
                   index_payload: dict, ptbk: dict) -> bool:
    """Navigate to baidu index for one keyword. Returns True on success."""
    kw = quote(keyword)
    url = (f"https://index.baidu.com/v2/main/index.html#/trend/"
           f"{kw}?words={kw}&days={days}")
    page.goto(url, wait_until="networkidle", timeout=60_000)
    page.wait_for_timeout(2000)
    if "passport" in page.url or "/login" in page.url.lower():
        raise RuntimeError("百度指数 登录已失效")
    return bool((index_payload.get("data") or {}).get("userIndexes"))


def fetch_baidu_index(keyword: str, start: date, end: date) -> dict:
    warnings: list[dict] = []
    try:
        require_state(AUTH_PATH, "百度指数", "login_baidu.py")
    except FileNotFoundError as e:
        return {"timeseries":[], "warnings":[
            {"source":"baidu_index","level":"error","message":str(e)}]}

    days = _baidu_days(start, end)
    span = (end - start).days + 1
    if days > span:
        warnings.append({"source":"baidu_index","level":"info",
            "message":f"百度指数仅支持固定窗口({days}天),实际请求{span}天 — "
                      f"返回较大窗口后按区间过滤"})

    index_payload: dict[str, Any] = {}
    ptbk: dict[str, str] = {"v": ""}
    # Track whether checkWordsExists came back with a non-0 word status
    # (10003 = not in dictionary), to give a clearer error message.
    word_status: dict[str, Any] = {}

    def _on_response(resp):
        url = resp.url
        if "/api/SearchApi/index?" in url and resp.ok:
            try:
                j = resp.json()
                if isinstance(j, dict) and j.get("data", {}).get("userIndexes"):
                    index_payload.clear()
                    index_payload.update(j)
            except Exception:
                pass
        elif "/Interface/ptbk" in url and resp.ok:
            try:
                j = resp.json()
                key = j.get("data") or j.get("result") or ""
                if isinstance(key, str) and key:
                    ptbk["v"] = key
            except Exception:
                pass
        elif "/api/AddWordApi/checkWordsExists" in url and resp.ok:
            try:
                j = resp.json()
                result = (j.get("data") or {}).get("result") or []
                # Preserve ALL negative statuses; positive (existing) leaves
                # the record empty and the index XHR fires normally.
                for r in result:
                    st = r.get("status")
                    if st:  # 0 = OK; anything else is a problem
                        word_status[r.get("word") or ""] = st
            except Exception:
                pass

    candidates = _candidate_keywords(keyword)
    used_kw = keyword
    try:
        with chromium_context(storage_state=AUTH_PATH, headless=True) as (_, _, page):
            page.on("response", _on_response)
            for kw in candidates:
                index_payload.clear()
                if _try_fetch_one(page, kw, days, index_payload, ptbk):
                    used_kw = kw
                    if kw != keyword:
                        warnings.append({"source":"baidu_index","level":"info",
                            "message":f"原关键词 {keyword!r} 未被百度索引"
                                     f"(checkWordsExists status={word_status.get(keyword)}),"
                                     f"改用清理后 {kw!r} 命中"})
                    break
            else:
                # Exhausted candidates; leave index_payload as-is (probably empty).
                pass
    except RuntimeError as e:
        return {"timeseries":[], "warnings":[
            {"source":"baidu_index","level":"error",
             "message":f"{e}。请运行 /竞品取数-relogin baidu 或 python -m scripts.auth.login_baidu"}]}
    except Exception as e:
        return {"timeseries":[], "warnings":[
            {"source":"baidu_index","level":"error","message":f"百度指数 fetch 失败: {e}"}]}

    try:
        data = index_payload.get("data") or {}
        if not data.get("userIndexes"):
            if word_status:
                hints = ", ".join(f"{w!r} status={s}" for w, s in word_status.items())
                raise ValueError(f"该词不在百度指数库 (checkWordsExists: {hints})")
            raise ValueError("未捕获到 SearchApi/index 响应")
        idx0 = data["userIndexes"][0]
        cipher = idx0["all"]["data"]
        sd = idx0["all"].get("startDate") or start.isoformat()
        key = ptbk["v"]
        if not key:
            raise ValueError("未拿到 ptbk decrypt key")
        plain_str = _decrypt(cipher, key)
        plain_payload = {"keyword": used_kw, "all": plain_str,
                         "startDate": sd, "endDate": end.isoformat()}
    except Exception as e:
        return {"timeseries":[], "warnings": warnings + [
            {"source":"baidu_index","level":"error",
             "message":f"百度指数解密失败: {e}"}]}

    parsed = parse_baidu_plain(plain_payload, start, end)
    return {**parsed, "warnings": warnings}
