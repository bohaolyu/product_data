"""Probe Feigua SPA to find the real search input selector + search XHR pattern.

Headless run with a logged-in profile. Dumps:
  1. DOM of all <input> + <header> elements on main page
  2. All XHRs fired during navigation to candidate "game list / search" routes
  3. Attempts to type keyword into each visible input + record any new XHRs
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from scripts.common.browser import chromium_persistent_context

PROFILE = Path(".auth/profile_feigua_v2")
OUT = Path("output/_feigua_probe.json")
KEYWORD = "原神"

CANDIDATE_ROUTES = [
    "https://bz.feigua.cn/member/",
    "https://bz.feigua.cn/member/#/ContentV2/gameList",
    "https://bz.feigua.cn/member/#/Content/gameList",
    "https://bz.feigua.cn/member/#/ContentV2/gameRank",
    "https://bz.feigua.cn/member/#/ContentV2/search",
    "https://bz.feigua.cn/member/#/ContentV2/gameSearch",
    "https://bz.feigua.cn/member/#/ContentV2/Home",
    "https://bz.feigua.cn/member/#/Home",
]


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    result = {"routes": [], "inputs_on_home": [], "xhrs_by_route": {},
              "search_type_attempts": []}
    xhr_buf: list[dict] = []

    def on_resp(resp):
        u = resp.url
        if "feigua.cn" not in u:
            return
        if re.search(r"\.(css|js|png|jpg|svg|woff|webp|gif|ico)", u):
            return
        try:
            ct = resp.headers.get("content-type", "")
            body = ""
            if "json" in ct.lower():
                try:
                    body = resp.text()[:1500]
                except Exception:
                    pass
            xhr_buf.append({"status": resp.status, "url": u, "ct": ct,
                            "body": body})
        except Exception:
            pass

    with chromium_persistent_context(PROFILE, headless=True, stealth=False,
                                     prefer_real_chrome=False) as (_, ctx, page):
        page.on("response", on_resp)

        for url in CANDIDATE_ROUTES:
            xhr_buf.clear()
            try:
                page.goto(url, timeout=30_000, wait_until="load")
            except Exception as e:
                result["routes"].append({"url": url, "error": str(e)})
                continue
            page.wait_for_timeout(4_000)
            final_url = page.url
            result["routes"].append({"url": url, "final_url": final_url,
                                     "kicked": "act=reload" in final_url})
            result["xhrs_by_route"][url] = list(xhr_buf)

        # On whatever route we ended up, dump all inputs.
        try:
            inputs = page.evaluate("""() => Array.from(document.querySelectorAll('input')).map(i => ({
                type: i.type,
                placeholder: i.placeholder || '',
                name: i.name || '',
                className: i.className || '',
                id: i.id || '',
                visible: !!(i.offsetWidth||i.offsetHeight||i.getClientRects().length),
                parent: i.parentElement ? (i.parentElement.tagName + '.' + (i.parentElement.className||'')).slice(0,100) : '',
            }))""")
            result["inputs_on_home"] = inputs or []
        except Exception as e:
            result["inputs_on_home_error"] = str(e)

        # Go back to member home and try typing into each visible input,
        # record new XHRs fired per attempt.
        try:
            page.goto("https://bz.feigua.cn/member/", timeout=30_000,
                      wait_until="load")
            page.wait_for_timeout(3_000)
        except Exception:
            pass

        for idx, inp in enumerate(result["inputs_on_home"]):
            if not inp.get("visible") or inp.get("type") in ("hidden",
                                                             "submit",
                                                             "checkbox"):
                continue
            sel = None
            if inp.get("id"):
                sel = f"#{inp['id']}"
            elif inp.get("className"):
                cls = ".".join(c for c in inp["className"].split() if c)
                if cls:
                    sel = f"input.{cls}"
            elif inp.get("placeholder"):
                sel = f"input[placeholder='{inp['placeholder']}']"
            if not sel:
                continue
            xhr_buf.clear()
            try:
                el = page.locator(sel).first
                if not el.count():
                    continue
                el.click(timeout=2_000)
                el.fill(KEYWORD, timeout=2_000)
                page.wait_for_timeout(500)
                el.press("Enter")
                page.wait_for_timeout(5_000)
                result["search_type_attempts"].append({
                    "selector": sel, "input_meta": inp,
                    "final_url": page.url,
                    "xhrs": [x for x in xhr_buf if "json" in x.get("ct", "").lower()][:20],
                })
            except Exception as e:
                result["search_type_attempts"].append({
                    "selector": sel, "error": str(e)})

    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
