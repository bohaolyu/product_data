"""Probe plan A: monkey-patch JSON.parse in the SPA to capture decrypted
objects post-decryption. The SPA's decrypt path eventually calls
`JSON.parse(plaintext)`; we hook that and save every parsed object whose
shape looks like trend data."""
from __future__ import annotations

import json
from pathlib import Path
from scripts.common.browser import chromium_context

AUTH = Path(".auth/douyin.json")
OUT = Path("output/_douyin_parses.json")
KEYWORD = "原神"

# Install BEFORE any page script runs. Captures every JSON.parse result
# whose serialized form mentions trend-ish keywords.
INIT_SCRIPT = r"""
(() => {
  const _parse = JSON.parse;
  window.__captured__ = [];
  JSON.parse = function(...args) {
    const r = _parse.apply(this, args);
    try {
      if (r && typeof r === 'object') {
        const s = (typeof args[0] === 'string') ? args[0] : '';
        // Only stash parses where input was sizable (to skip small config parses).
        if (s.length > 200) {
          window.__captured__.push({
            size: s.length,
            obj: r,
          });
          if (window.__captured__.length > 200) window.__captured__.shift();
        }
      }
    } catch (e) {}
    return r;
  };
})();
"""


def main():
    with chromium_context(storage_state=AUTH, headless=True) as (_, ctx, page):
        ctx.add_init_script(INIT_SCRIPT)
        page.goto("https://creator.douyin.com/creator-micro/creator-count/arithmetic-index",
                  wait_until="networkidle", timeout=60_000)
        page.wait_for_timeout(3_000)
        page.evaluate("""() => {
            const i = Array.from(document.querySelectorAll('input'))
                .find(n => (n.placeholder||'').includes('关键词'));
            if (i) { i.focus(); i.click(); }
        }""")
        page.keyboard.type(KEYWORD, delay=60)
        page.wait_for_timeout(500)
        page.keyboard.press("Enter")
        page.wait_for_timeout(12_000)

        captured = page.evaluate("window.__captured__ || []") or []
        print(f"captured {len(captured)} JSON.parse results")

        # Save everything for offline inspection.
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(captured, ensure_ascii=False, indent=2),
                       encoding="utf-8")
        print(f"wrote {OUT}")

        # Quick summary: which parses look like trend data?
        for i, rec in enumerate(captured):
            obj = rec.get("obj")
            if not isinstance(obj, dict):
                continue
            s = json.dumps(obj, ensure_ascii=False)
            if KEYWORD in s and ("trend" in s.lower() or "datetime" in s.lower()
                                 or "value" in s.lower()):
                print(f"\n=== candidate #{i} (input size={rec['size']}) ===")
                # Show top-level keys and a small preview
                print(f"keys: {list(obj.keys())[:10]}")
                print(f"preview: {s[:400]}")


if __name__ == "__main__":
    main()
