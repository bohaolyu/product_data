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


@contextmanager
def chromium_context(storage_state: Optional[str | Path] = None,
                     headless: bool = True) -> Iterator:
    """Yield a Playwright (browser, context, page) tuple; cleans up on exit."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        ctx_kwargs = {}
        if storage_state is not None:
            ctx_kwargs["storage_state"] = str(storage_state)
        ctx = browser.new_context(**ctx_kwargs)
        page = ctx.new_page()
        try:
            yield browser, ctx, page
        finally:
            ctx.close()
            browser.close()
