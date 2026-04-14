"""Login to 百度指数. Saves storage_state to .auth/baidu.json.

No interactive input — auto-detects login by polling for the BDUSS cookie
which baidu sets on successful login.
"""
from pathlib import Path
from scripts.common.login_helper import wait_until_logged_in

AUTH_PATH = Path(".auth/baidu.json")
# Login on the trend detail page (not the homepage) so the saved storage_state
# contains every cookie the trend XHR (`/api/SearchApi/index`) needs.
# Without this, the homepage save only includes BDUSS_BFESS which is not
# enough for the deeper detail SPA.
URL = "https://index.baidu.com/v2/main/index.html#/trend/%E5%8E%9F%E7%A5%9E?words=%E5%8E%9F%E7%A5%9E"


def main():
    return wait_until_logged_in(
        site="百度指数",
        target_url=URL,
        auth_path=AUTH_PATH,
        # Strongest signal: trend data XHR returns OK.
        # The trend page only fires this XHR when login is fully active.
        success_xhr_url_substr="/api/SearchApi/index?",
    )


if __name__ == "__main__":
    ok = main()
    raise SystemExit(0 if ok else 1)
