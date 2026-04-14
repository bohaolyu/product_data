from datetime import date
import json
from unittest.mock import patch
from scripts.fetch import run_fetch

_PROD_MOBILE = {
    "name_input":"原神","name_cn":"原神","name_en":"Genshin Impact",
    "mobile":{"ios_app_id":"1","google_play_id":None,"category":"6014"},
}

def _fake_mobile(*_, **__):
    return {"timeseries":[
        {"date":"2024-10-01","region":"CN","store":"ios",
         "metric":"revenue_usd","value":100}],
        "rankings":[], "warnings":[]}
def _fake_baidu(*_, **__):
    return {"timeseries":[
        {"date":"2024-10-01","region":"CN","store":"baidu",
         "metric":"search_index","value":50000}],
        "warnings":[]}
def _fake_trends(*_, **__):
    return {"timeseries":[], "warnings":[
        {"source":"google_trends","level":"info","message":"CN skipped"}]}
def _fake_douyin(*_, **__):
    return {"timeseries":[], "warnings":[
        {"source":"douyin_index","level":"error","message":"login expired"}]}

def test_run_fetch_mobile_cn(tmp_path, mocker):
    mocker.patch("scripts.fetch.fetch_mobile", side_effect=_fake_mobile)
    mocker.patch("scripts.fetch.fetch_baidu_index", side_effect=_fake_baidu)
    mocker.patch("scripts.fetch.fetch_google_trends", side_effect=_fake_trends)
    mocker.patch("scripts.fetch.fetch_douyin_index", side_effect=_fake_douyin)
    mocker.patch.dict("os.environ", {"SENSOR_TOWER_TOKEN":"x"})
    res = run_fetch(platform="mobile", product=_PROD_MOBILE,
                    regions=["CN"], start=date(2024,10,1), end=date(2024,10,1),
                    out_dir=tmp_path)
    assert res["status"] == "ok"
    doc = json.loads(res["json_path"].read_text(encoding="utf-8"))
    assert doc["meta"]["platform"] == "mobile"
    assert any(r["metric"]=="revenue_usd" for r in doc["timeseries"])
    assert any(r["metric"]=="search_index" for r in doc["timeseries"])
    assert any(w["source"]=="douyin_index" for w in doc["warnings"])
    md = res["md_path"].read_text(encoding="utf-8")
    assert "原神" in md
