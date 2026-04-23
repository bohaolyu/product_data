"""Tests for steamcharts source.

Contract (post-simplification):
  * One row per date, metric = "ccu_peak".
  * No ccu_avg; no monthly bucket as a distinct row type.
  * New-release games: many hourly points / date → emit per-date peak.
  * Mature games: 1 monthly point on YYYY-MM-01 → emit 1 daily row on that
    month-start date carrying the monthly value.
"""
import json
from datetime import date
from pathlib import Path

import responses

from scripts.sources.steamcharts import fetch_pc_ccu, parse_chart_data

FIXTURE_MONTHLY = Path(__file__).parent / "fixtures" / "steamcharts_570.json"
FIXTURE_SUBDAILY = Path(__file__).parent / "fixtures" / "steamcharts_subdaily.json"


@responses.activate
def test_fetch_pc_ccu_monthly_source_one_row_per_month_start():
    """Mature game fixture: 1 sample per month, each at YYYY-MM-01."""
    responses.get(
        "https://steamcharts.com/app/570/chart-data.json",
        json=json.loads(FIXTURE_MONTHLY.read_text()),
        status=200)
    out = fetch_pc_ccu("570", start=date(2023, 10, 1), end=date(2023, 12, 31))
    ts = out["timeseries"]
    # Every row is a peak, no avg rows
    assert all(r["metric"] == "ccu_peak" for r in ts)
    assert all(r["store"] == "steamcharts" and r["region"] == "global" for r in ts)
    dates = sorted(r["date"] for r in ts)
    assert dates == ["2023-10-01", "2023-11-01", "2023-12-01"]
    # Monthly-only warning
    assert any("每月 1 行" in w["message"] for w in out["warnings"])


@responses.activate
def test_fetch_pc_ccu_subdaily_emits_daily_peaks():
    """New-release fixture: 2 days × 24 hourly points → 2 daily peak rows."""
    responses.get(
        "https://steamcharts.com/app/3321460/chart-data.json",
        json=json.loads(FIXTURE_SUBDAILY.read_text()),
        status=200)
    out = fetch_pc_ccu("3321460", start=date(2026, 4, 15), end=date(2026, 4, 16))
    ts = out["timeseries"]
    assert all(r["metric"] == "ccu_peak" for r in ts)
    dates = sorted(r["date"] for r in ts)
    assert dates == ["2026-04-15", "2026-04-16"]
    # Subdaily warning mentions "小时采样转日峰值"
    assert any("小时采样转日峰值" in w["message"] for w in out["warnings"])


@responses.activate
def test_fetch_pc_ccu_404_produces_error():
    responses.get("https://steamcharts.com/app/999999/chart-data.json",
                  status=404)
    out = fetch_pc_ccu("999999", start=date(2024, 1, 1), end=date(2024, 3, 1))
    assert out["timeseries"] == []
    assert any(w["level"] == "error" for w in out["warnings"])


@responses.activate
def test_fetch_pc_ccu_window_filter():
    """Query window trims rows to dates inside [start, end]."""
    responses.get(
        "https://steamcharts.com/app/570/chart-data.json",
        json=json.loads(FIXTURE_MONTHLY.read_text()),
        status=200)
    # Fixture has 2023-10-01, 2023-11-01, 2023-12-01; query mid-Oct..mid-Nov
    out = fetch_pc_ccu("570", start=date(2023, 10, 2), end=date(2023, 11, 30))
    dates = sorted(r["date"] for r in out["timeseries"])
    # Only 2023-11-01 falls inside (10-01 is before start; 12-01 is after end)
    assert dates == ["2023-11-01"]


def test_parse_mixed_granularity_emits_daily_rows_for_both():
    """Mixed: old month-only sample + recent hourly samples → all daily rows."""
    # 1776585600000 = 2026-04-19 00:00 UTC (next 10 hours stay on same date)
    raw = (
        [[1433116800000, 50000.0]]  # 2015-06-01 monthly sample
        + [[1776585600000 + i * 3600 * 1000, 100000 + i * 500] for i in range(10)]
    )
    ts = parse_chart_data(raw, start=date(2015, 1, 1), end=date(2026, 12, 31))
    dates = sorted(r["date"] for r in ts)
    # 1 old (month-start) + 1 new date (10 hourly points all fall on same day)
    assert dates == ["2015-06-01", "2026-04-19"]
    assert all(r["metric"] == "ccu_peak" for r in ts)
    # Peak of the hourly series = last value (100000 + 9*500 = 104500)
    recent = next(r for r in ts if r["date"] == "2026-04-19")
    assert recent["value"] == 104500


def test_parse_skips_malformed_items():
    raw = [
        [1433116800000, 50000.0],       # good
        [1464739200000, "not a number"], # bad value — skipped
        ["not a ts", 100],              # bad ts — skipped
        [1496275200000],                # too short — skipped
        [1527811200000, 70000.0],       # good
    ]
    ts = parse_chart_data(raw, date(2015, 1, 1), date(2020, 12, 31))
    dates = sorted(r["date"] for r in ts)
    assert dates == ["2015-06-01", "2018-06-01"]
