"""Login to 点点数据 (app.diandian.com). Saves storage_state to .auth/diandian.json.

点点 supports account/password + WeChat scan. We open the login URL and let
the user authenticate inside the Playwright window; detection watches for a
data XHR under `/app/cn/` returning real data (strongest signal of an active
session).
"""
from pathlib import Path
from scripts.common.login_helper import wait_until_logged_in

AUTH_PATH = Path(".auth/diandian.json")
# 点点的登录入口。登录后会跳到 /app 或 /dashboard
URL = "https://app.diandian.com/"


def main():
    return wait_until_logged_in(
        site="点点数据",
        target_url=URL,
        auth_path=AUTH_PATH,
        # While on these URLs we're still in the login flow.
        login_url_fragments=("/login", "/auth", "/signin", "passport"),
        # Post-login the URL is just `https://app.diandian.com/` (no path),
        # so don't require a positive path fragment — cookie detection is
        # sufficient. The negative fragments above still exclude pre-login.
        require_url_fragment=None,
        # `token` is set on .diandian.com only after real auth.
        auth_cookie_names=("token", "auth_token", "session", "user_id",
                           "sid", "SESSION"),
        auth_cookie_domain_substr="diandian.com",
    )


if __name__ == "__main__":
    ok = main()
    raise SystemExit(0 if ok else 1)
