"""Sniff all XHR responses on a page (Playwright). Dumps URL + response body
preview to a JSONL file for offline inspection.

Usage:
    python -m scripts.debug.sniff_xhr <site> <url> [<storage_state>] [<out_file>]

Examples:
    python -m scripts.debug.sniff_xhr baidu \
        "https://index.baidu.com/v2/main/index.html#/trend/原神?words=原神" \
        .auth/baidu.json output/_xhr_baidu.jsonl

    python -m scripts.debug.sniff_xhr douyin \
        "https://trendinsight.oceanengine.com/arithmetic-keyword?keyword=原神" \
        .auth/douyin.json output/_xhr_douyin.jsonl

The script:
  1. Opens a headed Chromium with given storage_state (logged-in)
  2. Navigates to URL, waits for networkidle
  3. Captures every XHR response — URL, status, content-type, body preview (first 4KB)
  4. Writes each response as one JSON line to <out_file>
  5. Waits ~30s extra for late XHRs, then exits
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from scripts.common.browser import chromium_context


def main(argv):
    if len(argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    site = argv[1]
    url = argv[2]
    storage_state = argv[3] if len(argv) > 3 else None
    out_path = Path(argv[4] if len(argv) > 4 else f"output/_xhr_{site}.jsonl")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    fh = out_path.open("w", encoding="utf-8")
    count = {"n": 0}

    def on_response(resp):
        try:
            url_ = resp.url
            ct = resp.headers.get("content-type", "")
            body_preview = ""
            if "json" in ct or "text" in ct:
                try:
                    body_preview = resp.text()[:4096]
                except Exception:
                    body_preview = "<could not read body>"
            rec = {
                "n": count["n"],
                "status": resp.status,
                "method": resp.request.method,
                "url": url_,
                "content_type": ct,
                "body_preview": body_preview,
            }
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush()
            count["n"] += 1
            if count["n"] % 10 == 0:
                print(f"[{site}] captured {count['n']} responses", flush=True)
        except Exception as e:
            print(f"[{site}] capture error: {e}", file=sys.stderr)

    with chromium_context(storage_state=storage_state, headless=False) as (_, ctx, page):
        page.on("response", on_response)
        print(f"[{site}] navigating to {url}", flush=True)
        try:
            page.goto(url, wait_until="networkidle", timeout=60_000)
        except Exception as e:
            print(f"[{site}] goto warning: {e}", file=sys.stderr)
        print(f"[{site}] page loaded; waiting 60s for late XHRs (and any "
              f"manual login you do now)...", flush=True)
        time.sleep(60)
        # Always save storage_state back so any manual login during the sniff
        # window is preserved — the user shouldn't have to re-login twice.
        if storage_state:
            try:
                ctx.storage_state(path=str(storage_state))
                print(f"[{site}] storage_state refreshed at {storage_state}",
                      flush=True)
            except Exception as e:
                print(f"[{site}] could not save storage_state: {e}",
                      file=sys.stderr)
        print(f"[{site}] done. {count['n']} responses written to {out_path}",
              flush=True)
    fh.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
