"""Google Trends via pytrends. Returns relative index 0-100."""
from __future__ import annotations

from datetime import date
import pandas as pd

from pytrends.request import TrendReq


def _make_trendreq() -> TrendReq:
    return TrendReq(hl="en-US", tz=480, timeout=(10, 30))


def fetch_google_trends(keyword: str, regions: list[str],
                        start: date, end: date) -> dict:
    timeseries: list[dict] = []
    warnings: list[dict] = []
    pt = _make_trendreq()
    timeframe = f"{start.isoformat()} {end.isoformat()}"
    for region in regions:
        if region.upper() == "CN":
            warnings.append({"source":"google_trends","level":"info",
                "message":"CN 区域无 Google Trends 数据,跳过"})
            continue
        try:
            pt.build_payload([keyword], timeframe=timeframe, geo=region.upper())
            df = pt.interest_over_time()
        except Exception as e:
            warnings.append({"source":"google_trends","level":"error",
                "message":f"{region} 查询失败: {e}"})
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
            timeseries.append({"date": d.isoformat(), "region": region.upper(),
                "store":"google_trends","metric":"search_index_relative",
                "value": int(val)})
    warnings.append({"source":"google_trends","level":"info",
        "message":"Google Trends 为相对值(0-100),不可与百度/抖音绝对指数直接比较"})
    return {"timeseries": timeseries, "warnings": warnings}
