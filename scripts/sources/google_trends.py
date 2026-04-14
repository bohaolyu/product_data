"""Google Trends via pytrends. Returns relative index 0-100.

Includes per-region retry+backoff because Google aggressively rate-limits
multi-region scrapes (HTTP 429 within the same minute is common). Each region
gets its own TrendReq to avoid sharing throttle state.
"""
from __future__ import annotations

import time
import random
from datetime import date
import pandas as pd

from pytrends.request import TrendReq


def _make_trendreq() -> TrendReq:
    # pytrends' `retries`/`backoff_factor` kwargs pass to urllib3.util.Retry,
    # which in modern urllib3 (>=2) renamed `method_whitelist` to
    # `allowed_methods`. Older pytrends versions still pass the old name.
    # We disable pytrends' built-in retry (leave defaults) and do our own
    # outer retry in `_query_one_region` instead.
    return TrendReq(hl="en-US", tz=480, timeout=(10, 30))


def _query_one_region(keyword: str, geo: str, timeframe: str,
                      max_attempts: int = 4) -> tuple[pd.DataFrame | None, str | None]:
    """Query a single region with manual exponential backoff on 429 errors.
    Returns (dataframe, error_message). DataFrame is None if all attempts failed.
    """
    last_err = None
    for attempt in range(1, max_attempts + 1):
        try:
            pt = _make_trendreq()
            pt.build_payload([keyword], timeframe=timeframe, geo=geo)
            df = pt.interest_over_time()
            return df, None
        except Exception as e:
            last_err = str(e)
            # Detect rate-limit error and back off; otherwise return immediately.
            if "429" in last_err or "rate" in last_err.lower():
                # exponential backoff with jitter: 5s, 12s, 28s, 60s
                wait = (2 ** attempt) * 3 + random.uniform(0, 3)
                time.sleep(wait)
                continue
            return None, last_err
    return None, f"rate-limited after {max_attempts} attempts: {last_err}"


def fetch_google_trends(keyword: str, regions: list[str],
                        start: date, end: date) -> dict:
    timeseries: list[dict] = []
    warnings: list[dict] = []
    timeframe = f"{start.isoformat()} {end.isoformat()}"
    for i, region in enumerate(regions):
        if region.upper() == "CN":
            warnings.append({"source":"google_trends","level":"info",
                "message":"CN 区域无 Google Trends 数据,跳过"})
            continue
        # Map "global" / "GLOBAL" to empty string (pytrends worldwide).
        geo = "" if region.upper() in ("GLOBAL", "WORLDWIDE", "WW") else region.upper()
        # Stagger requests across regions to avoid burst rate-limit
        if i > 0:
            time.sleep(2 + random.uniform(0, 1))
        df, err = _query_one_region(keyword, geo, timeframe)
        if err:
            warnings.append({"source":"google_trends","level":"error",
                "message":f"{region} 查询失败: {err}"})
            continue
        if df is None or df.empty:
            warnings.append({"source":"google_trends","level":"warn",
                "message":f"{region} 无数据返回"})
            continue
        if "isPartial" in df.columns:
            df = df.drop(columns=["isPartial"])
        series = df[keyword]
        for ts, val in series.items():
            d = pd.to_datetime(ts).date()
            timeseries.append({"date": d.isoformat(),
                "region": geo or "global",
                "store":"google_trends","metric":"search_index_relative",
                "value": int(val)})
    warnings.append({"source":"google_trends","level":"info",
        "message":"Google Trends 为相对值(0-100),不可与百度/抖音绝对指数直接比较"})
    return {"timeseries": timeseries, "warnings": warnings}
