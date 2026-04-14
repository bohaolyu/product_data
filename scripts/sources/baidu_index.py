"""百度指数 scraper.

Splits into:
  parse_baidu_plain(...)   — pure parser on already-decrypted plaintext (tested)
  _decrypt(cipher, key)    — decryption of baidu's custom cipher (isolated)
  fetch_baidu_index(...)   — Playwright live fetch: get cipher+key via XHR, decrypt, parse

The decryption algorithm uses a published community technique (character-pair
substitution with a key derived from `uniqid`). We intentionally keep the
decryption code separate so it can be replaced if baidu changes the scheme.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from scripts.common.browser import chromium_context, require_state

AUTH_PATH = Path(".auth/baidu.json")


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


def fetch_baidu_index(keyword: str, start: date, end: date) -> dict:
    warnings: list[dict] = []
    try:
        require_state(AUTH_PATH, "百度指数", "login_baidu.py")
    except FileNotFoundError as e:
        return {"timeseries":[], "warnings":[
            {"source":"baidu_index","level":"error","message":str(e)}]}

    index_payload: dict[str, Any] = {}
    ptbk: dict[str, str] = {"v": ""}

    def _on_response(resp):
        url = resp.url
        if "SearchApi/index" in url and resp.ok:
            try:
                index_payload.update(resp.json())
            except Exception:
                pass
        elif "SearchApi/ptbk" in url and resp.ok:
            try:
                j = resp.json()
                key = j.get("data") or j.get("result") or ""
                if isinstance(key, str):
                    ptbk["v"] = key
            except Exception:
                pass

    try:
        with chromium_context(storage_state=AUTH_PATH, headless=True) as (_, _, page):
            page.on("response", _on_response)
            q = urlencode({
                "area": 0,
                "word": json.dumps([[{"name": keyword, "wordType": 1}]]),
                "startDate": start.isoformat(),
                "endDate": end.isoformat(),
            })
            page.goto(f"https://index.baidu.com/v2/main/index.html#/trend/{keyword}?"
                      + q, wait_until="networkidle", timeout=60_000)
            if "passport" in page.url or "login" in page.url.lower():
                raise RuntimeError("百度指数 登录已失效")
    except RuntimeError as e:
        return {"timeseries":[], "warnings":[
            {"source":"baidu_index","level":"error",
             "message":f"{e}。请运行 /竞品取数-relogin baidu 或 python scripts/auth/login_baidu.py"}]}
    except Exception as e:
        return {"timeseries":[], "warnings":[
            {"source":"baidu_index","level":"error","message":f"百度指数 fetch 失败: {e}"}]}

    try:
        data = index_payload.get("data") or {}
        cipher = data["userIndexes"][0]["all"]["data"]
        key = ptbk["v"]
        if not key:
            raise ValueError("未拿到 ptbk decrypt key")
        plain_str = _decrypt(cipher, key)
        plain_payload = {"keyword": keyword, "all": plain_str,
                         "startDate": start.isoformat(),
                         "endDate": end.isoformat()}
    except Exception as e:
        return {"timeseries":[], "warnings":[
            {"source":"baidu_index","level":"error",
             "message":f"百度指数解密失败: {e}(加密方案可能已变更)"}]}

    parsed = parse_baidu_plain(plain_payload, start, end)
    return {**parsed, "warnings": warnings}
