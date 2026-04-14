from datetime import date
import pytest
from scripts.common.schema import (
    TimeseriesRecord, RankingRecord, Warning_,
    validate_output, SCHEMA_VERSION,
)

def test_timeseries_record():
    r = TimeseriesRecord(date=date(2024,10,1), region="CN", store="ios",
                         metric="revenue_usd", value=123.0)
    assert r.to_dict()["date"] == "2024-10-01"
    assert r.to_dict()["value"] == 123.0

def test_ranking_record():
    r = RankingRecord(date=date(2024,10,1), region="CN", store="ios",
                      chart="top_grossing_games", rank=3)
    d = r.to_dict()
    assert d["chart"] == "top_grossing_games"
    assert d["rank"] == 3

def test_warning():
    w = Warning_(source="douyin_index", level="error", message="expired")
    assert w.to_dict() == {"source":"douyin_index","level":"error","message":"expired"}

def test_validate_minimal_ok():
    doc = {
        "meta": {"generated_at":"2026-04-14T00:00:00+08:00","platform":"mobile",
                 "date_range":{"start":"2024-10-01","end":"2024-10-02"},
                 "regions":["CN"],"granularity":"daily",
                 "sources_used":["sensor_tower"], "schema_version": SCHEMA_VERSION},
        "product": {"name_input":"原神","name_cn":"原神","name_en":"Genshin Impact",
                    "mobile":{"ios_app_id":"1","google_play_id":None,"category":"Games"}},
        "timeseries": [],
        "rankings": [],
        "aggregates": {"by_month":[],"by_week":[],"overall":[]},
        "warnings": []
    }
    validate_output(doc)

def test_validate_rejects_missing_meta():
    with pytest.raises(Exception):
        validate_output({"product":{}})
