"""Playwright helpers: storage_state presence checks + context factory.

Actual browser launching is done inline by each source; this module only
provides shared utilities so the sources don't duplicate boilerplate.
"""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional


def storage_state_exists(path: str | Path) -> bool:
    p = Path(path)
    return p.exists() and p.stat().st_size > 0


def require_state(path: str | Path, site: str, login_script: str) -> Path:
    if not storage_state_exists(path):
        raise FileNotFoundError(
            f"{site} login state missing at {path}. "
            f"Run: python scripts/auth/{login_script}"
        )
    return Path(path)


# Stealth init script — runs in every page before any site script.
# Strips the most common automation-detection signals so Google / Cloudflare etc.
# don't immediately flag the browser.
_STEALTH_INIT_JS = """
// Hide navigator.webdriver
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });

// Plausible plugin list (empty array gives us away)
Object.defineProperty(navigator, 'plugins', {
  get: () => [{name: 'Chrome PDF Plugin'}, {name: 'Chrome PDF Viewer'},
              {name: 'Native Client'}],
});

// Languages
Object.defineProperty(navigator, 'languages', {
  get: () => ['zh-CN', 'zh', 'en-US', 'en'],
});

// Permissions API: avoid the Notification.permission mismatch trap
const _origQuery = window.navigator.permissions && window.navigator.permissions.query;
if (_origQuery) {
  window.navigator.permissions.query = (p) =>
    p && p.name === 'notifications'
      ? Promise.resolve({ state: Notification.permission })
      : _origQuery(p);
}

// Pretend to have a chrome runtime
window.chrome = window.chrome || { runtime: {} };

// WebGL vendor / renderer (avoid SwiftShader fingerprint)
const _getParameter = WebGLRenderingContext.prototype.getParameter;
WebGLRenderingContext.prototype.getParameter = function(p) {
  if (p === 37445) return 'Intel Inc.';
  if (p === 37446) return 'Intel Iris OpenGL Engine';
  return _getParameter.apply(this, [p]);
};
"""


@contextmanager
def chromium_context(storage_state: Optional[str | Path] = None,
                     headless: bool = True,
                     stealth: bool = True,
                     prefer_real_chrome: bool = True) -> Iterator:
    """Yield (browser, context, page); cleans up on exit.

    `stealth=True` injects an init script that scrubs the most obvious
    automation-detection signals (navigator.webdriver, empty plugins list,
    SwiftShader WebGL renderer, etc.) so Google / Cloudflare don't reject the
    session immediately.

    `prefer_real_chrome=True` tries the locally-installed Google Chrome
    (channel="chrome"). Falls back to bundled Chromium if Chrome isn't found.
    Real Chrome has a believable real-world fingerprint that bundled Chromium
    does not.
    """
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        # Launch args that further reduce automation signal
        launch_kwargs: dict = {
            "headless": headless,
            "args": [
                "--disable-blink-features=AutomationControlled",
                "--no-default-browser-check",
                "--no-first-run",
                "--start-maximized",
            ],
        }

        browser = None
        if prefer_real_chrome:
            try:
                browser = p.chromium.launch(channel="chrome", **launch_kwargs)
            except Exception as e:
                print(f"[browser] real Chrome unavailable ({e}); falling back to Chromium",
                      flush=True)
        if browser is None:
            browser = p.chromium.launch(**launch_kwargs)

        ctx_kwargs: dict = {
            "viewport": {"width": 1366, "height": 900},
            "user_agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "locale": "zh-CN",
            "timezone_id": "Asia/Shanghai",
        }
        if storage_state is not None:
            ctx_kwargs["storage_state"] = str(storage_state)

        ctx = browser.new_context(**ctx_kwargs)
        if stealth:
            ctx.add_init_script(_STEALTH_INIT_JS)

        page = ctx.new_page()
        try:
            yield browser, ctx, page
        finally:
            try:
                ctx.close()
            except Exception:
                pass
            try:
                browser.close()
            except Exception:
                pass
