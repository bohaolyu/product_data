"""Dataclasses for tidy records and a jsonschema validator for the full output doc."""
from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import date
from typing import Any, Literal, Optional

from jsonschema import validate as _jsonschema_validate

SCHEMA_VERSION = "1.0"

Store = Literal["ios","google_play","steamcharts","steam_store","vgi",
                "baidu","google_trends","douyin","feigua_bili","diandian"]
Chart = Literal["top_free_games","top_grossing_games",
                "steam_top_seller","vgi_wishlist_rank"]


@dataclass
class TimeseriesRecord:
    date: date
    region: str
    store: str
    metric: str
    value: float | int | None

    def to_dict(self) -> dict:
        d = asdict(self)
        d["date"] = self.date.isoformat()
        return d


@dataclass
class RankingRecord:
    date: date
    region: str
    store: str
    chart: str
    rank: int

    def to_dict(self) -> dict:
        d = asdict(self)
        d["date"] = self.date.isoformat()
        return d


@dataclass
class Warning_:
    source: str
    level: str
    message: str

    def to_dict(self) -> dict:
        return asdict(self)


_OUTPUT_SCHEMA: dict[str, Any] = {
    "type":"object",
    "required":["meta","product","timeseries","rankings","aggregates","warnings"],
    "properties":{
        "meta":{
            "type":"object",
            "required":["generated_at","platform","date_range","regions",
                        "granularity","sources_used","schema_version"],
            "properties":{
                "platform":{"enum":["mobile","pc"]},
                "schema_version":{"const": SCHEMA_VERSION},
            },
        },
        "product":{"type":"object","required":["name_input"]},
        "timeseries":{"type":"array"},
        "rankings":{"type":"array"},
        "aggregates":{"type":"object",
                      "required":["by_month","by_week","overall"]},
        "warnings":{"type":"array"},
    },
}


def validate_output(doc: dict) -> None:
    """Raise jsonschema.ValidationError if doc is malformed."""
    _jsonschema_validate(doc, _OUTPUT_SCHEMA)
