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
    mocker.patch("scripts.fetch.fetch_mobile_via_web",
                 return_value={"timeseries":[], "rankings":[], "warnings":[]})
    mocker.patch("scripts.fetch.fetch_baidu_index", side_effect=_fake_baidu)
    mocker.patch("scripts.fetch.fetch_google_trends", side_effect=_fake_trends)
    mocker.patch("scripts.fetch.fetch_douyin_index", side_effect=_fake_douyin)
    mocker.patch("scripts.fetch.fetch_feigua_bili",
                 return_value={"timeseries":[], "warnings":[]})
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


def test_run_fetch_all_sources_error_yields_error_status(tmp_path, mocker):
    def _err_mobile(*args, **kwargs):
        return {"timeseries":[], "rankings":[],
                "warnings":[{"source":"sensor_tower","level":"error","message":"fail"}]}
    def _err_baidu(*args, **kwargs):
        return {"timeseries":[], "warnings":[
            {"source":"baidu_index","level":"error","message":"fail"}]}
    def _err_douyin(*args, **kwargs):
        return {"timeseries":[], "warnings":[
            {"source":"douyin_index","level":"error","message":"fail"}]}
    def _ok_empty_trends(*args, **kwargs):
        return {"timeseries":[], "warnings":[]}
    mocker.patch("scripts.fetch.fetch_mobile", side_effect=_err_mobile)
    mocker.patch("scripts.fetch.fetch_mobile_via_web",
                 return_value={"timeseries":[], "rankings":[], "warnings":[
                     {"source":"sensor_tower_web","level":"error","message":"web fail"}]})
    mocker.patch("scripts.fetch.fetch_baidu_index", side_effect=_err_baidu)
    mocker.patch("scripts.fetch.fetch_google_trends", side_effect=_ok_empty_trends)
    mocker.patch("scripts.fetch.fetch_douyin_index", side_effect=_err_douyin)
    mocker.patch("scripts.fetch.fetch_feigua_bili",
                 return_value={"timeseries":[], "warnings":[
                     {"source":"feigua_bili","level":"error","message":"fail"}]})
    mocker.patch.dict("os.environ", {"SENSOR_TOWER_TOKEN":"x"})
    prod = {"name_input":"X","name_cn":"X","name_en":"X",
            "mobile":{"ios_app_id":"1","google_play_id":None,"category":"1"}}
    res = run_fetch(platform="mobile", product=prod, regions=["CN"],
                    start=date(2024,10,1), end=date(2024,10,1), out_dir=tmp_path)
    assert res["status"] == "error"


def test_run_fetch_empty_data_but_no_errors_is_ok(tmp_path, mocker):
    def _empty(*args, **kwargs):
        return {"timeseries":[], "rankings":[], "warnings":[]}
    def _empty2(*args, **kwargs):
        return {"timeseries":[], "warnings":[]}
    mocker.patch("scripts.fetch.fetch_mobile", side_effect=_empty)
    mocker.patch("scripts.fetch.fetch_mobile_via_web", side_effect=_empty)
    mocker.patch("scripts.fetch.fetch_baidu_index", side_effect=_empty2)
    mocker.patch("scripts.fetch.fetch_google_trends", side_effect=_empty2)
    mocker.patch("scripts.fetch.fetch_douyin_index", side_effect=_empty2)
    mocker.patch("scripts.fetch.fetch_feigua_bili", side_effect=_empty2)
    mocker.patch.dict("os.environ", {"SENSOR_TOWER_TOKEN":"x"})
    prod = {"name_input":"X","name_cn":"X","name_en":"X",
            "mobile":{"ios_app_id":"1","google_play_id":None,"category":"1"}}
    res = run_fetch(platform="mobile", product=prod, regions=["CN"],
                    start=date(2024,10,1), end=date(2024,10,1), out_dir=tmp_path)
    assert res["status"] == "ok"


def _fake_mobile_fail(*_, **__):
    return {"timeseries":[], "rankings":[], "warnings":[
        {"source":"sensor_tower","level":"error","message":"500"}]}
def _fake_baidu_fail(*_, **__):
    return {"timeseries":[], "warnings":[
        {"source":"baidu_index","level":"error","message":"500"}]}
def _fake_trends_fail(*_, **__):
    return {"timeseries":[], "warnings":[
        {"source":"google_trends","level":"error","message":"500"}]}
def _fake_douyin_fail(*_, **__):
    return {"timeseries":[], "warnings":[
        {"source":"douyin_index","level":"error","message":"500"}]}

def test_run_fetch_empty_data_no_errors_is_still_ok(tmp_path, mocker):
    """Empty result with no errors should be ok (just means nothing in range), not error."""
    def empty_mobile(*_, **__):
        return {"timeseries":[], "rankings":[], "warnings":[]}
    def empty_baidu(*_, **__): return {"timeseries":[], "warnings":[]}
    def empty_trends(*_, **__): return {"timeseries":[], "warnings":[]}
    def empty_douyin(*_, **__): return {"timeseries":[], "warnings":[]}
    mocker.patch("scripts.fetch.fetch_mobile", side_effect=empty_mobile)
    mocker.patch("scripts.fetch.fetch_mobile_via_web", side_effect=empty_mobile)
    mocker.patch("scripts.fetch.fetch_baidu_index", side_effect=empty_baidu)
    mocker.patch("scripts.fetch.fetch_google_trends", side_effect=empty_trends)
    mocker.patch("scripts.fetch.fetch_douyin_index", side_effect=empty_douyin)
    mocker.patch("scripts.fetch.fetch_feigua_bili", side_effect=empty_douyin)
    mocker.patch.dict("os.environ", {"SENSOR_TOWER_TOKEN":"x"})
    res = run_fetch(platform="mobile", product=_PROD_MOBILE,
                    regions=["CN"], start=date(2024,10,1), end=date(2024,10,1),
                    out_dir=tmp_path)
    assert res["status"] == "ok"
    assert res["json_path"].exists()

def test_run_fetch_all_sources_error_returns_error_with_json_path(tmp_path, mocker):
    """When every attempted source errors, status=error but json_path still set."""
    mocker.patch("scripts.fetch.fetch_mobile", side_effect=_fake_mobile_fail)
    mocker.patch("scripts.fetch.fetch_mobile_via_web",
                 return_value={"timeseries":[], "rankings":[], "warnings":[
                     {"source":"sensor_tower_web","level":"error","message":"web fail"}]})
    mocker.patch("scripts.fetch.fetch_baidu_index", side_effect=_fake_baidu_fail)
    mocker.patch("scripts.fetch.fetch_google_trends", side_effect=_fake_trends_fail)
    mocker.patch("scripts.fetch.fetch_douyin_index", side_effect=_fake_douyin_fail)
    mocker.patch("scripts.fetch.fetch_feigua_bili",
                 return_value={"timeseries":[], "warnings":[
                     {"source":"feigua_bili","level":"error","message":"fail"}]})
    mocker.patch.dict("os.environ", {"SENSOR_TOWER_TOKEN":"x"})
    res = run_fetch(platform="mobile", product=_PROD_MOBILE,
                    regions=["CN"], start=date(2024,10,1), end=date(2024,10,1),
                    out_dir=tmp_path)
    assert res["status"] == "error"
    assert res["json_path"] is not None
    assert res["json_path"].exists()
