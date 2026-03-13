"""Transparent scoring engine for Buffett-style evaluation."""

from __future__ import annotations

from typing import Any

from .metrics import (
    average,
    calculate_debt_adjusted_roe,
    calculate_margin_ratios,
    calculate_owner_earnings,
    calculate_retained_earnings_value_creation,
    calculate_working_capital,
    safe_divide,
    stability,
)
from .models import EvaluationResult, FinancialRecord, LoadedFinancialData, SectionResult


def _format_pct(value: float | None) -> str:
    return "N/A" if value is None else f"{value * 100:.2f}%"


def _format_number(value: float | None) -> str:
    return "N/A" if value is None else f"{value:,.2f}"


def _score_band(value: float | None, bands: list[tuple[float, float]], default: float = 0.0) -> float:
    if value is None:
        return default
    for threshold, score in bands:
        if value >= threshold:
            return score
    return default


def _working_capital_changes(records: list[FinancialRecord]) -> list[float | None]:
    changes: list[float | None] = []
    previous: float | None = None
    for record in records:
        current = calculate_working_capital(record.current_assets, record.current_liabilities)
        if current is None or previous is None:
            changes.append(None)
        else:
            changes.append(current - previous)
        previous = current
    return changes


def _build_roe_section(records: list[FinancialRecord]) -> SectionResult:
    yearly = [
        calculate_debt_adjusted_roe(record.net_income, record.shareholders_equity, record.total_debt)
        for record in records
    ]
    roe_values = [item["roe"] for item in yearly]
    adjusted_roe_values = [item["adjusted_roe"] for item in yearly]
    dte_values = [item["debt_to_equity"] for item in yearly]
    leverage_factors = [item["leverage_factor"] for item in yearly]

    avg_adjusted_roe = average(adjusted_roe_values)
    roe_stability = stability(adjusted_roe_values)
    avg_debt_to_equity = average(dte_values)
    low_leverage_years = sum(1 for value in dte_values if value is not None and value <= 0.5)
    available_years = sum(1 for value in adjusted_roe_values if value is not None)

    score = 0.0
    score += _score_band(avg_adjusted_roe, [(0.20, 18), (0.15, 14), (0.12, 10), (0.08, 6), (0.00, 3)])
    if roe_stability is not None:
        if roe_stability <= 0.03:
            score += 6
        elif roe_stability <= 0.06:
            score += 4
        elif roe_stability <= 0.10:
            score += 2
    if available_years:
        leverage_ratio = low_leverage_years / available_years
        if leverage_ratio >= 0.8:
            score += 6
        elif leverage_ratio >= 0.6:
            score += 4
        elif leverage_ratio >= 0.4:
            score += 2

    passed = avg_adjusted_roe is not None and avg_adjusted_roe >= 0.12
    summary = (
        f"平均债务修正 ROE 为 {_format_pct(avg_adjusted_roe)}，"
        f"平均债务权益比为 {_format_number(avg_debt_to_equity)}。"
    )
    facts = [
        f"可计算 ROE 年数: {available_years}/{len(records)}",
        f"平均原始 ROE: {_format_pct(average(roe_values))}",
        f"平均债务修正 ROE: {_format_pct(avg_adjusted_roe)}",
        f"平均债务权益比: {_format_number(avg_debt_to_equity)}",
        f"ROE 波动(标准差): {_format_pct(roe_stability)}",
    ]
    inference = [
        "程序将高杠杆带来的 ROE 视为质量较低，因此使用 debt-to-equity 进行折扣修正。",
        (
            "多数年份负债较轻且修正后 ROE 仍高。"
            if low_leverage_years and available_years and low_leverage_years / available_years >= 0.6
            else "负债约束不够稳定，表面 ROE 可能部分依赖杠杆。"
        ),
    ]
    interpretation = [
        "巴菲特风格更看重不用高杠杆也能长期赚取高回报的企业。",
        (
            "这一项基本符合长期持有筛选标准。"
            if passed
            else "这一项未充分体现“低负债高回报”的特征。"
        ),
    ]
    limitations: list[str] = []
    if available_years < max(3, len(records) // 2):
        limitations.append("ROE 所需的净利润或净资产数据缺失较多，可信度下降。")
    if any(value is None for value in dte_values):
        limitations.append("部分年份缺少总负债或净资产，债务修正仅能基于不完整样本。")

    return SectionResult(
        name="ROE 分析",
        score=round(score, 2),
        max_score=30.0,
        passed=passed,
        summary=summary,
        facts=facts,
        inference=inference,
        interpretation=interpretation,
        metrics={
            "average_roe": average(roe_values),
            "average_adjusted_roe": avg_adjusted_roe,
            "average_debt_to_equity": avg_debt_to_equity,
            "average_leverage_factor": average(leverage_factors),
            "roe_stability": roe_stability,
        },
        limitations=limitations,
    )


def _build_owner_earnings_section(records: list[FinancialRecord]) -> SectionResult:
    wc_changes = _working_capital_changes(records)
    yearly_owner_earnings: list[float | None] = []
    oe_margin_values: list[float | None] = []
    oe_to_income_values: list[float | None] = []

    for record, wc_change in zip(records, wc_changes):
        owner_earnings = calculate_owner_earnings(
            record.net_income,
            record.depreciation,
            record.depletion,
            record.amortization,
            record.capital_expenditure,
            wc_change,
        )
        yearly_owner_earnings.append(owner_earnings)
        oe_margin_values.append(safe_divide(owner_earnings, record.revenue))
        oe_to_income_values.append(safe_divide(owner_earnings, record.net_income))

    available_years = sum(1 for value in yearly_owner_earnings if value is not None)
    positive_years = sum(1 for value in yearly_owner_earnings if value is not None and value > 0)
    avg_oe_margin = average(oe_margin_values)

    comparable_quality = [
        value
        for value, record in zip(oe_to_income_values, records)
        if value is not None and (record.net_income or 0) > 0
    ]
    avg_quality = average(comparable_quality)

    score = 0.0
    if available_years:
        positive_ratio = positive_years / available_years
        if positive_ratio >= 0.9:
            score += 10
        elif positive_ratio >= 0.7:
            score += 7
        elif positive_ratio >= 0.5:
            score += 4
    score += _score_band(avg_oe_margin, [(0.12, 7), (0.08, 5), (0.05, 3), (0.00, 1)])
    if avg_quality is not None:
        if 0.80 <= avg_quality <= 1.20:
            score += 8
        elif 0.60 <= avg_quality <= 1.35:
            score += 6
        elif 0.40 <= avg_quality <= 1.60:
            score += 3

    passed = available_years >= 3 and positive_years / max(available_years, 1) >= 0.7 and (avg_quality or 0) >= 0.6
    summary = (
        f"平均股东盈余率为 {_format_pct(avg_oe_margin)}，"
        f"{positive_years}/{available_years} 个可计算年份股东盈余为正。"
    )
    facts = [
        f"可计算股东盈余年数: {available_years}/{len(records)}",
        f"平均股东盈余: {_format_number(average(yearly_owner_earnings))}",
        f"平均股东盈余率(股东盈余/营收): {_format_pct(avg_oe_margin)}",
        f"股东盈余/净利润平均值: {_format_number(avg_quality)}",
    ]
    inference = [
        "程序用营运资本同比变化近似“额外必需营运资本增加”，这是简化估算，不等于完整现金流重建。",
        (
            "股东盈余长期为正，且与净利润接近，说明会计利润转化为真实可分配现金的质量较好。"
            if passed
            else "股东盈余与净利润偏离较大，或长期为负，说明利润现金含量一般。"
        ),
    ]
    interpretation = [
        "巴菲特更关注企业真正能留给股东的现金创造力，而不是单纯账面利润。",
        "这一项用于辅助判断盈利质量，不能替代对资本开支结构和现金流量表的逐项研究。",
    ]
    limitations: list[str] = []
    if any(record.capital_expenditure is None for record in records):
        limitations.append("部分年份缺少资本开支数据，股东盈余无法完整计算。")
    if any(record.current_assets is None or record.current_liabilities is None for record in records):
        limitations.append("部分年份缺少流动资产或流动负债，营运资本增量采用了不完整样本。")
    if any(record.depletion is None for record in records):
        limitations.append("损耗字段缺失时按 0 处理或并入折旧摊销，属于近似估算。")

    return SectionResult(
        name="股东盈余分析",
        score=round(score, 2),
        max_score=25.0,
        passed=passed,
        summary=summary,
        facts=facts,
        inference=inference,
        interpretation=interpretation,
        metrics={
            "average_owner_earnings": average(yearly_owner_earnings),
            "average_owner_earnings_margin": avg_oe_margin,
            "average_owner_earnings_quality_ratio": avg_quality,
            "positive_owner_earnings_years": positive_years,
        },
        limitations=limitations,
    )


def _margin_score(value: float | None, strong: float, medium: float, weak: float, max_score: float) -> float:
    if value is None:
        return 0.0
    if value >= strong:
        return max_score
    if value >= medium:
        return max_score * 0.7
    if value >= weak:
        return max_score * 0.4
    if value > 0:
        return max_score * 0.2
    return 0.0


def _build_margin_section(records: list[FinancialRecord]) -> SectionResult:
    margin_sets = [calculate_margin_ratios(record) for record in records]
    gross_values = [item["gross_margin"] for item in margin_sets]
    operating_values = [item["operating_margin"] for item in margin_sets]
    net_values = [item["net_margin"] for item in margin_sets]

    avg_gross = average(gross_values)
    avg_operating = average(operating_values)
    avg_net = average(net_values)
    gross_stability = stability(gross_values)
    operating_stability = stability(operating_values)
    net_stability = stability(net_values)

    score = 0.0
    score += _margin_score(avg_gross, strong=0.40, medium=0.30, weak=0.20, max_score=7)
    score += _margin_score(avg_operating, strong=0.18, medium=0.12, weak=0.08, max_score=8)
    score += _margin_score(avg_net, strong=0.15, medium=0.10, weak=0.05, max_score=6)

    stability_points = 0.0
    comparable_stability = [value for value in (gross_stability, operating_stability, net_stability) if value is not None]
    avg_stability = average(comparable_stability)
    if avg_stability is not None:
        if avg_stability <= 0.03:
            stability_points = 4
        elif avg_stability <= 0.06:
            stability_points = 3
        elif avg_stability <= 0.10:
            stability_points = 1.5
    score += stability_points

    passed = (avg_operating or 0) >= 0.12 and (avg_net or 0) >= 0.10 and (avg_stability or 1) <= 0.06
    summary = (
        f"平均毛利率 {_format_pct(avg_gross)}，平均营业利润率 {_format_pct(avg_operating)}，"
        f"平均净利率 {_format_pct(avg_net)}。"
    )
    facts = [
        f"毛利率均值: {_format_pct(avg_gross)}",
        f"营业利润率均值: {_format_pct(avg_operating)}",
        f"净利率均值: {_format_pct(avg_net)}",
        f"利润率平均波动(标准差): {_format_pct(avg_stability)}",
    ]
    inference = [
        "程序将多年度平均值和波动程度一起纳入评分，避免被单一年份高利润率误导。",
        (
            "利润率水平较高且波动较小，具备一定护城河特征。"
            if passed
            else "利润率水平或稳定性不足，竞争优势的持续性仍需谨慎验证。"
        ),
    ]
    interpretation = [
        "高且稳定的利润率常对应品牌、网络效应、成本优势或转换成本等护城河。",
        "利润率分析只反映结果，不直接证明护城河来源，仍需结合行业结构判断。",
    ]
    limitations: list[str] = []
    if any(record.gross_profit is None for record in records):
        limitations.append("部分年份缺少 gross_profit，毛利率样本不完整。")
    if any(record.operating_income is None for record in records):
        limitations.append("部分年份缺少 operating_income，营业利润率样本不完整。")
    if any(record.revenue is None for record in records):
        limitations.append("部分年份缺少 revenue，多个利润率指标无法计算。")

    return SectionResult(
        name="利润率分析",
        score=round(score, 2),
        max_score=25.0,
        passed=passed,
        summary=summary,
        facts=facts,
        inference=inference,
        interpretation=interpretation,
        metrics={
            "average_gross_margin": avg_gross,
            "average_operating_margin": avg_operating,
            "average_net_margin": avg_net,
            "margin_stability": avg_stability,
        },
        limitations=limitations,
    )


def _build_value_creation_section(records: list[FinancialRecord]) -> SectionResult:
    result = calculate_retained_earnings_value_creation(records)
    ratio = result["value_creation_ratio"]
    comparable = result["comparable"]

    if comparable:
        score = _score_band(ratio, [(1.50, 20), (1.00, 17), (0.75, 13), (0.50, 9), (0.10, 5), (0.00, 3)])
        passed = ratio is not None and ratio >= 1.0
    elif result["cumulative_retained_earnings"] is not None:
        score = 8.0
        passed = None
    else:
        score = 5.0
        passed = None

    summary = (
        f"{result['start_year']} 至 {result['end_year']} 年累计留存收益为 "
        f"{_format_number(result['cumulative_retained_earnings'])}，"
        f"同期市值增量为 {_format_number(result['market_cap_change'])}。"
    )
    facts = [
        f"分析区间: {result['start_year']} - {result['end_year']}",
        f"累计留存收益: {_format_number(result['cumulative_retained_earnings'])}",
        f"市值增量: {_format_number(result['market_cap_change'])}",
        f"留存收益转化效率: {_format_number(ratio)}",
    ]
    inference = [
        result["message"],
        (
            "市场对企业留存资本的再投资效果给出了至少 1:1 的价值反馈。"
            if passed is True
            else "留存资本未明显转化为同等市值增长，资本配置效率需进一步核实。"
        ),
    ]
    interpretation = [
        "这项规则用于检查管理层留在企业内部的每 1 单位资本，是否大致创造了至少 1 单位市值。",
        "市值受估值周期影响很大，因此这是“结果验证”而不是纯经营能力证明。",
    ]
    limitations: list[str] = []
    if passed is None:
        limitations.append("该项结果只能做弱提示，不能作为明确正负结论。")
    if any(record.share_repurchases is None for record in records):
        limitations.append("部分年份缺少回购数据，留存收益估算可能偏乐观。")

    return SectionResult(
        name="留存收益创造市值分析",
        score=round(score, 2),
        max_score=20.0,
        passed=passed,
        summary=summary,
        facts=facts,
        inference=inference,
        interpretation=interpretation,
        metrics=result,
        limitations=limitations,
    )


def evaluate_company(financial_data: LoadedFinancialData) -> EvaluationResult:
    """Evaluate a company using Buffett-style rules and a transparent point system."""

    records = financial_data.records
    sections = [
        _build_roe_section(records),
        _build_owner_earnings_section(records),
        _build_margin_section(records),
        _build_value_creation_section(records),
    ]

    total_score = round(sum(section.score for section in sections), 2)
    if total_score >= 75:
        conclusion = "适合长期关注"
    elif total_score >= 55:
        conclusion = "谨慎观察"
    else:
        conclusion = "不符合长期持有标准"

    global_warnings = list(financial_data.warnings)
    if len(records) < 5:
        global_warnings.append("样本少于 5 年，多年度稳定性判断参考价值有限。")

    buffett_principles = [
        "重视低负债条件下的 ROE 质量，而不是只看 EPS 增长。",
        "用股东盈余而不是会计利润近似衡量企业真正能留给股东的现金。",
        "偏好多年高且稳定的利润率企业，以寻找护城河迹象。",
        "考察留存收益是否有效转化为市值增长，以检查资本配置质量。",
    ]
    methodology_notes = [
        "程序输出是基于历史财务规则的辅助判断，不构成绝对投资建议。",
        "股东盈余、必需营运资本增加、留存收益转化效率均属于近似估算。",
        "缺失字段、会计口径差异、回购价格、行业周期和估值波动都会影响结果。",
    ]

    return EvaluationResult(
        company_name=financial_data.company_name,
        currency=financial_data.currency,
        years=[record.year for record in records],
        total_score=total_score,
        conclusion=conclusion,
        sections=sections,
        global_warnings=global_warnings,
        buffett_principles=buffett_principles,
        methodology_notes=methodology_notes,
    )
