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
    rows = c.sales("ios", app_id="1", countries="CN",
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
        c.active_users("ios", app_id="1", countries="CN",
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
    # New /v1/ios/ranking endpoint: returns {ranking:[app_id,...]} per day.
    # Called once per (chart_type × date); one-day window → 2 calls (topfree
    # + topgrossing). Our test app "1" is at index 2 → rank 3.
    responses.get("https://api.sensortower.com/v1/ios/ranking",
        json={"category": 6014, "chart_type": "topgrossingapplications",
              "country": "CN", "date": "2024-10-01T00:00:00Z",
              "ranking": [730, 570, 1]},
        status=200)
    product = {"mobile":{"ios_app_id":"1","google_play_id":None,"category":"6014"}}
    # Disable on-disk cache + capabilities so the test is hermetic.
    out = fetch_mobile(TOKEN, product, regions=["CN"],
                      start=date(2024,10,1), end=date(2024,10,1),
                      with_rankings=True,
                      cache=None, capabilities=None)
    assert any(r["metric"]=="revenue_usd" for r in out["timeseries"])
    assert any(r["metric"]=="dau" for r in out["timeseries"])
    # Both topfree + topgrossing hit the same mock, so we get 2 rank entries.
    top_grossing = [r for r in out["rankings"] if r["chart"] == "top_grossing_games"]
    top_free = [r for r in out["rankings"] if r["chart"] == "top_free_games"]
    assert top_grossing and top_grossing[0]["rank"] == 3
    assert top_free and top_free[0]["rank"] == 3
    assert out["warnings"] == []


@responses.activate
def test_fetch_mobile_skips_rankings_by_default():
    responses.get("https://api.sensortower.com/v1/ios/sales_report_estimates",
        json=[{"date":"2024-10-01","country":"CN","app_id":"1",
               "iphone_revenue":100,"iphone_downloads":50,"ipad_revenue":0,"ipad_downloads":0}],
        status=200)
    responses.get("https://api.sensortower.com/v1/ios/usage/active_users",
        json=[{"date":"2024-10-01","country":"CN","app_id":"1",
               "users":1000,"installs":10}], status=200)
    product = {"mobile":{"ios_app_id":"1","google_play_id":None,"category":"6014"}}
    out = fetch_mobile(TOKEN, product, regions=["CN"],
                      start=date(2024,10,1), end=date(2024,10,1),
                      cache=None, capabilities=None)
    # No rankings call was made, so no category_history request was registered.
    assert out["rankings"] == []
    assert any("rankings 默认跳过" in w.get("message", "")
               for w in out["warnings"])


@responses.activate
def test_fetch_mobile_batches_multi_region_into_single_call():
    sales_resp = responses.get(
        "https://api.sensortower.com/v1/ios/sales_report_estimates",
        json=[
            {"date":"2024-10-01","cc":"CN","aid":1,"iu":50,"au":0,"ir":10000,"ar":0},
            {"date":"2024-10-01","cc":"US","aid":1,"iu":80,"au":0,"ir":20000,"ar":0},
            {"date":"2024-10-01","cc":"JP","aid":1,"iu":30,"au":0,"ir":15000,"ar":0},
        ], status=200)
    responses.get("https://api.sensortower.com/v1/ios/usage/active_users",
        json=[], status=200)
    product = {"mobile":{"ios_app_id":"1","google_play_id":None}}
    out = fetch_mobile(TOKEN, product, regions=["CN","US","JP"],
                      start=date(2024,10,1), end=date(2024,10,1),
                      cache=None, capabilities=None)
    # Sales endpoint hit exactly ONCE despite 3 regions.
    assert sales_resp.call_count == 1
    regions_seen = {r["region"] for r in out["timeseries"]
                    if r["metric"] == "downloads"}
    assert regions_seen == {"CN", "US", "JP"}


@responses.activate
def test_active_users_capability_skips_after_403(tmp_path):
    from scripts.common.st_cache import STCapabilities
    responses.get("https://api.sensortower.com/v1/ios/usage/active_users",
        json={"error":"plan required"}, status=403)
    caps = STCapabilities(tmp_path / "caps.json")
    c = SensorTowerClient(TOKEN, capabilities=caps)
    # First call hits API, gets 403, persists capability flag.
    with pytest.raises(PermissionError):
        c.active_users("ios", "1", "CN", date(2024,10,1), date(2024,10,1))
    assert caps.disabled("ios.active_users")
    # Second call short-circuits — no new HTTP request issued.
    c2 = SensorTowerClient(TOKEN, capabilities=STCapabilities(tmp_path / "caps.json"))
    with pytest.raises(PermissionError):
        c2.active_users("ios", "1", "CN", date(2024,10,1), date(2024,10,1))
    # Only the first 403 was a real API call.
    assert len(responses.calls) == 1


@responses.activate
def test_response_cache_short_circuits_repeat_calls(tmp_path):
    from scripts.common.st_cache import STResponseCache
    responses.get("https://api.sensortower.com/v1/ios/sales_report_estimates",
        json=[{"date":"2024-10-01","country":"CN","app_id":"1",
               "iphone_revenue":100,"iphone_downloads":50,
               "ipad_revenue":0,"ipad_downloads":0}],
        status=200)
    cache = STResponseCache(tmp_path / "stcache")
    c = SensorTowerClient(TOKEN, cache=cache)
    c.sales("ios", "1", "CN", date(2024,10,1), date(2024,10,1))
    c.sales("ios", "1", "CN", date(2024,10,1), date(2024,10,1))
    c.sales("ios", "1", "CN", date(2024,10,1), date(2024,10,1))
    assert len(responses.calls) == 1
