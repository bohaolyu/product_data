"""Login to 飞瓜 B 站版 (bz.feigua.cn).

Uses a persistent Chromium profile so the device fingerprint is stable
(飞瓜 may do anti-automation checks on fresh Playwright sessions).
Detection: wait for any XHR returning substantial data on the feigua domain
that fires only after login.
"""
from pathlib import Path
from scripts.common.login_helper import wait_until_logged_in

AUTH_PATH = Path(".auth/feigua.json")
USER_DATA_DIR = Path(".auth/profile_feigua_v2")
URL = "https://bz.feigua.cn/"


def main():
    return wait_until_logged_in(
        site="飞瓜B站",
        target_url=URL,
        auth_path=AUTH_PATH,
        # Post-login lands under /member/* (observed in user screenshot URL:
        # bz.feigua.cn/member/.../Content/GameDetail?GameId=...).
        login_url_fragments=("/Account/Login", "/Register", "/Login"),
        require_url_fragment="/member",
        persistent_user_data_dir=USER_DATA_DIR,
        # Feigua's SPA renders blank when we use real Chrome (channel="chrome")
        # — site has some detection that fires on real Chrome + Playwright.
        # Plain bundled Chromium works fine. Also skip stealth spoof which
        # breaks WebGL rendering on this SPA.
        stealth=False,
        prefer_real_chrome=False,
    )


if __name__ == "__main__":
    ok = main()
    raise SystemExit(0 if ok else 1)
