"""Login to 巨量算数 (抖音指数). Saves storage_state to .auth/douyin.json.

No interactive input — auto-detects login by polling for the bytedance
session cookies that get set after QR-scan login.
"""
from pathlib import Path
from scripts.common.login_helper import wait_until_logged_in

AUTH_PATH = Path(".auth/douyin.json")
URL = "https://trendinsight.oceanengine.com/arithmetic-home"


def main():
    return wait_until_logged_in(
        site="抖音指数",
        target_url=URL,
        auth_path=AUTH_PATH,
        login_url_fragments=("passport", "/login", "sso"),
        require_url_fragment="oceanengine.com",
        # bytedance / oceanengine login cookies. sessionid / sid_guard /
        # sid_tt are the strong signals; passport_csrf_token is set even
        # before login, so don't rely on it.
        auth_cookie_names=("sessionid", "sessionid_ss", "sid_guard",
                           "sid_tt", "uid_tt", "ttwid"),
        auth_cookie_domain_substr="",  # any domain — bytedance uses many
    )


if __name__ == "__main__":
    ok = main()
    raise SystemExit(0 if ok else 1)
