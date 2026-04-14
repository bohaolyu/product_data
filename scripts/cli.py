"""CLI entrypoint. Parses args, resolves product (with cache), calls run_fetch."""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

from scripts.common.product_resolver import ProductCache
from scripts.common.region_mapper import to_iso
from scripts.common.time_parser import parse_date_range
from scripts.fetch import run_fetch
from scripts.sources.sensor_tower import SensorTowerClient
from scripts.sources.steam_store import search_games

CACHE_PATH = Path("output/.product_cache.json")


def _emit_stdout_json(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=False, default=str), flush=True)


def _resolve_product(platform: str, name: str,
                     interactive: bool) -> Optional[dict]:
    """Return a product dict with IDs filled. Use cache if present."""
    cache = ProductCache(CACHE_PATH)
    hit = cache.get(name)
    if hit:
        return hit

    if platform == "mobile":
        token = os.environ.get("SENSOR_TOWER_TOKEN", "").strip()
        if not token:
            return None
        stc = SensorTowerClient(token)
        ios_cands = stc.search("ios", name, limit=5)
        and_cands = stc.search("android", name, limit=5)
        if not ios_cands and not and_cands:
            return None
        first_ios = ios_cands[0] if ios_cands else {}
        first_and = and_cands[0] if and_cands else {}
        if interactive:
            print("[产品候选 iOS]", file=sys.stderr)
            for i, c in enumerate(ios_cands, 1):
                print(f"  {i}. {c.get('name')} by {c.get('publisher_name')} "
                      f"({c.get('app_id')})", file=sys.stderr)
            print("自动选取第 1 项(非交互:用 --no-interactive 跳过候选确认)",
                  file=sys.stderr)
        entry = {
            "name_input": name,
            "name_cn": name,
            "name_en": first_ios.get("name") or first_and.get("name") or name,
            "mobile": {
                "ios_app_id": first_ios.get("app_id"),
                "google_play_id": first_and.get("app_id"),
                "category": first_ios.get("category") or first_and.get("category"),
            },
        }
    elif platform == "pc":
        cands = search_games(name, limit=5)
        if not cands:
            return None
        entry = {
            "name_input": name,
            "name_cn": name,
            "name_en": cands[0].get("name") or name,
            "pc": {"steam_app_id": str(cands[0].get("id"))},
        }
    else:
        return None

    cache.set(name, entry)
    cache.save()
    return entry


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="竞品取数")
    p.add_argument("--platform", choices=["mobile", "pc"], required=True)
    p.add_argument("--product", required=True, help="产品名(中或英)")
    p.add_argument("--regions", default="",
                   help="逗号分隔;仅 mobile 需要。PC 会忽略")
    p.add_argument("--start", required=True,
                   help="YYYY-MM-DD / 2024Q4 / 过去3个月 / 最近30天")
    p.add_argument("--end", default=None)
    p.add_argument("--out", default="output")
    p.add_argument("--no-interactive", action="store_true",
                   help="非交互模式;产品候选自动取第一个")
    return p


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    args = build_parser().parse_args(argv)

    try:
        start, end = parse_date_range(args.start, args.end)
    except ValueError as e:
        _emit_stdout_json({"status":"error","error":str(e),"stage":"time_parser"})
        return 2

    if args.platform == "mobile":
        if not args.regions:
            _emit_stdout_json({"status":"error",
                "error":"--regions is required for mobile",
                "stage":"args"})
            return 2
        try:
            regions = [to_iso(x.strip()) for x in args.regions.split(",") if x.strip()]
        except ValueError as e:
            _emit_stdout_json({"status":"error","error":str(e),"stage":"region_mapper"})
            return 2
    else:
        regions = ["global"]

    prod = _resolve_product(args.platform, args.product,
                            interactive=not args.no_interactive)
    if not prod:
        _emit_stdout_json({"status":"error",
            "error":f"未能定位产品 {args.product!r};请核对名称或手工编辑 {CACHE_PATH}",
            "stage":"product_resolver"})
        return 3

    res = run_fetch(platform=args.platform, product=prod, regions=regions,
                    start=start, end=end, out_dir=args.out)
    if res["status"] != "ok":
        payload = {"status":"error", "error": res.get("error"),
            "stage": res.get("stage","fetch"),
            "warnings": res.get("warnings", [])}
        if res.get("json_path"):
            payload["json_path"] = str(res["json_path"])
        if res.get("md_path"):
            payload["md_path"] = str(res["md_path"])
        _emit_stdout_json(payload)
        return 4
    _emit_stdout_json({
        "status":"ok",
        "json_path": str(res["json_path"]),
        "md_path":   str(res["md_path"]),
        "warnings":  res["warnings"],
    })
    return 0


if __name__ == "__main__":
    sys.exit(main())
