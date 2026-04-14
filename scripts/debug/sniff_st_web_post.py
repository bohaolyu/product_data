"""Capture the POST request body of /api/apps/timeseries/apps so we can
replay the call with our own params from the headless fetcher.
"""
from __future__ import annotations

import json
from pathlib import Path

from scripts.common.browser import chromium_persistent_context

PROFILE = Path(".auth/profile_st_web")
APP_ID = "1517783697"
UNIFIED_ID = "5f3b76921392d052ebf0d0ca"
COUNTRY = "US"


def main():
    captured = {"req": None, "resp": None, "headers": None}

    def on_req(req):
        if "/api/apps/timeseries/apps" in req.url:
            try:
                captured["req"] = req.post_data
                captured["headers"] = dict(req.headers)
            except Exception:
                pass

    def on_resp(resp):
        if "/api/apps/timeseries/apps" in resp.url and resp.ok:
            try:
                captured["resp"] = resp.json()
            except Exception:
                pass

    with chromium_persistent_context(PROFILE, headless=False) as (_, ctx, page):
        page.on("request", on_req)
        page.on("response", on_resp)
        # Navigate to overview, then click DAU link
        page.goto(f"https://app.sensortower.com/overview/{UNIFIED_ID}/{APP_ID}?country={COUNTRY}",
                  timeout=45_000)
        page.wait_for_timeout(5000)
        try:
            el = page.query_selector('a:has-text("DAU")')
            if el:
                el.click()
                page.wait_for_timeout(12_000)
        except Exception as e:
            print(f"click warn: {e}")

    out = Path("output/_st_timeseries_debug.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fh:
        json.dump({"request_body": captured["req"],
                   "request_headers": captured["headers"],
                   "response_sample": str(captured["resp"])[:5000] if captured["resp"] else None},
                  fh, ensure_ascii=False, indent=2)
    print(f"wrote to {out}")
    print("---REQUEST BODY---")
    print(captured["req"])


if __name__ == "__main__":
    main()
