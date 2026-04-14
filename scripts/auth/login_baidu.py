"""Interactive login to 百度指数. Saves state to .auth/baidu.json."""
from pathlib import Path
from scripts.common.browser import chromium_context

AUTH_PATH = Path(".auth/baidu.json")
URL = "https://index.baidu.com/v2/index.html"

def main():
    AUTH_PATH.parent.mkdir(parents=True, exist_ok=True)
    with chromium_context(headless=False) as (browser, ctx, page):
        page.goto(URL, wait_until="networkidle", timeout=60_000)
        print(f"[百度指数] 浏览器已打开 {URL}")
        print("[百度指数] 请登录百度账号,登录后回到这里按回车保存。")
        input("按回车继续> ")
        ctx.storage_state(path=str(AUTH_PATH))
        print(f"[百度指数] 登录态已保存到 {AUTH_PATH}")

if __name__ == "__main__":
    main()
