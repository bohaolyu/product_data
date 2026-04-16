# 竞品取数 Skill

Fetches structured competitive-intelligence data for a single product from multiple sources. Used by upstream report-writing skills (LLM consumers).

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

# One-time logins (browser windows will open):
python scripts/auth/login_vgi.py
python scripts/auth/login_baidu.py
python scripts/auth/login_douyin.py
python scripts/auth/login_feigua.py    # 飞瓜 B 站版 (CN only)
python scripts/auth/login_st_web.py    # Sensor Tower web fallback (optional)
```

Or run the guided setup in Claude Code: `/竞品取数-setup`.

## Use

In Claude Code:

- `/竞品取数` — interactive. Will ask for missing parameters.
- `/research` — same as above (alias).
- `/竞品取数-relogin vgi|baidu|douyin` — refresh expired login.

Direct CLI:

```bash
python scripts/cli.py --platform mobile --product "原神" \
  --regions CN,US,JP --start 2024-10-01 --end 2024-12-31

python scripts/cli.py --platform pc --product "Dota 2" \
  --start 过去3个月

# Include Sensor Tower top-chart rankings (extra 2 API calls per region × day):
python scripts/cli.py --platform mobile --product "原神" \
  --regions CN --start 最近7天 --with-rankings
```

stdout is a single JSON line:
```json
{"status":"ok","json_path":"output/原神_20241001-20241231.json","md_path":"output/...md","warnings":[]}
```

### Sensor Tower quota controls

| Feature | Default | Override |
|---|---|---|
| Top-chart rankings | off (saves 2 API credits per region × day) | `--with-rankings` |
| Response cache (2h fresh / 30d stable) | on | env `ST_NO_CACHE=1` disables |
| DAU 403 skip | persistent after first 403 | delete `output/.st_capabilities.json` |
| Multi-region batching | all regions joined in one `countries=CN,US,JP` call | n/a (always on) |

## Output shape

- `output/<产品>_<起>-<止>.json` — structured tidy data. See `scripts/common/schema.py`.
- `output/<产品>_<起>-<止>.md` — LLM-friendly summary.
- Upstream skills read either / both.

## Data source coverage

| Source | Platform | Metrics | Auth |
|---|---|---|---|
| Sensor Tower | mobile | revenue, downloads, DAU, new installs, top-free + top-grossing game rankings | API token (`.env`) |
| Sensor Tower Web (fallback) | mobile | same metrics as API via logged-in web UI (XHR intercept) — used when API quota is exhausted or token missing | browser login (`.auth/profile_st_web`) |
| SteamCharts | PC | monthly CCU avg | none |
| Steam store | PC | global top-sellers rank (current snapshot, scraped from `/charts/topselling/global`) | none |
| VGI | PC | sales, revenue, wishlist rank + count | login (`.auth/vgi.json`) |
| 百度指数 | generic (CN) | daily search index | login (`.auth/baidu.json`) |
| Google Trends | generic (overseas) | relative search heat 0-100 | none (pytrends) |
| 抖音指数 | generic (CN) | daily composite index | login (`.auth/douyin.json`) |
| 飞瓜 B 站版 | generic (CN) | daily bili 关注/视频数/播放/互动 | login (`.auth/profile_feigua_v2`) |

### Sensor Tower web fallback

When the Sensor Tower API returns `quota exceeded` or `SENSOR_TOWER_TOKEN` is
missing, the orchestrator automatically falls back to scraping the logged-in
Sensor Tower web UI via the browser profile at `.auth/profile_st_web`. The
fallback reuses your normal Sensor Tower account and produces the same metric
shape (`revenue`, `downloads`, `dau`, etc.) by intercepting the SPA's internal
XHRs. Run `python scripts/auth/login_st_web.py` once to set up the profile.

### 飞瓜 B 站版 (CN only)

The Feigua source pulls B 站游戏聚合日度数据 (关注/视频数/播放/互动). Each
game on Feigua is keyed by `baseId`; the first time a given product is
requested, the source **auto-discovers** its baseId by opening Feigua's SPA,
typing the product name into the search input, and picking the best-matching
entry from the search XHR/DOM. The discovered id is persisted under
`output/.product_cache.json → <name>.bili.feigua_base_id` so subsequent runs
skip the discovery step.

If auto-discovery fails (page structure changed, keyword too ambiguous, etc.),
you can set `bili.feigua_base_id` manually in the cache JSON — the SPA URL
`https://bz.feigua.cn/member/#/ContentV2/gameDetail?baseId=XXX` exposes it.

### 抖音指数 (CN only)

As of 2026-04, 巨量算数/抖音指数 has moved from `trendinsight.oceanengine.com`
to `creator.douyin.com/creator-micro/creator-count/arithmetic-index`. The
response body of the data XHR (`/api/v2/index/get_multi_keyword_hot_trend`)
is encrypted; rather than reverse the cipher, we install a `JSON.parse`
monkey-patch via `context.add_init_script` before any page script runs. The
SPA's decrypt path eventually calls `JSON.parse(plaintext)` — we capture
every parsed object and pick the one with shape `{hot_list:[{keyword, hot_list:
[{datetime:"YYYYMMDD", index:"N"}]}]}`.

Login detection uses `require_url_fragment="/creator-micro/home"` (only
reachable post scan-login). Session cookies persist in
`.auth/douyin.json`.

### Keyword punctuation

Baidu / 飞瓜 / 抖音 all reject keywords containing `:` `：` `·` and similar
punctuation. When the original keyword returns no results, each source
automatically retries with a cleaned form (punctuation stripped). For example,
`王者荣耀:世界` → `王者荣耀世界`.

## Troubleshooting

- **`SENSOR_TOWER_TOKEN missing`**: edit `.env` and add your token.
- **`XXX login state missing`**: run `python scripts/auth/login_XXX.py` or `/竞品取数-relogin XXX`.
- **`未能捕获 VGI 数据 XHR`**: VGI page changed. Edit the URL pattern in `scripts/sources/vgi.py::fetch_vgi::_on_response`.
- **`百度指数解密失败`**: baidu changed their cipher. Update `_decrypt` in `scripts/sources/baidu_index.py`.
- **`飞瓜搜索未返回 baseId 候选`**: auto-discovery failed (SPA selector drift or rare keyword). Manually set `bili.feigua_base_id` in `output/.product_cache.json`.
- **`飞瓜 session 已被挤掉`**: the Feigua account was logged in from another machine. Re-run `python scripts/auth/login_feigua.py`.
- **`ST API quota exceeded`**: normal — the orchestrator will fall back to the web scraper (requires `.auth/profile_st_web`). Cached responses (6h / 30d) mean a re-run of the same query costs 0 credits.
- **`抖音指数 登录已失效`**: the Playwright session cookies have expired — run `python scripts/auth/login_douyin.py` and complete the QR-scan in the opened Playwright window (not your regular Chrome; it's an isolated browser).
- **`Steam Top Selling 页面未渲染`**: the `/charts/topselling/global` page DOM structure changed. Inspect with `python -m scripts.debug.probe_feigua_search` pattern (write a similar probe) and update the `/app/NNN` href regex in `scripts/sources/steam_store.py`.

## Tests

```bash
# All 59 unit tests (note: on Windows, subprocess-launching CLI tests may
# flake with pytz MemoryError when run together — run them in two groups):
pytest tests/ --ignore=tests/test_cli.py
pytest tests/test_cli.py

# Integration tests (require live credentials) — not run in CI:
pytest -m integration
```
