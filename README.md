# 竞品取数 Skill

See `docs/superpowers/specs/2026-04-14-竞品取数-design.md` for the full design.

## Quick start

1. `python -m venv .venv && source .venv/Scripts/activate` (Git Bash on Windows)
2. `pip install -r requirements.txt`
3. `python -m playwright install chromium`
4. Copy `.env.example` to `.env` and fill `SENSOR_TOWER_TOKEN`
5. Run `python scripts/auth/login_vgi.py` to save VGI login state (same for baidu / douyin)
6. Use slash command `/竞品取数` in Claude Code, or call directly:
   ```
   python scripts/cli.py --platform mobile --product "原神" --regions CN,US --start 2024-10-01 --end 2024-12-31
   ```
