---
description: 首次配置 竞品取数 skill — 引导创建 .env 并登录三个需要 cookie 的数据源(VGI / 百度指数 / 抖音指数)。
---

You are setting up the 竞品取数 skill for the first time in project `E:/AI编程项目/竞品数据/`.

## Steps

1. Check if `.env` exists. If not, copy `.env.example` to `.env`:
   ```bash
   cd "E:/AI编程项目/竞品数据" && cp .env.example .env
   ```

2. Ask the user to paste their Sensor Tower API token, then write it into `.env` (replacing the empty `SENSOR_TOWER_TOKEN=` line). Use the Edit tool on `.env` to replace the line.

3. Check Playwright is installed:
   ```bash
   cd "E:/AI编程项目/竞品数据" && python -m playwright install chromium
   ```

4. For each of: VGI, 百度指数, 抖音指数 — tell the user a browser window will open, they should log in manually, then return and press Enter in the terminal. Run them one by one:
   ```bash
   cd "E:/AI编程项目/竞品数据" && python scripts/auth/login_vgi.py
   cd "E:/AI编程项目/竞品数据" && python scripts/auth/login_baidu.py
   cd "E:/AI编程项目/竞品数据" && python scripts/auth/login_douyin.py
   ```
   Note: these scripts use `input()`. Run them with a PTY-capable Bash. If the environment doesn't support interactive input, inform the user to run them directly in their terminal.

5. Verify `.auth/vgi.json`, `.auth/baidu.json`, `.auth/douyin.json` all exist and are non-empty:
   ```bash
   ls -la "E:/AI编程项目/竞品数据/.auth/"
   ```

6. Report completion. Advise user to test with `/竞品取数 原神 手游 中国 2024Q4`.
