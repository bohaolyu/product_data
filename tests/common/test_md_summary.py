from scripts.common.md_summary import render_summary

def _sample_doc():
    return {
        "meta": {
            "generated_at":"2026-04-14T00:00:00+08:00","platform":"mobile",
            "date_range":{"start":"2024-10-01","end":"2024-10-03"},
            "regions":["CN","US"],"granularity":"daily",
            "sources_used":["sensor_tower","baidu_index","google_trends"],
            "schema_version":"1.0"},
        "product":{"name_input":"原神","name_cn":"原神","name_en":"Genshin Impact",
                   "mobile":{"ios_app_id":"1","google_play_id":"x","category":"Games"}},
        "timeseries":[
            {"date":"2024-10-01","region":"CN","store":"ios",
             "metric":"revenue_usd","value":100},
            {"date":"2024-10-02","region":"CN","store":"ios",
             "metric":"revenue_usd","value":200},
        ],
        "rankings":[
            {"date":"2024-10-01","region":"CN","store":"ios",
             "chart":"top_grossing_games","rank":3},
        ],
        "aggregates":{"by_month":[],"by_week":[],
                      "overall":[
                          {"region":"CN","store":"ios","metric":"revenue_usd",
                           "sum":300,"avg":150,"max":200,"min":100,"count":2}
                      ]},
        "warnings":[{"source":"douyin_index","level":"error","message":"expired"}],
    }

def test_render_contains_core_sections():
    md = render_summary(_sample_doc())
    assert "原神" in md
    assert "2024-10-01" in md and "2024-10-03" in md
    assert "top_grossing_games" in md or "畅销" in md
    assert "sum" not in md
    assert "douyin_index" in md or "抖音" in md
    assert "❌" in md or "expired" in md
