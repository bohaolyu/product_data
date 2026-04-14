"""Interactive login to 巨量算数 (抖音指数). Saves state to .auth/douyin.json."""
from pathlib import Path
from scripts.common.browser import chromium_context

AUTH_PATH = Path(".auth/douyin.json")
URL = "https://trendinsight.oceanengine.com/arithmetic-home"

def main():
    AUTH_PATH.parent.mkdir(parents=True, exist_ok=True)
    with chromium_context(headless=False) as (browser, ctx, page):
        page.goto(URL, wait_until="networkidle", timeout=60_000)
        print(f"[抖音指数] 浏览器已打开 {URL}")
        print("[抖音指数] 请登录巨量算数账号(抖音扫码),登录后按回车保存。")
        input("按回车继续> ")
        ctx.storage_state(path=str(AUTH_PATH))
        print(f"[抖音指数] 登录态已保存到 {AUTH_PATH}")

if __name__ == "__main__":
    main()
