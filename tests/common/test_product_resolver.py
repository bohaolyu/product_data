from pathlib import Path
from scripts.common.product_resolver import ProductCache

def test_set_and_get(tmp_path):
    cache_path = tmp_path / "cache.json"
    c = ProductCache(cache_path)
    assert c.get("原神") is None
    c.set("原神", {"name_cn":"原神","name_en":"Genshin Impact",
                   "mobile":{"ios_app_id":"1517783697"},
                   "pc":{"steam_app_id":None}})
    c.save()
    assert cache_path.exists()

    c2 = ProductCache(cache_path)
    hit = c2.get("原神")
    assert hit["name_en"] == "Genshin Impact"
    assert hit["mobile"]["ios_app_id"] == "1517783697"

def test_missing_file_is_ok(tmp_path):
    c = ProductCache(tmp_path / "does_not_exist.json")
    assert c.get("anything") is None

def test_manual_edit_roundtrip(tmp_path):
    p = tmp_path / "cache.json"
    p.write_text('{"X": {"name_cn": "X", "name_en": "X"}}', encoding="utf-8")
    c = ProductCache(p)
    assert c.get("X")["name_en"] == "X"
