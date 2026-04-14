from datetime import date
import responses
from scripts.sources.steam_store import fetch_top_sellers_rank, search_games

@responses.activate
def test_rank_hit():
    html = """
    <div id="search_resultsRows">
      <a data-ds-appid="730" class="search_result_row"><span class="title">CS2</span></a>
      <a data-ds-appid="570" class="search_result_row"><span class="title">Dota 2</span></a>
    </div>
    """
    responses.get(
        "https://store.steampowered.com/search/results/",
        json={"results_html": html, "total_count": 2},
        status=200)
    r = fetch_top_sellers_rank("570")
    assert r["rank"] == 2
    assert r["rankings"][0]["chart"] == "steam_top_seller"

@responses.activate
def test_rank_miss_produces_warning():
    html = '<div id="search_resultsRows"><a data-ds-appid="730"></a></div>'
    responses.get("https://store.steampowered.com/search/results/",
                  json={"results_html": html, "total_count": 1}, status=200)
    r = fetch_top_sellers_rank("99999999")
    assert r["rank"] is None
    assert r["rankings"] == []
    assert any("未进入" in w["message"] for w in r["warnings"])

@responses.activate
def test_search_games_returns_candidates():
    responses.get(
        "https://store.steampowered.com/api/storesearch/",
        json={"items":[
            {"id":570,"name":"Dota 2","tiny_image":"http://x"},
            {"id":730,"name":"CS2","tiny_image":"http://y"}]},
        status=200)
    r = search_games("dota")
    assert r[0]["id"] == 570
