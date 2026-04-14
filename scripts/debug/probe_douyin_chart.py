"""Extract 抖音 keyword trend data directly from the rendered ECharts instance.

Avoids reverse-engineering the API encryption — the page already decrypts and
renders the data into ECharts client-side. We just `page.evaluate` to find the
chart instance and call `getOption()` to read the series data.
"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote

from scripts.common.browser import chromium_context

AUTH = Path(".auth/douyin.json")


def main():
    keyword = "原神"
    url = (f"https://creator.douyin.com/creator-micro/creator-count/"
           f"arithmetic-index/analysis?source=creator&keyword={quote(keyword)}"
           f"&appName=aweme")

    with chromium_context(storage_state=AUTH, headless=False) as (_, ctx, page):
        page.goto(url, timeout=60_000)
        # Try to dismiss popup
        page.wait_for_timeout(3000)
        for sel in ['button:has-text("我知道了")', 'button:has-text("跳过")',
                    'button:has-text("关闭")', '.ant-modal-close']:
            try:
                btn = page.query_selector(sel)
                if btn:
                    btn.click()
                    print(f"closed popup via {sel!r}", flush=True)
                    page.wait_for_timeout(500)
            except Exception:
                pass

        print("waiting 25s for chart to render...", flush=True)
        page.wait_for_timeout(25_000)

        # Probe for ECharts instances
        result = page.evaluate(r"""
            () => {
              // Find all DOM elements that have an attached echarts instance.
              const out = {echarts_lib: typeof echarts, instances: []};
              if (typeof echarts === 'undefined') return out;
              const all = document.querySelectorAll('div, canvas');
              for (const el of all) {
                try {
                  const inst = echarts.getInstanceByDom(el);
                  if (inst) {
                    const opt = inst.getOption();
                    out.instances.push({
                      tag: el.tagName,
                      cls: el.className,
                      width: el.offsetWidth,
                      height: el.offsetHeight,
                      // Sample the raw option safely
                      xAxisData: (opt.xAxis && opt.xAxis[0] && opt.xAxis[0].data) || null,
                      seriesNames: (opt.series || []).map(s => s.name),
                      seriesData: (opt.series || []).map(s => ({
                        name: s.name,
                        type: s.type,
                        dataLen: s.data ? s.data.length : 0,
                        dataSample: s.data ? s.data.slice(0, 5) : null,
                      })),
                    });
                  }
                } catch (e) {}
              }
              return out;
            }
        """)
        print("--- ECharts probe result ---", flush=True)
        print(json.dumps(result, ensure_ascii=False, indent=2,
                         default=str)[:6000], flush=True)

        # Save state for re-use
        try:
            ctx.storage_state(path=str(AUTH))
        except Exception:
            pass


if __name__ == "__main__":
    main()
