"""Text reporting for Buffett-style evaluation results."""

from __future__ import annotations

from typing import Iterable

from .models import EvaluationResult, SectionResult


def _status_text(passed: bool | None) -> str:
    if passed is True:
        return "达标"
    if passed is False:
        return "未达标"
    return "不具备可比性/证据不足"


def _bullet_lines(items: Iterable[str], prefix: str = "- ") -> list[str]:
    return [f"{prefix}{item}" for item in items]


def render_text_report(result: EvaluationResult) -> str:
    """Render a readable plain-text report."""

    lines: list[str] = []
    lines.append("公司长期投资评估报告")
    lines.append("=" * 30)
    lines.append(f"公司名称: {result.company_name}")
    lines.append(f"数据覆盖年份: {result.years[0]} - {result.years[-1]}")
    lines.append(f"总评分: {result.total_score:.2f}/100")
    lines.append(f"最终结论: {result.conclusion}")
    lines.append("")
    lines.append("巴菲特风格标准说明")
    lines.extend(_bullet_lines(result.buffett_principles))
    lines.append("")
    lines.append("方法说明与边界")
    lines.extend(_bullet_lines(result.methodology_notes))
    lines.append("")
    lines.append("关键指标摘要")
    for section in result.sections:
        lines.append(
            f"- {section.name}: {section.score:.2f}/{section.max_score:.0f} | {_status_text(section.passed)} | {section.summary}"
        )

    for index, section in enumerate(result.sections, start=1):
        lines.append("")
        lines.append(f"{index}. {section.name}")
        lines.append(f"评分: {section.score:.2f}/{section.max_score:.0f}")
        lines.append(f"是否达标: {_status_text(section.passed)}")
        lines.append("数据事实:")
        lines.extend(_bullet_lines(section.facts))
        lines.append("程序推断:")
        lines.extend(_bullet_lines(section.inference))
        lines.append("投资解释:")
        lines.extend(_bullet_lines(section.interpretation))
        if section.limitations:
            lines.append("局限与缺口:")
            lines.extend(_bullet_lines(section.limitations))

    lines.append("")
    lines.append("风险提示与数据局限")
    if result.global_warnings:
        lines.extend(_bullet_lines(result.global_warnings))
    else:
        lines.append("- 未发现额外的数据完整性警告。")
    lines.append("- 本报告基于输入数据静态计算，未考虑管理层质量、行业竞争格局、估值水平和宏观周期。")
    lines.append("- 若输入口径与财报原文不一致，结论会被直接扭曲。")

    return "\n".join(lines)
