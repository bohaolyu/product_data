from datetime import date
from scripts.common.aggregator import aggregate

def _ts(d, region, store, metric, value):
    return {"date": d, "region": region, "store": store,
            "metric": metric, "value": value}

def test_by_month_basic():
    records = [
        _ts("2024-10-01","CN","ios","revenue_usd",100),
        _ts("2024-10-02","CN","ios","revenue_usd",200),
        _ts("2024-11-01","CN","ios","revenue_usd",50),
    ]
    out = aggregate(records)
    by_month = {(r["month"], r["metric"]): r for r in out["by_month"]}
    assert by_month[("2024-10","revenue_usd")]["sum"] == 300
    assert by_month[("2024-10","revenue_usd")]["avg"] == 150
    assert by_month[("2024-10","revenue_usd")]["max"] == 200
    assert by_month[("2024-10","revenue_usd")]["min"] == 100
    assert by_month[("2024-11","revenue_usd")]["sum"] == 50

def test_overall():
    records = [
        _ts("2024-10-01","CN","ios","dau",1000),
        _ts("2024-10-02","CN","ios","dau",2000),
    ]
    out = aggregate(records)
    overall = out["overall"][0]
    assert overall["sum"] == 3000
    assert overall["avg"] == 1500

def test_skips_none_values():
    records = [
        _ts("2024-10-01","CN","ios","dau", None),
        _ts("2024-10-02","CN","ios","dau", 100),
    ]
    out = aggregate(records)
    assert out["overall"][0]["sum"] == 100
    assert out["overall"][0]["avg"] == 100

def test_empty_input():
    out = aggregate([])
    assert out == {"by_month": [], "by_week": [], "overall": []}
