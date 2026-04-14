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
```

stdout is a single JSON line:
```json
{"status":"ok","json_path":"output/原神_20241001-20241231.json","md_path":"output/...md","warnings":[]}
```

## Output shape

- `output/<产品>_<起>-<止>.json` — structured tidy data. See `scripts/common/schema.py`.
- `output/<产品>_<起>-<止>.md` — LLM-friendly summary.
- Upstream skills read either / both.

## Data source coverage

| Source | Platform | Metrics | Auth |
|---|---|---|---|
| Sensor Tower | mobile | revenue, downloads, DAU, new installs, top-free + top-grossing game rankings | API token (`.env`) |
| SteamCharts | PC | monthly CCU avg | none |
| Steam store | PC | top-sellers rank (current snapshot) | none |
| VGI | PC | sales, revenue, wishlist rank + count | login (`.auth/vgi.json`) |
| 百度指数 | generic (CN) | daily search index | login (`.auth/baidu.json`) |
| Google Trends | generic (overseas) | relative search heat 0-100 | none (pytrends) |
| 抖音指数 | generic (CN) | daily composite index | login (`.auth/douyin.json`) |

## Troubleshooting

- **`SENSOR_TOWER_TOKEN missing`**: edit `.env` and add your token.
- **`XXX login state missing`**: run `python scripts/auth/login_XXX.py` or `/竞品取数-relogin XXX`.
- **`未能捕获 VGI 数据 XHR`**: VGI page changed. Edit the URL pattern in `scripts/sources/vgi.py::fetch_vgi::_on_response`.
- **`百度指数解密失败`**: baidu changed their cipher. Update `_decrypt` in `scripts/sources/baidu_index.py`.

## Tests

```bash
pytest                     # unit tests only (44 passing)
pytest -m integration      # integration tests (require live credentials)
```
