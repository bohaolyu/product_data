"""Shared helper: wait until the user finishes login by polling page state.

Used by scripts/auth/login_*.py so they don't require interactive `input()` —
they keep the headful browser open and poll several signals (URL, cookies,
optional DOM selector) until login is detected, then save storage_state
and exit.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

from scripts.common.browser import chromium_context, chromium_persistent_context


def wait_until_logged_in(
    *,
    site: str,
    target_url: str,
    auth_path: str | Path,
    login_url_fragments: tuple[str, ...] = (),
    require_url_fragment: str | None = None,
    auth_cookie_names: tuple[str, ...] = (),
    auth_cookie_domain_substr: str | None = None,
    success_xhr_url_substr: str | None = None,
    success_xhr_response_contains: str | None = None,
    timeout_seconds: int = 600,
    poll_interval: float = 1.5,
    settle_seconds: float = 3.0,
    persistent_user_data_dir: str | Path | None = None,
    stealth: bool = True,
    prefer_real_chrome: bool = True,
) -> bool:
    """Open a headful browser, poll until user logs in, save storage_state.

    Detection priority (strongest first — only one needs to fire):
      1. **success_xhr_url_substr** — when an XHR whose URL contains this
         substring responds with status 200 and a non-empty body. This is
         the strongest signal: it means the data API actually accepted the
         session. Use it whenever you know the site's data endpoint.
      2. **auth_cookie_names** — a cookie with one of these names exists
         (and matches optional `auth_cookie_domain_substr`). Less reliable;
         some sites set "session" cookies pre-login.
      3. **URL match** — URL contains `require_url_fragment` and none of
         `login_url_fragments`. Weakest; many sites overlay login on the
         same URL without redirecting.

    Returns True on success, False on timeout.
    """
    auth_path = Path(auth_path)
    auth_path.parent.mkdir(parents=True, exist_ok=True)

    xhr_seen: dict[str, bool] = {"hit": False}

    def _on_resp(resp):
        if not success_xhr_url_substr:
            return
        try:
            if success_xhr_url_substr not in resp.url or not resp.ok:
                return
            body = resp.body() or b""
            if len(body) <= 50:
                return
            if success_xhr_response_contains:
                try:
                    txt = body.decode("utf-8", errors="replace")
                except Exception:
                    return
                if success_xhr_response_contains not in txt:
                    return
            xhr_seen["hit"] = True
        except Exception:
            pass

    cm = (chromium_persistent_context(persistent_user_data_dir, headless=False,
                                      stealth=stealth,
                                      prefer_real_chrome=prefer_real_chrome)
          if persistent_user_data_dir
          else chromium_context(headless=False, stealth=stealth,
                                prefer_real_chrome=prefer_real_chrome))
    with cm as (_browser, ctx, page):
        if success_xhr_url_substr:
            page.on("response", _on_resp)
        page.goto(target_url, timeout=60_000)
        print(f"[{site}] 浏览器已打开 {target_url}", flush=True)
        print(f"[{site}] 请在浏览器中完成登录(包括 OAuth / 扫码 / MFA)。",
              flush=True)
        print(f"[{site}] 检测到登录后会自动保存,无需关闭浏览器。最长等待 "
              f"{timeout_seconds}s。", flush=True)
        print(f"[{site}] 检测信号: URL={'+'.join(login_url_fragments) or '(none)'}->"
              f"{require_url_fragment or '(any)'}, "
              f"cookies={list(auth_cookie_names) or '(none)'}",
              flush=True)

        deadline = time.monotonic() + timeout_seconds
        last_url = ""
        last_cookie_count = -1
        while time.monotonic() < deadline:
            # signal 1: URL
            try:
                url = page.url or ""
            except Exception:
                url = ""
            if url != last_url:
                print(f"[{site}] 当前页面: {url}", flush=True)
                last_url = url
            url_ok = (
                url
                and login_url_fragments
                and not any(frag in url for frag in login_url_fragments)
                and (require_url_fragment is None or require_url_fragment in url)
            )

            # signal 2: cookies (more robust — works even when navigation
            # happens in a popup the script doesn't follow)
            cookies_ok = False
            try:
                cookies = ctx.cookies()
            except Exception:
                cookies = []
            if len(cookies) != last_cookie_count:
                last_cookie_count = len(cookies)
                if cookies:
                    print(f"[{site}] cookie 数量: {len(cookies)}", flush=True)
            if auth_cookie_names:
                for c in cookies:
                    if c.get("name") not in auth_cookie_names:
                        continue
                    if auth_cookie_domain_substr and \
                       auth_cookie_domain_substr not in (c.get("domain") or ""):
                        continue
                    if c.get("value"):
                        cookies_ok = True
                        print(f"[{site}] 检测到登录 cookie: {c.get('name')} "
                              f"@ {c.get('domain')}", flush=True)
                        break

            # Decision: when multiple signals are configured, require ALL the
            # configured ones (AND). When only one is configured, use it alone.
            # This avoids false positives where some early/anonymous XHR matches
            # before the real login completes.
            checks = []
            if success_xhr_url_substr is not None:
                checks.append(xhr_seen["hit"])
            if auth_cookie_names:
                checks.append(cookies_ok)
            if require_url_fragment is not None or login_url_fragments:
                checks.append(url_ok)
            logged_in = bool(checks) and all(checks)

            if logged_in:
                print(f"[{site}] 检测到登录态,等待 {settle_seconds}s 让 cookie 落定...",
                      flush=True)
                time.sleep(settle_seconds)
                ctx.storage_state(path=str(auth_path))
                print(f"[{site}] 登录态已保存到 {auth_path}", flush=True)
                return True
            time.sleep(poll_interval)

        print(f"[{site}] 超时未检测到登录(>{timeout_seconds}s),未保存。",
              file=sys.stderr, flush=True)
        return False
