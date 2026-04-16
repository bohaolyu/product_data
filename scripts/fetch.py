"""Orchestrate all data sources, aggregate, write JSON + Markdown."""
from __future__ import annotations

import json
import os
from datetime import date, datetime
from pathlib import Path

from scripts.common.aggregator import aggregate
from scripts.common.md_summary import render_summary
from scripts.common.schema import SCHEMA_VERSION, validate_output
from scripts.sources.sensor_tower import fetch_mobile
from scripts.sources.sensor_tower_web import fetch_mobile_via_web
from scripts.sources.steamcharts import fetch_pc_ccu
from scripts.sources.steam_store import fetch_top_sellers_rank
from scripts.sources.vgi import fetch_vgi
from scripts.sources.baidu_index import fetch_baidu_index
from scripts.sources.google_trends import fetch_google_trends
from scripts.sources.douyin_index import fetch_douyin_index
from scripts.sources.feigua_bili import fetch_feigua_bili
from scripts.sources.diandian import fetch_diandian_reservations


def _safe_name(s: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in s)


def run_fetch(*, platform: str, product: dict, regions: list[str],
              start: date, end: date, out_dir: str | Path,
              with_rankings: bool = False,
              with_preorder: bool = False) -> dict:
    """Main orchestrator. Returns {status, json_path, md_path, warnings}."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    timeseries: list[dict] = []
    rankings: list[dict] = []
    warnings: list[dict] = []
    sources_used: list[str] = []

    if platform == "mobile":
        token = os.environ.get("SENSOR_TOWER_TOKEN", "").strip()
        api_ts: list[dict] = []
        api_warnings: list[dict] = []
        if token:
            res = fetch_mobile(token, product, regions, start, end,
                               with_rankings=with_rankings)
            api_ts = res["timeseries"]
            rankings += res["rankings"]
            api_warnings = res["warnings"]
            sources_used.append("sensor_tower")
        else:
            api_warnings.append({"source": "sensor_tower", "level": "warn",
                "message": "SENSOR_TOWER_TOKEN missing — skipping API, will try web fallback"})

        # Detect whether the API returned no real data (empty or only errors
        # from the sensor_tower source). If so, fall back to web XHR.
        api_errored_keys = {"sensor_tower"} & {
            w["source"] for w in api_warnings if w.get("level") == "error"
        }
        api_has_data = bool(api_ts)
        if not api_has_data or api_errored_keys:
            web_res = fetch_mobile_via_web(product, regions, start, end)
            if web_res["timeseries"]:
                # Web succeeded — use its data, drop API's empty result, keep
                # both warnings so the user can see what happened.
                api_warnings.append({"source": "sensor_tower", "level": "info",
                    "message": "API empty/errored — using ST web XHR fallback"})
                timeseries += web_res["timeseries"]
                rankings += web_res["rankings"]
                warnings += api_warnings + web_res["warnings"]
                sources_used.append("sensor_tower_web")
            else:
                # Both failed
                timeseries += api_ts
                warnings += api_warnings + web_res["warnings"]
                if "sensor_tower_web" not in sources_used:
                    sources_used.append("sensor_tower_web")
        else:
            timeseries += api_ts
            warnings += api_warnings
    elif platform == "pc":
        steam_id = (product.get("pc") or {}).get("steam_app_id")
        if not steam_id:
            return {"status":"error","error":"pc.steam_app_id missing",
                    "stage":"steamcharts"}
        res1 = fetch_pc_ccu(steam_id, start, end)
        timeseries += res1["timeseries"]; warnings += res1["warnings"]
        sources_used.append("steamcharts")
        res2 = fetch_top_sellers_rank(steam_id)
        rankings += res2["rankings"]; warnings += res2["warnings"]
        sources_used.append("steam_store")
        if with_preorder:
            res3 = fetch_vgi(steam_id, product.get("name_en") or product["name_input"],
                            start, end)
            timeseries += res3["timeseries"]; rankings += res3["rankings"]
            warnings  += res3["warnings"]
            sources_used.append("vgi")
        else:
            warnings.append({"source": "vgi", "level": "info",
                "message": "VGI 愿望单/销量默认跳过 — 对未上线游戏有价值,用 --with-preorder 启用"})
    else:
        return {"status":"error","error":f"unknown platform: {platform}",
                "stage":"router"}

    cn_keyword = product.get("name_cn") or product["name_input"]
    en_keyword = product.get("name_en") or product["name_input"]

    # Fire CN-only generic sources whenever EITHER:
    #   - mobile query includes CN region, OR
    #   - PC query (PC products are usually globally available, with CN audience
    #     visible on baidu/feigua even though Steam is "global")
    cn_relevant = any(r.upper() == "CN" for r in regions) or platform == "pc"
    if cn_relevant:
        b = fetch_baidu_index(cn_keyword, start, end)
        timeseries += b["timeseries"]; warnings += b["warnings"]
        sources_used.append("baidu_index")
        d_ = fetch_douyin_index(cn_keyword, start, end)
        timeseries += d_["timeseries"]; warnings += d_["warnings"]
        sources_used.append("douyin_index")
        # 飞瓜 B 站版 (CN-only): needs feigua_base_id from product cache.
        # If missing, fetch_feigua_bili auto-discovers via keyword search.
        feigua_base_id = (product.get("bili") or {}).get("feigua_base_id")
        f_ = fetch_feigua_bili(feigua_base_id, start, end, keyword=cn_keyword)
        timeseries += f_["timeseries"]; warnings += f_["warnings"]
        sources_used.append("feigua_bili")
        # Persist discovered baseId back into the product cache for next runs.
        discovered = f_.get("discovered_base_id")
        if discovered and not feigua_base_id:
            try:
                from scripts.common.product_resolver import ProductCache
                CACHE_PATH = Path("output/.product_cache.json")
                cache = ProductCache(CACHE_PATH)
                entry = cache.get(product.get("name_input") or "") or dict(product)
                entry.setdefault("bili", {})["feigua_base_id"] = discovered
                cache.set(product.get("name_input") or entry.get("name_input"), entry)
                cache.save()
            except Exception as e:
                warnings.append({"source": "feigua_bili", "level": "warn",
                    "message": f"写入 baseId 到 product_cache 失败: {e}"})

        # 点点数据 TapTap 预约榜 (CN, mobile, unreleased games)
        # Opt-in via --with-preorder; only meaningful for mobile titles.
        if platform == "mobile":
            if with_preorder:
                dd = fetch_diandian_reservations(cn_keyword, start, end)
                timeseries += dd["timeseries"]; warnings += dd["warnings"]
                sources_used.append("diandian")
            else:
                warnings.append({"source": "diandian", "level": "info",
                    "message": "点点 TapTap 预约数据默认跳过 — 对未上线 CN 手游有价值,用 --with-preorder 启用"})
    else:
        warnings.append({"source":"baidu_index","level":"info",
            "message":"本次未包含 CN 区域,跳过百度指数"})
        warnings.append({"source":"douyin_index","level":"info",
            "message":"本次未包含 CN 区域,跳过抖音指数"})
        warnings.append({"source":"feigua_bili","level":"info",
            "message":"本次未包含 CN 区域,跳过飞瓜B站"})

    overseas = [r.upper() for r in regions if r.upper() != "CN"]
    if overseas:
        g = fetch_google_trends(en_keyword, overseas, start, end)
        timeseries += g["timeseries"]; warnings += g["warnings"]
        sources_used.append("google_trends")
    else:
        warnings.append({"source":"google_trends","level":"info",
            "message":"无海外区域,跳过 Google Trends"})

    aggr = aggregate(timeseries)
    doc = {
        "meta": {
            "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "platform": platform,
            "date_range": {"start": start.isoformat(), "end": end.isoformat()},
            "regions": regions,
            "granularity": "daily",
            "sources_used": sources_used,
            "schema_version": SCHEMA_VERSION,
        },
        "product": product,
        "timeseries": timeseries,
        "rankings": rankings,
        "aggregates": aggr,
        "warnings": warnings,
    }
    validate_output(doc)

    stem = f"{_safe_name(product['name_input'])}_{start.strftime('%Y%m%d')}-{end.strftime('%Y%m%d')}"
    json_path = out_dir / f"{stem}.json"
    md_path   = out_dir / f"{stem}.md"
    json_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2),
                         encoding="utf-8")
    md_path.write_text(render_summary(doc), encoding="utf-8")

    # Decide status: error only if every attempted source errored out.
    errored_sources = {w["source"] for w in warnings if w.get("level") == "error"}
    all_errored = bool(sources_used) and set(sources_used).issubset(errored_sources)
    return {"status": "error" if all_errored else "ok",
            "error": "all data sources failed — see warnings" if all_errored else None,
            "json_path": json_path, "md_path": md_path,
            "warnings": warnings}
