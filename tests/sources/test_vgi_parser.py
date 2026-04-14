import json
from pathlib import Path
from datetime import date
from scripts.sources.vgi import parse_vgi_payload

FIXTURE = Path(__file__).parent / "fixtures" / "vgi_game_response.json"

def test_parse_sales_and_wishlist():
    payload = json.loads(FIXTURE.read_text())
    out = parse_vgi_payload(payload, start=date(2024,10,1), end=date(2024,10,2))
    units = [r for r in out["timeseries"] if r["metric"]=="units_sold"]
    rev = [r for r in out["timeseries"] if r["metric"]=="revenue_usd"]
    wl = [r for r in out["timeseries"] if r["metric"]=="wishlists_estimated"]
    assert len(units) == 2
    assert len(rev) == 2
    assert len(wl) == 2
    rk = out["rankings"]
    assert any(r["chart"]=="vgi_wishlist_rank" for r in rk)

def test_parse_empty_payload():
    out = parse_vgi_payload({}, start=date(2024,10,1), end=date(2024,10,2))
    assert out["timeseries"] == []
    assert out["rankings"] == []
