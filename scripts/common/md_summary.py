"""Render a compact Markdown summary of the output doc for LLM consumption."""
from __future__ import annotations

from typing import Any


def _fmt_num(v: float | int | None) -> str:
    if v is None:
        return "—"
    if isinstance(v, float) and v != int(v):
        return f"{v:,.2f}"
    return f"{int(v):,}"


def render_summary(doc: dict) -> str:
    meta = doc["meta"]
    prod = doc["product"]
    name = prod.get("name_cn") or prod.get("name_input")
    rng = meta["date_range"]
    lines: list[str] = []
    lines.append(f"# {name} 竞品数据摘要 ({rng['start']} ~ {rng['end']})")
    lines.append("")
    lines.append(f"- 平台: {meta['platform']}")
    lines.append(f"- 地区: {', '.join(meta['regions'])}")
    lines.append(f"- 数据源: {', '.join(meta['sources_used'])}")
    lines.append(f"- 生成时间: {meta['generated_at']}")
    lines.append("")

    overall = doc["aggregates"]["overall"]
    if overall:
        lines.append("## 核心指标(全区间)")
        lines.append("")
        lines.append("| 区域 | 渠道 | 指标 | 合计 | 均值 | 最大 | 最小 |")
        lines.append("|---|---|---|---|---|---|---|")
        for r in overall:
            lines.append(
                f"| {r['region']} | {r['store']} | {r['metric']} | "
                f"{_fmt_num(r['sum'])} | {_fmt_num(r['avg'])} | "
                f"{_fmt_num(r['max'])} | {_fmt_num(r['min'])} |"
            )
        lines.append("")

    if doc["rankings"]:
        lines.append("## 榜单表现")
        lines.append("")
        by_chart: dict[tuple, list[int]] = {}
        for r in doc["rankings"]:
            k = (r["region"], r["store"], r["chart"])
            by_chart.setdefault(k, []).append(r["rank"])
        for (region, store, chart), ranks in by_chart.items():
            best = min(ranks)
            avg = sum(ranks) / len(ranks)
            lines.append(f"- {region} {store} {chart}: 最高 #{best},均值 #{avg:.1f}"
                         f"(共 {len(ranks)} 个数据点)")
        lines.append("")

    if doc["warnings"]:
        lines.append("## 数据获取异常")
        lines.append("")
        for w in doc["warnings"]:
            icon = "❌" if w["level"] == "error" else "⚠️"
            lines.append(f"- {icon} **{w['source']}**: {w['message']}")
        lines.append("")
    else:
        lines.append("## 数据获取状态: ✅ 所有数据源正常")
        lines.append("")

    return "\n".join(lines)
