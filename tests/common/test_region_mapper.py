import pytest
from scripts.common.region_mapper import to_iso, stores_for_region

def test_chinese_name_to_iso():
    assert to_iso("中国") == "CN"
    assert to_iso("美国") == "US"
    assert to_iso("日本") == "JP"
    assert to_iso("韩国") == "KR"
    assert to_iso("台湾") == "TW"
    assert to_iso("香港") == "HK"

def test_iso_passthrough():
    assert to_iso("CN") == "CN"
    assert to_iso("us") == "US"

def test_unknown_raises():
    with pytest.raises(ValueError, match="Unknown region"):
        to_iso("火星")

def test_stores_cn_is_ios_only():
    assert stores_for_region("CN") == ["ios"]

def test_stores_overseas_has_both():
    assert set(stores_for_region("US")) == {"ios", "google_play"}
    assert set(stores_for_region("JP")) == {"ios", "google_play"}
