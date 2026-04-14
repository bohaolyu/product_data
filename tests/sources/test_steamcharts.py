import json
from datetime import date
from pathlib import Path
import responses
from scripts.sources.steamcharts import fetch_pc_ccu

FIXTURE = Path(__file__).parent / "fixtures" / "steamcharts_570.json"

@responses.activate
def test_fetch_pc_ccu_parses_avg():
    responses.get(
        "https://steamcharts.com/app/570/chart-data.json",
        json=json.loads(FIXTURE.read_text()),
        status=200)
    out = fetch_pc_ccu("570", start=date(2023,10,1), end=date(2023,12,31))
    ts = out["timeseries"]
    assert all(r["store"] == "steamcharts" for r in ts)
    avgs = [r for r in ts if r["metric"] == "ccu_avg"]
    assert len(avgs) == 3
    assert avgs[0]["date"] == "2023-10-01"
    assert avgs[0]["value"] == 500000.12
    assert any(w["message"].startswith("CCU 粒度为月") for w in out["warnings"])

@responses.activate
def test_fetch_pc_ccu_404_produces_warning():
    responses.get("https://steamcharts.com/app/999999/chart-data.json",
                  status=404)
    out = fetch_pc_ccu("999999", start=date(2024,1,1), end=date(2024,3,1))
    assert out["timeseries"] == []
    assert any(w["level"]=="error" for w in out["warnings"])

@responses.activate
def test_fetch_pc_ccu_end_boundary():
    # sample months: 2023-10, 2023-11, 2023-12
    responses.get(
        "https://steamcharts.com/app/570/chart-data.json",
        json=json.loads(FIXTURE.read_text()),
        status=200)
    # Query ends mid-November. Under old code, Nov is included but Dec excluded (ok),
    # but Oct is included even if start is late-Oct. New code: filter by month-start.
    out = fetch_pc_ccu("570", start=date(2023,10,20), end=date(2023,11,15))
    months = sorted({r["date"] for r in out["timeseries"] if r["metric"]=="ccu_avg"})
    # Both October and November are included (their month-start is within [2023-10, 2023-11]).
    assert months == ["2023-10-01", "2023-11-01"]

@responses.activate
def test_fetch_pc_ccu_end_boundary_inclusive():
    """Month whose first-day equals end.replace(day=1) should be included."""
    responses.get(
        "https://steamcharts.com/app/570/chart-data.json",
        json=json.loads(FIXTURE.read_text()),
        status=200)
    # end is mid-November — November sample (2023-11-01) should still be included
    out = fetch_pc_ccu("570", start=date(2023,10,1), end=date(2023,11,15))
    avgs = [r for r in out["timeseries"] if r["metric"] == "ccu_avg"]
    dates = sorted(r["date"] for r in avgs)
    assert "2023-10-01" in dates
    assert "2023-11-01" in dates
    assert "2023-12-01" not in dates  # past end month
