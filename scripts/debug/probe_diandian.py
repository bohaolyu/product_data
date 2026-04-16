"""Probe 点点数据:
  1. Hit the appoint-rank list page and the per-app detail page
  2. Dump all XHRs so we can locate the reservation rank + count endpoints
  3. Observe URL structure (how to go from keyword -> productId)
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from scripts.common.browser import chromium_context

AUTH = Path(".auth/diandian.json")
OUT = Path("output/_diandian_probe.jsonl")

# URLs to probe in order.
# 1) The reservation-rank leaderboard (what's trending now)
# 2) A product detail page (reservation trend)
URLS = [
    # iOS 预约榜(中国区)-- no app pinned
    "https://app.diandian.com/app/cn/ios/app-appoint-rank",
    # product detail page: appoint trend for 原神(appid 1517783697 上架
    # 后就不显示预约了,但 URL 会指向 reservation tab 可观察 XHR pattern)
    "https://app.diandian.com/app/cn/ios/app/appoint-rank/trend-list?marketid=128&iso=cn&category=6014",
    # App Hotlist Studio landing
    "https://app.diandian.com/app/cn/ios/app-downloads",
]


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fh = OUT.open("w", encoding="utf-8")
    n = {"i": 0}

    def on_resp(resp):
        u = resp.url
        if "diandian.com" not in u:
            return
        if re.search(r"\.(css|js|png|jpg|svg|woff|webp|gif|ico|ttf)", u):
            return
        try:
            ct = resp.headers.get("content-type", "")
            body = ""
            if "json" in ct.lower() or "text" in ct.lower():
                try:
                    body = resp.text()[:2500]
                except Exception:
                    pass
            fh.write(json.dumps({
                "i": n["i"], "status": resp.status,
                "method": resp.request.method, "url": u,
                "ct": ct, "body": body,
            }, ensure_ascii=False) + "\n")
            fh.flush()
            n["i"] += 1
        except Exception:
            pass

    with chromium_context(storage_state=AUTH, headless=True) as (_, _, page):
        page.on("response", on_resp)
        for url in URLS:
            print(f"--- {url}")
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=45_000)
            except Exception as e:
                print(f"  goto warn: {e}")
            page.wait_for_timeout(6_000)
            print(f"  final url: {page.url}")

    fh.close()
    print(f"wrote {n['i']} XHRs to {OUT}")


if __name__ == "__main__":
    main()
