"""Probe 巨量算数 to find the real keyword-trend data XHR.

Opens trendinsight.oceanengine.com headfully with saved auth, navigates around
known URL patterns, and dumps every captured XHR. Use this to reverse-engineer
the actual data endpoint.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from scripts.common.browser import chromium_context

OUT = Path("output/_xhr_douyin_probe.jsonl")
AUTH = Path(".auth/douyin.json")
URLS_TO_TRY = [
    # The real keyword analysis page (verified by user screenshot)
    "https://creator.douyin.com/creator-micro/creator-count/arithmetic-index/analysis?source=creator&keyword=%E5%8E%9F%E7%A5%9E&appName=aweme",
]


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fh = OUT.open("w", encoding="utf-8")
    n = {"i": 0}

    def on_resp(resp):
        u = resp.url
        # 巨量算数 has moved to creator.douyin.com — capture both old and new hosts
        if not any(h in u for h in ["creator.douyin.com",
                                     "trendinsight.oceanengine.com",
                                     "oceanengine.com"]):
            return
        if any(s in u for s in ["/static/", "/assets/", ".css", ".js", ".png", ".svg",
                                 ".gif", ".woff", ".webp", ".ico", "/monitor",
                                 "/security", "mssdk", "mcs.snssdk", "mcs.zijieapi"]):
            return
        try:
            ct = resp.headers.get("content-type", "")
            body = ""
            if "json" in ct.lower() or "text" in ct.lower():
                try:
                    body = resp.text()[:2000]
                except Exception:
                    pass
            fh.write(json.dumps({
                "i": n["i"],
                "page_url_when_seen": "(see context)",
                "status": resp.status,
                "method": resp.request.method,
                "url": u,
                "ct": ct,
                "body": body,
            }, ensure_ascii=False) + "\n")
            fh.flush()
            n["i"] += 1
        except Exception as e:
            print(f"capture err: {e}", file=sys.stderr)

    with chromium_context(storage_state=AUTH, headless=False) as (_, ctx, page):
        page.on("response", on_resp)
        for url in URLS_TO_TRY:
            print(f"--- navigating to {url}", flush=True)
            try:
                page.goto(url, wait_until="networkidle", timeout=45_000)
            except Exception as e:
                print(f"   goto warn: {e}", file=sys.stderr)
            # Try to dismiss any popup that might block the page
            for sel in ['button:has-text("我知道了")', 'button:has-text("关闭")',
                        'button:has-text("跳过")', '.modal-close', '[aria-label="Close"]',
                        '.ant-modal-close']:
                try:
                    btn = page.query_selector(sel)
                    if btn:
                        btn.click()
                        print(f"   dismissed popup via {sel!r}", flush=True)
                        page.wait_for_timeout(500)
                except Exception:
                    pass
            page.wait_for_timeout(15000)  # Wait longer for chart data to load
            print(f"   page URL now: {page.url}", flush=True)

        # Try interactive search: find search input, type keyword, press Enter
        print("--- attempting interactive keyword search via search input", flush=True)
        try:
            page.goto("https://trendinsight.oceanengine.com/arithmetic-home",
                      wait_until="networkidle", timeout=45_000)
            page.wait_for_timeout(2000)
            # Try common selectors for the search input
            for selector in ['input[placeholder*="搜索"]', 'input[placeholder*="关键词"]',
                             'input[type="search"]', 'input.search-input',
                             '.search-input input', '[class*="search"] input']:
                try:
                    el = page.query_selector(selector)
                    if el:
                        print(f"   found search input via {selector!r}", flush=True)
                        el.fill("原神")
                        page.wait_for_timeout(500)
                        page.keyboard.press("Enter")
                        print("   typed and pressed Enter", flush=True)
                        page.wait_for_timeout(8000)
                        print(f"   page URL after search: {page.url}", flush=True)
                        break
                except Exception as e:
                    print(f"   selector {selector!r} failed: {e}", file=sys.stderr)
        except Exception as e:
            print(f"   interactive search failed: {e}", file=sys.stderr)

        # Save state in case session refreshed
        try:
            ctx.storage_state(path=str(AUTH))
            print("saved storage_state", flush=True)
        except Exception:
            pass
    fh.close()
    print(f"wrote {n['i']} oceanengine XHRs to {OUT}", flush=True)


if __name__ == "__main__":
    main()
