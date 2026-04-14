from pathlib import Path
import pytest
from scripts.common.browser import storage_state_exists, require_state

def test_storage_state_exists(tmp_path):
    p = tmp_path / "x.json"
    assert storage_state_exists(p) is False
    p.write_text("{}")
    assert storage_state_exists(p) is True

def test_require_state_raises_when_missing(tmp_path):
    p = tmp_path / "missing.json"
    with pytest.raises(FileNotFoundError):
        require_state(p, "VGI", "login_vgi.py")
