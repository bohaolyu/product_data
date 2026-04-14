"""Login to 百度指数. Saves storage_state to .auth/baidu.json.

No interactive input — auto-detects login by polling for the BDUSS cookie
which baidu sets on successful login.
"""
from pathlib import Path
from scripts.common.login_helper import wait_until_logged_in

AUTH_PATH = Path(".auth/baidu.json")
URL = "https://index.baidu.com/v2/index.html"


def main():
    return wait_until_logged_in(
        site="百度指数",
        target_url=URL,
        auth_path=AUTH_PATH,
        login_url_fragments=("passport", "/login"),
        require_url_fragment="baidu.com",
        # BDUSS is the universal baidu auth cookie; it only exists when logged in.
        auth_cookie_names=("BDUSS", "BDUSS_BFESS", "STOKEN", "PTOKEN"),
        auth_cookie_domain_substr="baidu.com",
    )


if __name__ == "__main__":
    ok = main()
    raise SystemExit(0 if ok else 1)
