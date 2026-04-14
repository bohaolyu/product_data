from datetime import date
import pytest
from scripts.common.time_parser import parse_date_range

def test_iso_range():
    s, e = parse_date_range("2024-10-01", "2024-12-31")
    assert s == date(2024, 10, 1)
    assert e == date(2024, 12, 31)

def test_quarter():
    s, e = parse_date_range("2024Q4")
    assert s == date(2024, 10, 1)
    assert e == date(2024, 12, 31)

def test_last_n_months(monkeypatch):
    import scripts.common.time_parser as tp
    monkeypatch.setattr(tp, "_today", lambda: date(2026, 4, 14))
    s, e = parse_date_range("过去3个月")
    assert e == date(2026, 4, 14)
    assert s == date(2026, 1, 14)

def test_last_30_days(monkeypatch):
    import scripts.common.time_parser as tp
    monkeypatch.setattr(tp, "_today", lambda: date(2026, 4, 14))
    s, e = parse_date_range("最近30天")
    assert e == date(2026, 4, 14)
    assert s == date(2026, 3, 15)

def test_end_before_start_raises():
    with pytest.raises(ValueError, match="end before start"):
        parse_date_range("2024-12-31", "2024-10-01")
