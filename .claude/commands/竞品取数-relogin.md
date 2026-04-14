---
description: 刷新 竞品取数 skill 的某个站点登录态(VGI / 百度 / 抖音)。登录态过期时调用。
---

You are refreshing a single site's login state for the 竞品取数 skill.

## Steps

1. Parse `$ARGUMENTS` — expect one of: `vgi`, `baidu`, `douyin`. If missing, ask the user which site to re-login (via AskUserQuestion).

2. Run the corresponding login script:
   - `vgi`    → `python scripts/auth/login_vgi.py`
   - `baidu`  → `python scripts/auth/login_baidu.py`
   - `douyin` → `python scripts/auth/login_douyin.py`

   Working dir: `E:/AI编程项目/竞品数据`.

3. After login script exits, verify `.auth/<site>.json` exists and is non-empty.

4. Report completion to the user.
