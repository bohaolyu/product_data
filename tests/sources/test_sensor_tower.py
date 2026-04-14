from datetime import date
import pytest
import responses
from scripts.sources.sensor_tower import SensorTowerClient, fetch_mobile

TOKEN = "testtoken"

@responses.activate
def test_search_entities_returns_candidates():
    responses.get(
        "https://api.sensortower.com/v1/ios/search_entities",
        json={"apps":[
            {"app_id":"1517783697","name":"Genshin Impact","publisher_name":"miHoYo",
             "category":"6014","icon":"http://x"},
            {"app_id":"1234","name":"Genshin Wannabe","publisher_name":"fake",
             "category":"6014","icon":"http://y"}]},
        status=200)
    c = SensorTowerClient(TOKEN)
    r = c.search("ios", "原神")
    assert len(r) == 2
    assert r[0]["app_id"] == "1517783697"

@responses.activate
def test_sales_report_parses_revenue_downloads():
    responses.get(
        "https://api.sensortower.com/v1/ios/sales_report_estimates",
        json=[
            {"date":"2024-10-01","country":"CN","app_id":"1",
             "iphone_revenue":100.0, "iphone_downloads":50, "ipad_revenue":0, "ipad_downloads":0},
            {"date":"2024-10-02","country":"CN","app_id":"1",
             "iphone_revenue":200.0, "iphone_downloads":80, "ipad_revenue":0, "ipad_downloads":0},
        ],
        status=200)
    c = SensorTowerClient(TOKEN)
    rows = c.sales("ios", app_id="1", country="CN",
                   start=date(2024,10,1), end=date(2024,10,2))
    revenues = [r for r in rows if r["metric"]=="revenue_usd"]
    downloads = [r for r in rows if r["metric"]=="downloads"]
    assert len(revenues) == 2
    assert revenues[0]["value"] == 100.0
    assert len(downloads) == 2

@responses.activate
def test_active_users_401_raises_plan_error():
    responses.get(
        "https://api.sensortower.com/v1/ios/usage/active_users",
        json={"error":"not authorized"},
        status=403)
    c = SensorTowerClient(TOKEN)
    with pytest.raises(PermissionError):
        c.active_users("ios", app_id="1", country="CN",
                       start=date(2024,10,1), end=date(2024,10,2))

@responses.activate
def test_fetch_mobile_integration():
    responses.get("https://api.sensortower.com/v1/ios/sales_report_estimates",
        json=[{"date":"2024-10-01","country":"CN","app_id":"1",
               "iphone_revenue":100,"iphone_downloads":50,"ipad_revenue":0,"ipad_downloads":0}],
        status=200)
    responses.get("https://api.sensortower.com/v1/ios/usage/active_users",
        json=[{"date":"2024-10-01","country":"CN","app_id":"1",
               "users":1000,"installs":10}], status=200)
    responses.get("https://api.sensortower.com/v1/ios/category/category_history",
        json=[{"date":"2024-10-01","chart_type":"topgrossing","rank":3}],
        status=200)
    product = {"mobile":{"ios_app_id":"1","google_play_id":None,"category":"6014"}}
    out = fetch_mobile(TOKEN, product, regions=["CN"],
                      start=date(2024,10,1), end=date(2024,10,1))
    assert any(r["metric"]=="revenue_usd" for r in out["timeseries"])
    assert any(r["metric"]=="dau" for r in out["timeseries"])
    assert any(r["chart"]=="top_grossing_games" for r in out["rankings"])
    assert out["warnings"] == []
