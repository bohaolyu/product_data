import json
import subprocess, sys
from pathlib import Path
import pytest

def _run_cli(args, env=None, cwd=None):
    proc = subprocess.run(
        [sys.executable, "scripts/cli.py", *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, cwd=cwd)
    return proc

def test_cli_missing_required_returns_error_json(tmp_path, monkeypatch):
    proc = _run_cli(["--platform","mobile"], cwd=str(Path.cwd()))
    assert proc.returncode != 0
    assert "product" in proc.stderr.lower() or "required" in proc.stderr.lower()

def test_cli_full_args_dispatches(tmp_path, mocker, monkeypatch):
    from unittest.mock import MagicMock
    fake_res = {"status":"ok","json_path": tmp_path/"x.json",
                "md_path": tmp_path/"x.md","warnings":[]}
    (tmp_path/"x.json").write_text("{}", encoding="utf-8")
    (tmp_path/"x.md").write_text("", encoding="utf-8")
    from scripts import cli as cli_mod
    mocker.patch.object(cli_mod, "run_fetch", return_value=fake_res)
    mocker.patch.object(cli_mod, "_resolve_product",
        return_value={"name_input":"原神","name_cn":"原神","name_en":"Genshin",
                      "mobile":{"ios_app_id":"1","google_play_id":None,
                                "category":"x"}})
    rc = cli_mod.main(["--platform","mobile","--product","原神",
                       "--regions","CN","--start","2024-10-01","--end","2024-10-01",
                       "--out",str(tmp_path),"--no-interactive"])
    assert rc == 0
