"""Live probe: capture all XHR/fetch calls from douyin index page for a keyword.

Writes to output/_douyin_probe.jsonl. Helpful when the SPA endpoint pattern
changes ("arithmetic" + "trend" no longer matches).
"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote

from scripts.common.browser import chromium_context

AUTH = Path(".auth/douyin.json")
OUT = Path("output/_douyin_probe2.jsonl")
KEYWORD = "原神"


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fh = OUT.open("w", encoding="utf-8")
    n = {"i": 0}
    seen = set()

    def on_resp(resp):
        u = resp.url
        if any(s in u for s in (".css", ".js?", ".js\"", ".png", ".svg",
                                ".woff", ".webp", ".gif", ".ico", "/fonts/",
                                "/log/", "/csstrack", "monitor", "tracker",
                                "stats", ".otf", "_track")):
            return
        if u in seen:
            return
        seen.add(u)
        try:
            ct = resp.headers.get("content-type", "")
            body = ""
            if "json" in ct.lower() or "text" in ct.lower():
                try:
                    body = resp.text()[:1500]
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
        try:
            # As of 2026-04, 抖音指数 has moved to creator.douyin.com.
            page.goto(f"https://creator.douyin.com/creator-micro/creator-count/arithmetic-index?keyword={quote(KEYWORD)}",
                      wait_until="networkidle", timeout=60_000)
        except Exception as e:
            print(f"goto warn: {e}")
        page.wait_for_timeout(8_000)
        print(f"final url: {page.url}")
        if "login" in page.url.lower() or "passport" in page.url:
            print("LOGIN REQUIRED")

    fh.close()
    print(f"wrote {n['i']} XHRs to {OUT}")


if __name__ == "__main__":
    main()
