"""Sniff 飞瓜 B 站版 XHRs for a game detail page.

Flow:
  1. Open logged-in profile
  2. Navigate to game search with "原神"
  3. Find game id from search response or DOM
  4. Navigate to GameDetail page
  5. Dump all XHR URLs + response bodies for offline analysis
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from urllib.parse import quote

from scripts.common.browser import chromium_persistent_context

PROFILE = Path(".auth/profile_feigua_v2")
OUT = Path("output/_xhr_feigua.jsonl")
KEYWORD = "原神"

# URLs to probe in order — start broad, then try specific pages.
URLS_TO_TRY = [
    # Genshin Impact game detail page (baseId verified by user)
    "https://bz.feigua.cn/member/#/ContentV2/gameDetail?baseId=103496",
]


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fh = OUT.open("w", encoding="utf-8")
    n = {"i": 0}

    def on_resp(resp):
        u = resp.url
        if "feigua.cn" not in u:
            return
        if any(s in u for s in ["/static/", ".css", ".js", ".png", ".svg",
                                 ".gif", ".woff", ".webp", ".ico", "/fonts/"]):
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

    with chromium_persistent_context(PROFILE, headless=False, stealth=False,
                                     prefer_real_chrome=False) as (_, ctx, page):
        page.on("response", on_resp)
        for url in URLS_TO_TRY:
            print(f"--- navigating: {url}", flush=True)
            try:
                page.goto(url, timeout=45_000, wait_until="load")
            except Exception as e:
                print(f"   goto warn: {e}", file=sys.stderr)
            # If feigua kicked the session, we land on root with reload msg.
            # Wait up to 3 minutes for user to re-login, then re-navigate.
            for poll in range(60):
                page.wait_for_timeout(3_000)
                cur = page.url
                if "act=reload" in cur or cur.rstrip("/") == "https://bz.feigua.cn":
                    if poll == 0:
                        print(f"   [WAIT] session kicked or login wall - please re-login "
                              f"in the popup window. Will retry every 3s for 3 min.",
                              flush=True)
                    continue
                if "/member" in cur:
                    print(f"   [OK] logged in, current URL: {cur}", flush=True)
                    if "ContentV2/gameDetail" not in cur:
                        # We landed on member home; navigate to the actual target
                        try:
                            page.goto(url, timeout=45_000, wait_until="load")
                            page.wait_for_timeout(8_000)
                        except Exception as e:
                            print(f"   re-navigate warn: {e}", file=sys.stderr)
                    break
            else:
                print(f"   timed out waiting for login", file=sys.stderr)
            page.wait_for_timeout(10_000)
            print(f"   final url: {page.url}", flush=True)

        # Save state (cookies refresh)
        try:
            state = ctx.storage_state()
            Path(".auth/feigua.json").write_text(
                json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    fh.close()
    print(f"wrote {n['i']} feigua XHRs to {OUT}", flush=True)


if __name__ == "__main__":
    main()
