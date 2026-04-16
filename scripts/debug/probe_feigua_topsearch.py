"""Dump the full /V1/Member/TopSearch response for keyword."""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote

from scripts.common.browser import chromium_persistent_context

PROFILE = Path(".auth/profile_feigua_v2")
OUT = Path("output/_feigua_topsearch.json")
KEYWORD = "原神"


def main():
    with chromium_persistent_context(PROFILE, headless=True, stealth=False,
                                     prefer_real_chrome=False) as (_, ctx, page):
        page.goto("https://bz.feigua.cn/member/", timeout=30_000, wait_until="load")
        page.wait_for_timeout(2_000)
        url = f"https://bz.feigua.cn/V1/Member/TopSearch?keyword={quote(KEYWORD)}"
        r = page.request.get(url, headers={"referer": "https://bz.feigua.cn/member/"})
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(r.text(), encoding="utf-8")
        print(f"status={r.status} wrote {OUT} ({len(r.text())} bytes)")


if __name__ == "__main__":
    main()
