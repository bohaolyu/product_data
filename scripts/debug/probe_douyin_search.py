"""Interactive douyin 抖音指数 probe: type a keyword and submit, capture the
actual data XHRs (not just page-load metadata)."""
from __future__ import annotations

import json
from pathlib import Path

from scripts.common.browser import chromium_context

AUTH = Path(".auth/douyin.json")
OUT = Path("output/_douyin_search_probe.jsonl")
KEYWORD = "原神"

BASE_URL = "https://creator.douyin.com/creator-micro/creator-count/arithmetic-index"


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fh = OUT.open("w", encoding="utf-8")
    n = {"i": 0}
    seen = set()

    def on_resp(resp):
        u = resp.url
        if any(s in u for s in (".css", ".js?", ".png", ".svg", ".woff",
                                ".webp", ".gif", ".ico", "/fonts/", "/log/",
                                "monitor", "tracker", "stats", ".otf")):
            return
        if u in seen:
            return
        seen.add(u)
        try:
            ct = resp.headers.get("content-type", "")
            body = ""
            if "json" in ct.lower() or "text" in ct.lower():
                try:
                    body = resp.text()[:2000]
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
            page.goto(BASE_URL, wait_until="networkidle", timeout=60_000)
        except Exception as e:
            print(f"goto warn: {e}")
        page.wait_for_timeout(4_000)
        print(f"url after load: {page.url}")

        # Try to interact with the search input and submit the keyword.
        filled = False
        # Use JS to find & focus the search input, then use Playwright keyboard
        # (bypasses locator visibility quirks with semi-ui / byted wrappers).
        try:
            ok = page.evaluate("""() => {
                const inputs = Array.from(document.querySelectorAll('input'));
                const i = inputs.find(n => (n.placeholder||'').includes('关键词')
                                         || (n.placeholder||'').includes('输入'));
                if (!i) return false;
                i.focus();
                i.click();
                return true;
            }""")
            if ok:
                page.keyboard.type(KEYWORD, delay=80)
                page.wait_for_timeout(800)
                page.keyboard.press("Enter")
                print("    typed via page.keyboard")
                filled = True
        except Exception as e:
            print(f"    JS focus err: {e}")
        if not filled:
            print("    could not find search input; enumerating inputs...")
            try:
                inputs = page.evaluate("""() => Array.from(document.querySelectorAll('input')).slice(0,20).map(i => ({
                    type: i.type, placeholder: i.placeholder, className: i.className, visible: !!(i.offsetWidth||i.offsetHeight)
                }))""")
                for i in inputs:
                    print("      ", i)
            except Exception as e:
                print(f"      eval err: {e}")

        # Wait for data XHRs to fire after submit.
        page.wait_for_timeout(10_000)
        print(f"final url: {page.url}")

    fh.close()
    print(f"wrote {n['i']} XHRs to {OUT}")


if __name__ == "__main__":
    main()
