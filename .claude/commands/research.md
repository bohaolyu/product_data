---
description: Alias for 竞品取数. Fetches competitive-intelligence data (mobile or PC) for a single product.
---

You are executing the 竞品取数 skill. The goal is to fetch structured competitive-intelligence data for a single product and emit JSON + Markdown under `output/`.

Project root: `E:/AI编程项目/竞品数据/`

## Steps

1. Parse any arguments the user passed on the slash command line: `$ARGUMENTS`. They may provide any combination of: platform (手游/PC), product name, regions, time range.

2. For **missing** fields, ask the user one question at a time using `AskUserQuestion`:
   - **平台** (if missing): 手游 / PC
   - **产品名** (if missing): free-text
   - **地区** (手游 only, if missing): 中国 / 美国 / 日本 / 韩国 / 其他(多选)
   - **时间范围** (if missing): 支持 `2024-10-01 到 2024-12-31` / `2024Q4` / `过去3个月` / `最近30天` 等自然语言
   - **前置信号** (always ask): 是否包含未上线游戏的前置信号?
     - 手游 + 中国:点点数据 TapTap 预约榜排名 + 预约总数
     - PC:VGI 愿望单数 + 愿望单排名 + 销量估算
     - 选"是"→ 追加 `--with-preorder`;选"否"→ 跳过
   - **最终确认** (always): 摘要一遍查询参数,请用户确认 y/n

3. If 时间范围 only has one expression (like `2024Q4` or `过去3个月`), pass it as `--start` with no `--end`. Otherwise split into `--start` and `--end`.

4. Map platform 中文→英文: 手游→`mobile`, PC→`pc`. Map regions 中文→ISO-3166 (handled by backend, just pass Chinese names directly; the CLI uses `region_mapper.py`).

5. Invoke the CLI via Bash tool:
   ```bash
   cd "E:/AI编程项目/竞品数据" && python scripts/cli.py \
     --platform <mobile|pc> \
     --product "<产品名>" \
     [--regions <逗号分隔的中文或 ISO 地区>] \
     --start <...> [--end <...>] \
     [--with-preorder]   # 用户选择"是"时追加
   ```

6. Parse the single-line stdout JSON from the CLI:
   - `status: "ok"` → report success, show `json_path` and `md_path` to user, read and display the .md summary. If `warnings` is non-empty, list them prominently.
   - `status: "error"` → show `error` and `stage`, suggest remediation:
     - `stage: "sensor_tower"` with "TOKEN missing" → tell user to create `.env` and run `/竞品取数-setup`
     - stage mentions 登录 expired → tell user to run `/竞品取数-relogin <站点>`
     - stage: "product_resolver" → ask user to refine product name or check `output/.product_cache.json`

7. Do NOT analyze the data; the user will pass the output to an upstream report-writing skill.

## Notes

- Never modify `.env` or `.auth/` files yourself — those are user-owned.
- Never retry a failed command more than once without asking the user.
- If stdout JSON parse fails, show raw stdout and stderr and ask user how to proceed.
