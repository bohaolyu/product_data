import json
from pathlib import Path
from datetime import date
from scripts.sources.douyin_index import parse_douyin_payload

FIXTURE = Path(__file__).parent / "fixtures" / "douyin_response.json"

def test_parse_trend():
    p = json.loads(FIXTURE.read_text(encoding="utf-8"))
    out = parse_douyin_payload(p, start=date(2024,10,1), end=date(2024,10,2))
    ts = out["timeseries"]
    assert len(ts) == 2
    assert ts[0]["store"] == "douyin"
    assert ts[0]["metric"] == "search_index"
    assert ts[0]["value"] == 892345

def test_parse_empty():
    out = parse_douyin_payload({"status_code":1}, date(2024,10,1), date(2024,10,2))
    assert out["timeseries"] == []
