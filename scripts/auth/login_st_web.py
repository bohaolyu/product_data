"""Login to Sensor Tower web app (different account from VGI).

Saves storage_state to .auth/st_web.json. Used by the ST web XHR fallback
when API quota is exhausted.
"""
from pathlib import Path
from scripts.common.login_helper import wait_until_logged_in

AUTH_PATH = Path(".auth/st_web.json")
# Persistent profile dir — Chromium reuses fingerprint + cookies across runs
# so ST's "new device" verification only fires once.
USER_DATA_DIR = Path(".auth/profile_st_web")
# Genshin Impact iOS US overview page — only loads with a logged-in account
# that has mobile data subscription.
URL = ("https://app.sensortower.com/users/sign_in"
       "?return_to=%2Fios%2FUS%2Fmihoyo-co-ltd%2Fapp%2Fgenshin-impact%2F1517783697%2Foverview")


def main():
    return wait_until_logged_in(
        site="ST-Web",
        target_url=URL,
        auth_path=AUTH_PATH,
        # Require BOTH:
        #   1. URL no longer on the sign_in page (login redirected back to /overview)
        #   2. An internal data XHR succeeded (proves the session works for data,
        #      not just for the login page itself).
        login_url_fragments=("/sign_in", "/signin", "/sign-in", "/users/auth",
                             "/users/new-device"),
        require_url_fragment="/overview",
        success_xhr_url_substr="/api/internal",
        persistent_user_data_dir=USER_DATA_DIR,
    )


if __name__ == "__main__":
    ok = main()
    raise SystemExit(0 if ok else 1)
