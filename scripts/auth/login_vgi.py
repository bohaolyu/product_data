"""Interactive login to VGI. Saves Playwright storage_state to .auth/vgi.json."""
from pathlib import Path
from scripts.common.browser import chromium_context

AUTH_PATH = Path(".auth/vgi.json")
URL = "https://app.sensortower.com/vgi"

def main():
    AUTH_PATH.parent.mkdir(parents=True, exist_ok=True)
    with chromium_context(headless=False) as (browser, ctx, page):
        page.goto(URL, wait_until="networkidle", timeout=60_000)
        print(f"[VGI] 浏览器已打开 {URL}")
        print("[VGI] 请完成登录(含 MFA 等),看到已登录的主界面后,回到这里按回车保存登录态。")
        input("按回车继续> ")
        ctx.storage_state(path=str(AUTH_PATH))
        print(f"[VGI] 登录态已保存到 {AUTH_PATH}")

if __name__ == "__main__":
    main()
