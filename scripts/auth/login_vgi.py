"""Login to VGI. Saves Playwright storage_state to .auth/vgi.json.

No interactive input — auto-detects login completion by URL polling AND
cookie polling. Just complete the login in the popped-up Chromium window.
"""
from pathlib import Path
from scripts.common.login_helper import wait_until_logged_in

AUTH_PATH = Path(".auth/vgi.json")
URL = "https://app.sensortower.com/users/sign_in?return_to=%2Fvgi"


def main():
    return wait_until_logged_in(
        site="VGI",
        target_url=URL,
        auth_path=AUTH_PATH,
        login_url_fragments=("/sign_in", "/signin", "/sign-in", "/users/auth", "/users/password"),
        require_url_fragment="/vgi",
        # Sensor Tower's session cookie. Polled in addition to URL because
        # OAuth redirects sometimes happen in popups and the main tab's URL
        # never updates.
        auth_cookie_names=("_sensor_tower_session", "remember_user_token"),
        auth_cookie_domain_substr="sensortower.com",
    )


if __name__ == "__main__":
    ok = main()
    raise SystemExit(0 if ok else 1)
