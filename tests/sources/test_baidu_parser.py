import json
from pathlib import Path
from datetime import date
from scripts.sources.baidu_index import parse_baidu_plain

FIXTURE = Path(__file__).parent / "fixtures" / "baidu_decrypted.json"

def test_parse_plain_series():
    plain = json.loads(FIXTURE.read_text(encoding="utf-8"))
    out = parse_baidu_plain(plain, start=date(2024,10,1), end=date(2024,10,5))
    ts = out["timeseries"]
    assert len(ts) == 5
    assert ts[0] == {"date":"2024-10-01","region":"CN","store":"baidu",
                     "metric":"search_index","value":100}
    assert ts[-1]["value"] == 180
