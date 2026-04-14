"""Sniff Sensor Tower web XHRs using the persistent ST-web profile.

Skips the login_helper polling logic. Just opens the profile, navigates to a
product overview URL, captures all internal API XHR responses to a JSONL file.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from scripts.common.browser import chromium_persistent_context

PROFILE = Path(".auth/profile_st_web")
OUT = Path("output/_xhr_st_web.jsonl")
APP_ID = "1517783697"
UNIFIED_ID = "5f3b76921392d052ebf0d0ca"
COUNTRY = "US"
URLS = [
    f"https://app.sensortower.com/overview/{UNIFIED_ID}/{APP_ID}?country={COUNTRY}",
]
# After loading overview, click each of these sidebar links by visible text.
SIDEBAR_TEXTS = [
    "Downloads", "Revenue", "Sales", "Active Users", "DAU", "Usage Intelligence",
    "Rankings", "Category Rankings", "下载量", "收入", "活跃用户", "排名",
]


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fh = OUT.open("w", encoding="utf-8")
    n = {"i": 0}

    def on_resp(resp):
        u = resp.url
        if "app.sensortower.com" not in u:
            return
        if any(x in u for x in [".css", ".js", ".png", ".svg", ".gif", ".woff",
                                 ".webp", ".ico", "/static/", "/assets/"]):
            return
        try:
            ct = resp.headers.get("content-type", "")
            body = ""
            if "json" in ct.lower() or "text" in ct.lower():
                try:
                    body = resp.text()[:3000]
                except Exception:
                    pass
            fh.write(json.dumps({
                "i": n["i"], "status": resp.status,
                "method": resp.request.method, "url": u,
                "ct": ct, "body": body,
            }, ensure_ascii=False) + "\n")
            fh.flush()
            n["i"] += 1
        except Exception as e:
            print(f"capture err: {e}", file=sys.stderr)

    with chromium_persistent_context(PROFILE, headless=False) as (_, ctx, page):
        page.on("response", on_resp)
        for url in URLS:
            print(f"--- navigating: {url}", flush=True)
            try:
                page.goto(url, timeout=45_000)
            except Exception as e:
                print(f"   goto warn: {e}", file=sys.stderr)
            page.wait_for_timeout(8_000)
            print(f"   final url: {page.url}", flush=True)
        # Now try clicking sidebar nav items
        for text in SIDEBAR_TEXTS:
            try:
                # Try several ways to find the link
                for selector in [f'a:has-text("{text}")', f'button:has-text("{text}")',
                                 f'[role="link"]:has-text("{text}")',
                                 f'div:has-text("{text}")']:
                    el = page.query_selector(selector)
                    if el and el.is_visible():
                        print(f"--- clicking sidebar: {text} (via {selector})", flush=True)
                        el.click()
                        page.wait_for_timeout(7_000)
                        print(f"   after click url: {page.url}", flush=True)
                        break
            except Exception as e:
                pass

    fh.close()
    print(f"wrote {n['i']} XHRs to {OUT}", flush=True)


if __name__ == "__main__":
    main()
