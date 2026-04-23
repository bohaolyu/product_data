# 竞品取数 Skill

Fetches structured competitive-intelligence data for a single product from 10
data sources. Used by upstream report-writing skills (LLM consumers).

**Full design:** `docs/superpowers/specs/2026-04-14-竞品取数-design.md`
**Implementation plan:** `docs/superpowers/plans/2026-04-14-竞品取数.md`

## Install

```bash
python -m venv .venv
source .venv/Scripts/activate       # Windows Git Bash
pip install -r requirements.txt
python -m playwright install chromium
```

## Configure

```bash
cp .env.example .env
# Edit .env — set SENSOR_TOWER_TOKEN

# One-time logins (isolated Playwright browser windows will open — NOT your
# regular Chrome; you'll need to scan / sign in again in each pop-up):
python -m scripts.auth.login_vgi          # VGI — PC wishlist + sales
python -m scripts.auth.login_baidu        # 百度指数
python -m scripts.auth.login_douyin       # 抖音指数
python -m scripts.auth.login_feigua       # 飞瓜 B 站
python -m scripts.auth.login_diandian     # 点点数据 — TapTap 预约榜
python -m scripts.auth.login_st_web       # Sensor Tower web (API quota fallback, optional)
```

Or run the guided setup in Claude Code: `/竞品取数-setup`.

## Use

In Claude Code:

- `/竞品取数` — interactive. Asks for platform → product → regions → time range → 是否前置信号 → confirm.
- `/research` — same as above (alias).
- `/竞品取数-relogin vgi|baidu|douyin|feigua|diandian|st_web` — refresh an expired site login.

Direct CLI:

```bash
# Basic mobile query — multi-region batched into one ST call
python scripts/cli.py --platform mobile --product "原神" \
  --regions CN,US,JP --start 2024-10-01 --end 2024-12-31

# PC query
python scripts/cli.py --platform pc --product "Dota 2" \
  --start 过去3个月

# With ST top-chart rankings (adds 2 API calls per region × day):
python scripts/cli.py --platform mobile --product "原神" \
  --regions CN --start 最近7天 --with-rankings

# With pre-launch signals (mobile/CN → 点点 TapTap 预约; PC → VGI 愿望单):
python scripts/cli.py --platform mobile --product "异环" \
  --regions 中国 --start 最近7天 --with-preorder
```

stdout is a single JSON line:
```json
{"status":"ok","json_path":"output/原神_20241001-20241231.json","md_path":"output/...md","warnings":[]}
```

### CLI flags

| Flag | Default | Purpose |
|---|---|---|
| `--platform` | required | `mobile` / `pc` |
| `--product` | required | 中文 or 英文 product name (free text) |
| `--regions` | required for mobile | Comma-separated CN (`中国,美国`) or ISO-3166 (`CN,US`) |
| `--start` | required | `2024-10-01` / `2024Q4` / `过去3个月` / `最近30天` (natural language OK) |
| `--end` | optional | Omit if `--start` is a natural-language window |
| `--with-rankings` | off | Enable ST top-chart rankings (免费榜/畅销榜,每区/商店/每天 +2 API calls) |
| `--with-preorder` | off | Enable pre-launch signals. mobile/CN → 点点 TapTap 预约;PC → VGI 愿望单 + 销量 |
| `--out` | `output/` | Output directory |

### Sensor Tower quota controls

| Feature | Default | Override |
|---|---|---|
| Top-chart rankings | off (saves 2 API credits per region × day) | `--with-rankings` |
| Response cache (2h fresh / 30d stable) | on | env `ST_NO_CACHE=1` disables |
| DAU 403 persistent skip | saved after first 403 | delete `output/.st_capabilities.json` |
| Multi-region batching | always on (`countries=CN,US,JP` in one call) | — |

Typical mobile-CN query after first run: **0 ST API calls** (everything cached).

## Output shape

- `output/<产品>_<起>-<止>.json` — structured tidy data. See `scripts/common/schema.py`.
- `output/<产品>_<起>-<止>.md` — LLM-friendly summary.
- Upstream skills read either / both.

Core shape:
```
meta:        {generated_at, platform, date_range, regions, granularity, sources_used, schema_version}
product:     {name_input, name_cn, name_en, mobile?:{ios_app_id,...}, pc?:{steam_app_id}, bili?:{feigua_base_id}}
timeseries:  [{date, region, store, metric, value}]      ← tidy long format
rankings:    [{date, region, store, chart, rank}]
aggregates:  {by_month, by_week, overall}                ← auto-rolled
warnings:    [{source, level:info|warn|error, message}]
```

All `timeseries` rows share the same `{date, region, store, metric, value}` schema; consumers pivot by `(store, metric)` as needed.

## Data source coverage

| Source | Platform | Metrics | Auth | Gated by |
|---|---|---|---|---|
| Sensor Tower API | mobile | revenue, downloads, DAU, new installs | API token (`.env`) | default |
| Sensor Tower API | mobile | top-free/top-grossing game rankings (per day) | API token | `--with-rankings` |
| Sensor Tower Web (fallback) | mobile | same metrics as API via logged-in web UI (XHR intercept) — used when API quota is exhausted or token missing | browser profile (`.auth/profile_st_web`) | auto when API fails |
| SteamCharts | PC | daily `ccu_peak` — hourly upstream rolled up to daily peak per date; mature games have 1 row per month on `YYYY-MM-01` | none | default |
| Steam store | PC | global top-sellers rank (current snapshot, scraped from `/charts/topselling/global`) | none | default |
| VGI | PC | sales, revenue, wishlist count, wishlist rank | login (`.auth/vgi.json`) | `--with-preorder` |
| 百度指数 | generic (CN) | daily search index (absolute) | login (`.auth/baidu.json`) | CN regions / PC |
| Google Trends | generic (overseas) | relative search heat 0-100 | none (pytrends) | overseas regions |
| 抖音指数 | generic (CN) | daily composite index (absolute) | login (`.auth/douyin.json`) | CN regions / PC |
| 飞瓜 B 站 | generic (CN) | daily B 站 新粉/视频数/播放量/互动量/UP 主数 | persistent profile (`.auth/profile_feigua_v2`) | CN regions / PC |
| 点点数据 | mobile (CN) | TapTap 预约榜日排名 + 日新增预约量 | login (`.auth/diandian.json`) | `--with-preorder` |

"CN regions / PC" trigger fires whenever `regions` contains 中国 OR `platform=pc` (PC titles usually have CN audience even though distribution is global).

### Sensor Tower web fallback

When the ST API returns `quota exceeded` or `SENSOR_TOWER_TOKEN` is missing, the orchestrator automatically falls back to scraping the logged-in ST web UI via the browser profile at `.auth/profile_st_web/`. The fallback reuses your regular ST account and produces the same metric shape (`revenue`, `downloads`, `dau`, etc.) by intercepting the SPA's internal XHRs.

Set it up once: `python -m scripts.auth.login_st_web`.

### SteamCharts CCU granularity

SteamCharts' upstream sample rate varies by game age:

- **Recent release (≤ ~3 months)**: 1 sample / hour → we aggregate to daily, emitting one `ccu_peak` per date.
- **Mature game (>3 months)**: 1 sample / month (timestamp = 00:00 UTC on day 1) → we emit one `ccu_peak` row at `YYYY-MM-01` per month.
- **Mixed** (e.g. Dota 2 queried over 2 years): old months land on month-start dates; recent months produce true daily rows.

The emitted `warnings` entry describes which mode the row mix corresponds to.

### 飞瓜 B 站版 (CN only)

Each game on Feigua is keyed by `baseId`. On first access for a product, the source **auto-discovers** `baseId` via Feigua's `/V1/Member/TopSearch` REST endpoint and persists it to `output/.product_cache.json → <name>.bili.feigua_base_id` for reuse.

If auto-discovery fails (keyword too rare, SPA selector drift, etc.), set `bili.feigua_base_id` manually in the cache JSON — the SPA URL `https://bz.feigua.cn/member/#/ContentV2/gameDetail?baseId=XXX` exposes it.

### 抖音指数 (CN only)

As of 2026-04, 巨量算数/抖音指数 has moved from `trendinsight.oceanengine.com` to `creator.douyin.com/creator-micro/creator-count/arithmetic-index`. The response body of the data XHR (`/api/v2/index/get_multi_keyword_hot_trend`) is encrypted.

Rather than reverse the cipher, we install a `JSON.parse` monkey-patch via `context.add_init_script` **before** any page script runs. The SPA's decrypt path eventually calls `JSON.parse(plaintext)` — we capture every parsed object and pick the one with shape `{hot_list:[{keyword, hot_list:[{datetime:"YYYYMMDD", index:"N"}]}]}`.

Login detection requires the post-scan URL `/creator-micro/home`. Session cookies persist in `.auth/douyin.json`.

### 点点数据 TapTap 预约榜 (CN mobile only)

For pre-launch CN mobile titles, 点点 exposes the TapTap 预约榜 — daily rank and daily new-reservation counts.

Flow (all via Playwright — 点点 API requires a signed `k=...` query param the SPA builds client-side):
1. Navigate to `rank/taptap/2-2` → capture the leaderboard XHR → scan 20 apps per page for keyword match (with punctuation fallback).
2. Navigate to `/app/<productId>/taptap?market=12` → capture `/app/rank/trend` (rank timeseries).
3. Navigate to `/app/<productId>/taptap-downloads?market=12` → capture `/app/taptap/download/trend` (daily new reservations, 7-day default window).

Emits `diandian_reservation_rank` (daily) + `diandian_reservation_new` (daily). Longer-than-7-day windows are VIP-gated upstream; emit a warning with actual returned coverage.

### Keyword punctuation

百度 / 飞瓜 / 抖音 / 点点 four CN sources all reject keywords containing `:` `：` `·` `·` `-` etc. When the original keyword returns no results, each source automatically retries with a punctuation-stripped variant. For example, `王者荣耀:世界` → `王者荣耀世界`.

## Troubleshooting

- **`SENSOR_TOWER_TOKEN missing`**: edit `.env` and add your token;OR run `python -m scripts.auth.login_st_web` so the web fallback kicks in.
- **`XXX login state missing`** / **`XXX 登录已失效`**: run `/竞品取数-relogin XXX` or `python -m scripts.auth.login_XXX`.
- **`未能捕获 VGI 数据 XHR`**: VGI page structure changed. Edit the URL pattern in `scripts/sources/vgi.py::fetch_vgi::_on_response`.
- **`百度指数解密失败: 该词不在百度指数库`**: `checkWordsExists` returned status 10003 — the keyword isn't in Baidu's index. The source will already have tried the punctuation-stripped variant;if still failing, the product simply has no Baidu presence.
- **`百度指数解密失败: 未捕获到 SearchApi/index 响应`**: Baidu changed its cipher or blocked XHRs. Update `_decrypt` in `scripts/sources/baidu_index.py`.
- **`抖音指数 登录已失效(重定向到登录页)`**: session cookies expired — run `python -m scripts.auth.login_douyin` and complete QR-scan in the opened Playwright window (not your regular Chrome;it's an isolated browser).
- **`抖音指数未能捕获 /api/v2/index/* 数据 XHR`**: SPA structure changed. Reprobe with `python -m scripts.debug.probe_douyin_search` and update the captured trend URL pattern in `douyin_index.py`.
- **`飞瓜搜索未返回 baseId 候选`**: auto-discovery failed (keyword too rare). Manually set `bili.feigua_base_id` in `output/.product_cache.json`.
- **`飞瓜 session 已被挤掉`**: the Feigua account was logged in elsewhere. Re-run `python -m scripts.auth.login_feigua`.
- **`点点 daily-reservation 仅返回 X 天(请求 Y 天)`**: default upstream window is 7 days;longer ranges are VIP-gated. Returned data is already filtered to the actual window.
- **`点点 TapTap 预约榜 XHR 未捕获`**: Diandian page structure changed. Reprobe with `python -m scripts.debug.probe_diandian` and update the URL patterns in `diandian.py`.
- **`ST API quota exceeded`**: normal — orchestrator falls back to web scraper (requires `.auth/profile_st_web/`). Response cache (2h / 30d) means re-running the same query costs 0 credits.
- **`Steam Top Selling 页面未渲染`**: the `/charts/topselling/global` DOM structure changed. Inspect with a one-off Playwright probe and update the `/app/NNN` href regex in `scripts/sources/steam_store.py`.

## Tests

```bash
# All unit tests (note: on Windows, subprocess-launching CLI tests may
# flake with pytz MemoryError when run together — run them in two groups):
pytest tests/ --ignore=tests/test_cli.py        # 72 tests
pytest tests/test_cli.py                         # 2 tests

# Integration tests (require live credentials) — not run in CI:
pytest -m integration
```
