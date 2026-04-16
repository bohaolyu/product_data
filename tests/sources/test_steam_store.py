"""Tests for steam_store source.

The Top Selling chart is client-side rendered so `fetch_top_sellers_rank`
is Playwright-backed. We test:
  * `parse_topselling_hrefs` — pure parser, no network
  * `fetch_top_sellers_rank` — monkey-patch the Playwright-backed fetch
                               helper `_fetch_topselling_ordered_appids`
  * `search_games` — HTTP-mocked
"""
import responses
from scripts.sources.steam_store import (
    fetch_top_sellers_rank, search_games,
    parse_topselling_hrefs,
)


# ---------- Pure parser ----------

def test_parse_topselling_extracts_and_dedupes_from_hrefs():
    hrefs = [
        "https://store.steampowered.com/app/578080/PUBG_BATTLEGROUNDS?snr=1_7001_topselling_",
        "https://store.steampowered.com/app/578080/PUBG_BATTLEGROUNDS?snr=1_7001_topselling__7003",
        "/some/unrelated/link",
        "https://store.steampowered.com/app/570/Dota_2?snr=1_7001_topselling_",
        "https://store.steampowered.com/app/570/",
        "https://store.steampowered.com/app/3321460/Crimson_Desert?snr=1_7001_topselling__7003",
    ]
    assert parse_topselling_hrefs(hrefs) == ["578080", "570", "3321460"]


def test_parse_ignores_non_app_hrefs():
    hrefs = ["https://store.steampowered.com/about",
             "/app/notnumber/",
             "https://store.steampowered.com/app/",
             "https://store.steampowered.com/app/730/CS2?snr=1"]
    assert parse_topselling_hrefs(hrefs) == ["730"]


# ---------- Rank resolution ----------

def test_top_sellers_rank_hit(monkeypatch):
    monkeypatch.setattr(
        "scripts.sources.steam_store._fetch_topselling_ordered_appids",
        lambda timeout_s=25: ["578080", "570", "2868840", "3321460"])
    r = fetch_top_sellers_rank("3321460")
    assert r["rank"] == 4
    assert r["rankings"][0]["chart"] == "steam_top_seller"
    assert r["rankings"][0]["store"] == "steam_store"
    assert r["rankings"][0]["region"] == "global"
    assert r["warnings"] == []


def test_top_sellers_rank_miss_produces_info_warning(monkeypatch):
    monkeypatch.setattr(
        "scripts.sources.steam_store._fetch_topselling_ordered_appids",
        lambda timeout_s=25: ["578080", "570"])
    r = fetch_top_sellers_rank("99999999")
    assert r["rank"] is None
    assert r["rankings"] == []
    assert any("热销榜" in w["message"] for w in r["warnings"])


def test_top_sellers_empty_page_produces_error(monkeypatch):
    monkeypatch.setattr(
        "scripts.sources.steam_store._fetch_topselling_ordered_appids",
        lambda timeout_s=25: [])
    r = fetch_top_sellers_rank("570")
    assert r["rank"] is None
    assert any(w["level"] == "error" for w in r["warnings"])


def test_top_sellers_fetch_exception_surfaces_as_error(monkeypatch):
    def boom(timeout_s=25):
        raise RuntimeError("browser crashed")
    monkeypatch.setattr(
        "scripts.sources.steam_store._fetch_topselling_ordered_appids", boom)
    r = fetch_top_sellers_rank("570")
    assert r["rank"] is None
    assert any("browser crashed" in w["message"] for w in r["warnings"])


# ---------- Search (HTTP API, mockable) ----------

@responses.activate
def test_search_games_returns_candidates():
    responses.get(
        "https://store.steampowered.com/api/storesearch/",
        json={"items": [
            {"id": 570, "name": "Dota 2", "tiny_image": "http://x"},
            {"id": 730, "name": "CS2", "tiny_image": "http://y"}]},
        status=200)
    r = search_games("dota")
    assert r[0]["id"] == 570
