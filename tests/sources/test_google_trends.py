from datetime import date
import pandas as pd
from scripts.sources.google_trends import fetch_google_trends

class FakeTrend:
    def __init__(self):
        self.payload_args = None
    def build_payload(self, kw_list, timeframe, geo):
        self.payload_args = {"kw": kw_list, "timeframe": timeframe, "geo": geo}
    def interest_over_time(self):
        idx = pd.to_datetime(["2024-10-01","2024-10-02"])
        return pd.DataFrame({"Genshin Impact":[60,80],"isPartial":[False,False]}, index=idx)

def test_fetch_google_trends_basic(mocker):
    mocker.patch("scripts.sources.google_trends._make_trendreq", return_value=FakeTrend())
    out = fetch_google_trends("Genshin Impact", regions=["US"],
                              start=date(2024,10,1), end=date(2024,10,2))
    assert len(out["timeseries"]) == 2
    r0 = out["timeseries"][0]
    assert r0["store"] == "google_trends"
    assert r0["metric"] == "search_index_relative"
    assert r0["region"] == "US"

def test_fetch_google_trends_cn_skipped(mocker):
    fake = FakeTrend()
    mocker.patch("scripts.sources.google_trends._make_trendreq", return_value=fake)
    out = fetch_google_trends("原神", regions=["CN"],
                              start=date(2024,10,1), end=date(2024,10,2))
    assert out["timeseries"] == []
    assert any("CN" in w["message"] for w in out["warnings"])
