"""Hook JSON.parse on the page before it loads — capture every JSON payload
the page parses, including decrypted API responses. We then filter for the
keyword-trend data structure.
"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote

from scripts.common.browser import chromium_context

AUTH = Path(".auth/douyin.json")
HOOK_JS = r"""
(() => {
  const orig = JSON.parse;
  window.__captured_parses = [];
  JSON.parse = function(s, ...rest) {
    const r = orig.call(this, s, ...rest);
    try {
      // Only keep parses likely to be data (large enough)
      if (typeof s === 'string' && s.length > 200) {
        window.__captured_parses.push({
          src_len: s.length,
          src_head: s.slice(0, 80),
          parsed: r,
        });
        // Cap memory
        if (window.__captured_parses.length > 500) {
          window.__captured_parses.shift();
        }
      }
    } catch (e) {}
    return r;
  };
})();
"""


def main():
    keyword = "原神"
    url = (f"https://creator.douyin.com/creator-micro/creator-count/"
           f"arithmetic-index/analysis?source=creator&keyword={quote(keyword)}"
           f"&appName=aweme")

    with chromium_context(storage_state=AUTH, headless=False) as (_, ctx, page):
        page.add_init_script(HOOK_JS)
        page.goto(url, timeout=60_000)
        page.wait_for_timeout(3000)
        for sel in ['button:has-text("我知道了")', 'button:has-text("跳过")',
                    'button:has-text("关闭")', '.ant-modal-close']:
            try:
                btn = page.query_selector(sel)
                if btn:
                    btn.click(); page.wait_for_timeout(500)
            except Exception:
                pass

        print("waiting 25s for chart to render & all decrypts to happen...",
              flush=True)
        page.wait_for_timeout(25_000)

        all_parses = page.evaluate("window.__captured_parses || []")
        print(f"captured {len(all_parses)} JSON.parse calls", flush=True)

        # Save all parses (truncated) for offline inspection
        out = Path("output/_douyin_jsonparses.jsonl")
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8") as fh:
            for i, item in enumerate(all_parses):
                fh.write(json.dumps({
                    "i": i, "src_head": item.get("src_head"),
                    "parsed_preview": str(item.get("parsed"))[:1200],
                }, ensure_ascii=False) + "\n")
        print(f"wrote to {out}", flush=True)

        # Look for likely trend data: list of numbers / dict with date+value
        candidates = []
        for i, item in enumerate(all_parses):
            p = item.get("parsed")
            s_repr = str(p)
            if any(k in s_repr for k in ["search_index", "indexValue", "hot_value",
                                          "value_list", "score", "trend",
                                          "date_list", "indexes", "searchIdx"]):
                candidates.append((i, str(p)[:600]))
        print(f"\n{len(candidates)} candidates with trend-like keys:")
        for i, s in candidates[:10]:
            print(f"  [{i}] {s}")
        try:
            ctx.storage_state(path=str(AUTH))
        except Exception:
            pass


if __name__ == "__main__":
    main()
