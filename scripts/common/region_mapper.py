"""Map Chinese region names / ISO codes and declare per-region store sets."""

_CN_TO_ISO = {
    "中国": "CN", "中国大陆": "CN",
    "美国": "US",
    "日本": "JP",
    "韩国": "KR",
    "台湾": "TW", "中国台湾": "TW",
    "香港": "HK", "中国香港": "HK",
    "英国": "GB",
    "德国": "DE",
    "法国": "FR",
    "加拿大": "CA",
    "澳大利亚": "AU",
    "新加坡": "SG",
    "泰国": "TH",
    "越南": "VN",
    "印尼": "ID", "印度尼西亚": "ID",
    "马来西亚": "MY",
    "菲律宾": "PH",
    "印度": "IN",
    "巴西": "BR",
    "墨西哥": "MX",
    "俄罗斯": "RU",
}

_ISO2_SET = set(_CN_TO_ISO.values()) | {"ES", "IT", "NL", "SE", "PL", "TR"}


def to_iso(region: str) -> str:
    """Accept a Chinese name or ISO-3166 alpha-2 code; return uppercase ISO."""
    if not region:
        raise ValueError("Empty region")
    s = region.strip()
    if s.upper() in _ISO2_SET:
        return s.upper()
    if s in _CN_TO_ISO:
        return _CN_TO_ISO[s]
    raise ValueError(f"Unknown region: {region!r}")


def stores_for_region(region: str) -> list[str]:
    """China is iOS-only; all other regions include both iOS and Google Play."""
    iso = to_iso(region)
    return ["ios"] if iso == "CN" else ["ios", "google_play"]
