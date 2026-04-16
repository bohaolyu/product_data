"""Live probe: capture all XHR/fetch calls from baidu index page for a keyword.

Writes filtered (non-tracking) URL+body samples to output/_baidu_probe.jsonl
so we can see whether SearchApi/index, ptbk, or a new endpoint is in play.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import quote

from scripts.common.browser import chromium_context

AUTH = Path(".auth/baidu.json")
import re as _re, sys as _sys
_kw_safe = _re.sub(r"[^\w]", "_", _sys.argv[1] if len(_sys.argv)>1 else "yuanshen")
OUT = Path(f"output/_baidu_probe_{_kw_safe}.jsonl")
import sys
KEYWORD = sys.argv[1] if len(sys.argv) > 1 else "原神"
DAYS = int(sys.argv[2]) if len(sys.argv) > 2 else 30


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fh = OUT.open("w", encoding="utf-8")
    n = {"i": 0}
    seen = set()

    def on_resp(resp):
        u = resp.url
        # Drop tracking + assets noise.
        if any(s in u for s in ("hm.baidu.com", "fclog", "ecmc.bdimg",
                                "dlswbr", "/heicha/", "ucsl/", "dep/", ".css",
                                ".js?", ".js\"", ".png", ".svg", ".woff",
                                ".webp", ".gif", ".ico", "/fonts/", "cas.baidu.com")):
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
        kw = quote(KEYWORD)
        url = (f"https://index.baidu.com/v2/main/index.html#/trend/"
               f"{kw}?words={kw}&days={DAYS}")
        try:
            page.goto(url, wait_until="networkidle", timeout=60_000)
        except Exception as e:
            print(f"goto warn: {e}")
        page.wait_for_timeout(5_000)
        print(f"final url: {page.url}")
        # If we landed on login, signal that.
        if "passport" in page.url or "/login" in page.url.lower():
            print("LOGIN REQUIRED")

    fh.close()
    print(f"wrote {n['i']} XHRs to {OUT}")


if __name__ == "__main__":
    main()
