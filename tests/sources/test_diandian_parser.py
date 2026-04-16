"""Pure-parser tests for 点点数据 source."""
from datetime import date
from scripts.sources.diandian import (
    _find_in_apps, parse_rank_trend, parse_download_trend,
    _candidate_keywords,
)


def test_find_exact_match():
    apps = [{"name": "异环", "id": "a1"}, {"name": "乱涂彩世界", "id": "b2"}]
    m = _find_in_apps(apps, "异环")
    assert m and m["id"] == "a1"


def test_find_best_scored_match_prefers_exact_over_substring():
    apps = [{"name": "新大奉打更人外传", "id": "a"},
            {"name": "新大奉打更人", "id": "b"},
            {"name": "新大奉打更人衍生", "id": "c"}]
    m = _find_in_apps(apps, "新大奉打更人")
    assert m["id"] == "b"


def test_find_with_punctuation_cleanup():
    apps = [{"name": "王者荣耀世界", "id": "xx"}]
    # With colon in query, the cleaned variant matches.
    m = _find_in_apps(apps, "王者荣耀:世界")
    assert m and m["id"] == "xx"


def test_find_returns_none_when_nothing_matches():
    apps = [{"name": "完全不相关的游戏", "id": "zz"}]
    assert _find_in_apps(apps, "异环") is None


def test_candidate_keywords_strips_punctuation():
    assert _candidate_keywords("王者荣耀:世界") == ["王者荣耀:世界", "王者荣耀世界"]
    assert _candidate_keywords("原神") == ["原神"]  # no change, single entry


def test_parse_rank_trend_unix_timestamps():
    # Timestamps are midnight Beijing (CST = UTC+8):
    #   1776268800 = 2026-04-16 00:00:00 CST
    #   1776182400 = 2026-04-15 00:00:00 CST
    payload = {"data": {"list": [
        {"brand_id": "Android 游戏榜", "sub_brand_id": "预约榜",
         "stats": [[1776268800, 4], [1776182400, 5]]},
        {"brand_id": "other", "sub_brand_id": "其他", "stats": [[0, 99]]},
    ]}}
    rows = parse_rank_trend(payload, date(2026, 4, 1), date(2026, 4, 30))
    # Sorted by date, only 预约榜 entries kept
    assert len(rows) == 2
    assert rows[0]["date"] == "2026-04-15" and rows[0]["value"] == 5
    assert rows[1]["date"] == "2026-04-16" and rows[1]["value"] == 4
    assert all(r["metric"] == "diandian_reservation_rank" for r in rows)
    assert all(r["region"] == "CN" and r["store"] == "diandian" for r in rows)


def test_parse_rank_trend_filters_outside_window():
    payload = {"data": {"list": [
        {"sub_brand_id": "预约榜",
         "stats": [[1776268800, 4], [1776182400, 5], [1700000000, 99]]},
    ]}}
    # Only 2026-04-16 inside
    rows = parse_rank_trend(payload, date(2026, 4, 16), date(2026, 4, 16))
    assert len(rows) == 1 and rows[0]["value"] == 4


def test_parse_rank_trend_falls_back_to_first_entry_if_no_reservation():
    payload = {"data": {"list": [
        {"sub_brand_id": "热玩榜", "stats": [[1776268800, 42]]},
    ]}}
    rows = parse_rank_trend(payload, date(2026, 4, 1), date(2026, 4, 30))
    assert len(rows) == 1 and rows[0]["value"] == 42


def test_parse_rank_trend_empty_payload():
    assert parse_rank_trend({}, date(2026,4,1), date(2026,4,30)) == []
    assert parse_rank_trend({"data": {}}, date(2026,4,1), date(2026,4,30)) == []


def test_parse_download_trend_daily_new_reservations():
    # Real-shape sample: [[unix_ts_cst, daily_count_int], ...]
    # 1776268800 = 2026-04-16 CST, 1775750400 = 2026-04-10 CST
    payload = {"data": {"sum_downloads": 133427, "average": 19061,
        "status": [
            [1776268800, 13171], [1776182400, 12716], [1776096000, 14947],
            [1776009600, 25466], [1775923200, 28609], [1775836800, 20064],
            [1775750400, 18454],
        ]}}
    rows = parse_download_trend(payload, date(2026,4,10), date(2026,4,16))
    assert len(rows) == 7
    # Sorted ascending by date
    assert rows[0]["date"] == "2026-04-10" and rows[0]["value"] == 18454
    assert rows[-1]["date"] == "2026-04-16" and rows[-1]["value"] == 13171
    assert all(r["metric"] == "diandian_reservation_new" for r in rows)
    assert all(r["region"] == "CN" and r["store"] == "diandian" for r in rows)


def test_parse_download_trend_filters_outside_window():
    payload = {"data": {"status": [
        [1776268800, 100],   # 2026-04-16 — inside
        [1776182400, 200],   # 2026-04-15 — inside
        [1700000000, 999],   # way too old — filtered
    ]}}
    rows = parse_download_trend(payload, date(2026,4,15), date(2026,4,16))
    assert len(rows) == 2
    assert [r["value"] for r in rows] == [200, 100]


def test_parse_download_trend_empty_payload():
    assert parse_download_trend({}, date(2026,4,1), date(2026,4,30)) == []
    assert parse_download_trend({"data": {}}, date(2026,4,1), date(2026,4,30)) == []
    assert parse_download_trend({"data": {"status": []}},
                                 date(2026,4,1), date(2026,4,30)) == []


def test_parse_download_trend_skips_malformed_rows():
    payload = {"data": {"status": [
        [1776268800, 100],
        ["not-a-ts", 50],     # bad ts
        [1776182400, "abc"],   # bad count
        [1776096000, 7],       # valid
    ]}}
    rows = parse_download_trend(payload, date(2026,4,1), date(2026,4,30))
    assert len(rows) == 2
    assert rows[0]["value"] == 7 and rows[1]["value"] == 100
