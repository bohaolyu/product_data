"""Login to 巨量算数 (抖音指数). Saves storage_state to .auth/douyin.json.

Flow:
  1. Open https://trendinsight.oceanengine.com/arithmetic-home
  2. If the account is already signed into creator.douyin.com in this
     Playwright session, the SPA auto-redirects to
     creator.douyin.com/creator-micro/creator-count/
  3. Otherwise user must scan-login inside the opened Playwright window
     (not their regular Chrome — Playwright spawns an isolated browser).
     After scan, the SPA redirects through creator.douyin.com/creator-micro/*.
  4. Detection: URL contains `/creator-micro/` (authenticated landing)
     OR a POST to the passport SSO that returns has_login:true.

The saved state works for both trendinsight.oceanengine.com data XHRs and
creator.douyin.com (cookies are on shared bytedance/oceanengine domains).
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
        # `/creator-micro/home` is only reached AFTER a successful scan login
        # (distinct from `/creator-micro/creator-count/` which is where the
        # auto-redirect lands for anonymous sessions too).
        require_url_fragment="/creator-micro/home",
        login_url_fragments=("passport/web/", "/login",
                             "sso.oceanengine.com/passport"),
    )


if __name__ == "__main__":
    ok = main()
    raise SystemExit(0 if ok else 1)
