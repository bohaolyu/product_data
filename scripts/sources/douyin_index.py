"""抖音指数 (巨量算数) scraper."""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any

from scripts.common.browser import chromium_context, require_state

AUTH_PATH = Path(".auth/douyin.json")
URL_TEMPLATE = "https://trendinsight.oceanengine.com/arithmetic-index?keyword={kw}"


def parse_douyin_payload(payload: dict, start: date, end: date) -> dict:
    if payload.get("status_code") not in (0, None):
        return {"timeseries": []}
    data = payload.get("data") or {}
    trends = data.get("trends") or []
    ts: list[dict] = []
    for row in trends:
        d_str = (row.get("datetime") or "")[:10]
        if not d_str:
            continue
        try:
            d = datetime.strptime(d_str, "%Y-%m-%d").date()
        except ValueError:
            continue
        if d < start or d > end:
            continue
        ts.append({"date": d.isoformat(), "region":"CN", "store":"douyin",
                   "metric":"search_index", "value": row.get("value")})
    return {"timeseries": ts}


def fetch_douyin_index(keyword: str, start: date, end: date) -> dict:
    try:
        require_state(AUTH_PATH, "抖音指数", "login_douyin.py")
    except FileNotFoundError as e:
        return {"timeseries":[], "warnings":[
            {"source":"douyin_index","level":"error","message":str(e)}]}

    captured: dict[str, Any] = {}

    def _on_response(resp):
        url = resp.url
        if ("arithmetic" in url and "trend" in url) and resp.ok:
            try:
                j = resp.json()
                captured["payload"] = j
            except Exception:
                pass

    try:
        with chromium_context(storage_state=AUTH_PATH, headless=True) as (_, _, page):
            page.on("response", _on_response)
            page.goto(URL_TEMPLATE.format(kw=keyword),
                      wait_until="networkidle", timeout=60_000)
            if "login" in page.url.lower() or "passport" in page.url:
                raise RuntimeError("抖音指数 登录已失效")
    except RuntimeError as e:
        return {"timeseries":[], "warnings":[
            {"source":"douyin_index","level":"error",
             "message":f"{e}。请运行 python scripts/auth/login_douyin.py"}]}
    except Exception as e:
        return {"timeseries":[], "warnings":[
            {"source":"douyin_index","level":"error","message":f"抖音指数 fetch 失败: {e}"}]}

    payload = captured.get("payload")
    if not payload:
        return {"timeseries":[], "warnings":[
            {"source":"douyin_index","level":"error",
             "message":"未能捕获抖音指数 XHR,检查 URL 规则"}]}
    parsed = parse_douyin_payload(payload, start, end)
    return {**parsed, "warnings":[]}
