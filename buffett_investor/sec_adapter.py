"""SEC public filing adapter for Buffett-style analysis."""

from __future__ import annotations

from datetime import date
from typing import Any

from .models import FinancialRecord, LoadedFinancialData
from .sec_client import (
    ALLOWED_FORMS,
    DEFAULT_USER_AGENT,
    NET_INCOME_TAGS,
    OPERATING_INCOME_TAGS,
    REVENUE_TAGS,
    SecClient,
    find_company,
    select_facts_series,
)


FLOW_TAGS: dict[str, tuple[str, tuple[str, ...]]] = {
    "revenue": ("us-gaap", REVENUE_TAGS),
    "net_income": ("us-gaap", NET_INCOME_TAGS),
    "depreciation": (
        "us-gaap",
        (
            "DepreciationDepletionAndAmortization",
            "DepreciationAmortizationAndAccretionNet",
            "Depreciation",
        ),
    ),
    "capital_expenditure": (
        "us-gaap",
        (
            "PaymentsToAcquirePropertyPlantAndEquipment",
            "PropertyPlantAndEquipmentCapitalExpendituresIncurredButNotYetPaid",
            "PropertyPlantAndEquipmentCapitalExpendituresIncurredButNotYetPaid1",
            "CapitalExpendituresIncurredButNotYetPaid",
        ),
    ),
    "gross_profit": ("us-gaap", ("GrossProfit",)),
    "operating_income": ("us-gaap", OPERATING_INCOME_TAGS),
    "dividends_paid": ("us-gaap", ("PaymentsOfDividends", "PaymentsOfDividendsCommonStock")),
    "share_repurchases": (
        "us-gaap",
        (
            "PaymentsForRepurchaseOfCommonStock",
            "CommonStockRepurchasedDuringPeriodValue",
        ),
    ),
}

INSTANT_TAGS: dict[str, tuple[str, tuple[str, ...]]] = {
    "shareholders_equity": (
        "us-gaap",
        (
            "StockholdersEquity",
            "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
        ),
    ),
    "current_assets": ("us-gaap", ("AssetsCurrent",)),
    "current_liabilities": ("us-gaap", ("LiabilitiesCurrent",)),
    # SEC companyfacts does not offer a clean historical market cap field.
    # EntityPublicFloat is used as a conservative proxy when available.
    "market_cap": ("dei", ("EntityPublicFloat",)),
    "total_debt_total": (
        "us-gaap",
        ("LongTermDebtAndCapitalLeaseObligations",),
    ),
    "debt_current": (
        "us-gaap",
        (
            "LongTermDebtAndCapitalLeaseObligationsCurrent",
            "LongTermDebtCurrent",
            "ShortTermBorrowings",
        ),
    ),
    "debt_noncurrent": (
        "us-gaap",
        (
            "LongTermDebtNoncurrent",
            "LongTermDebt",
        ),
    ),
}


def _fiscal_year(record: dict[str, Any]) -> int | None:
    fy = record.get("fy")
    if isinstance(fy, int):
        return fy
    if isinstance(fy, str) and fy.isdigit():
        return int(fy)
    end = record.get("end")
    if not end:
        return None
    try:
        return date.fromisoformat(str(end)).year
    except ValueError:
        return None


def _pick_annual_flow_records(records: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    by_year: dict[int, dict[str, Any]] = {}
    for record in records:
        form = record.get("form")
        fp = record.get("fp")
        start = record.get("start")
        end = record.get("end")
        if form not in ALLOWED_FORMS or fp != "FY" or not start or not end or record.get("val") is None:
            continue
        try:
            start_date = date.fromisoformat(str(start))
            end_date = date.fromisoformat(str(end))
        except ValueError:
            continue
        if (end_date - start_date).days < 330:
            continue
        year = _fiscal_year(record)
        if year is None:
            continue
        current = by_year.get(year)
        if current is None or str(record.get("filed", "")) > str(current.get("filed", "")):
            by_year[year] = record
    return by_year


def _pick_annual_instant_records(records: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    by_year: dict[int, dict[str, Any]] = {}
    for record in records:
        form = record.get("form")
        fp = record.get("fp")
        end = record.get("end")
        if form not in ALLOWED_FORMS or fp != "FY" or not end or record.get("val") is None:
            continue
        year = _fiscal_year(record)
        if year is None:
            continue
        current = by_year.get(year)
        if current is None or str(record.get("filed", "")) > str(current.get("filed", "")):
            by_year[year] = record
    return by_year


def _extract_series(
    facts: dict[str, Any],
    taxonomy: str,
    tags: tuple[str, ...],
    picker: Any,
) -> dict[int, float]:
    series = picker(select_facts_series(facts, taxonomy, tags))
    return {year: float(record["val"]) for year, record in series.items()}


def _build_total_debt_by_year(facts: dict[str, Any]) -> dict[int, float]:
    total = _extract_series(
        facts,
        *INSTANT_TAGS["total_debt_total"],
        picker=_pick_annual_instant_records,
    )
    current = _extract_series(
        facts,
        *INSTANT_TAGS["debt_current"],
        picker=_pick_annual_instant_records,
    )
    noncurrent = _extract_series(
        facts,
        *INSTANT_TAGS["debt_noncurrent"],
        picker=_pick_annual_instant_records,
    )
    all_years = set(total) | set(current) | set(noncurrent)
    total_debt: dict[int, float] = {}
    for year in all_years:
        if year in total:
            total_debt[year] = total[year]
        elif year in noncurrent and year in current:
            total_debt[year] = noncurrent[year] + current[year]
        elif year in noncurrent:
            total_debt[year] = noncurrent[year]
        elif year in current:
            total_debt[year] = current[year]
    return total_debt


def extract_sec_financial_records(facts: dict[str, Any], lookback_years: int = 10) -> tuple[list[FinancialRecord], list[str]]:
    """Map SEC companyfacts payload into normalized financial records."""

    annual_flow_values = {
        field: _extract_series(facts, taxonomy, tags, picker=_pick_annual_flow_records)
        for field, (taxonomy, tags) in FLOW_TAGS.items()
    }
    annual_instant_values = {
        field: _extract_series(facts, taxonomy, tags, picker=_pick_annual_instant_records)
        for field, (taxonomy, tags) in INSTANT_TAGS.items()
        if field not in {"total_debt_total", "debt_current", "debt_noncurrent"}
    }
    annual_instant_values["total_debt"] = _build_total_debt_by_year(facts)

    all_years = sorted(set().union(*annual_flow_values.values(), *annual_instant_values.values()))
    years = all_years[-lookback_years:]
    records: list[FinancialRecord] = []

    for year in years:
        records.append(
            FinancialRecord(
                year=year,
                revenue=annual_flow_values["revenue"].get(year),
                net_income=annual_flow_values["net_income"].get(year),
                shareholders_equity=annual_instant_values["shareholders_equity"].get(year),
                total_debt=annual_instant_values["total_debt"].get(year),
                depreciation=annual_flow_values["depreciation"].get(year),
                depletion=None,
                amortization=None,
                capital_expenditure=annual_flow_values["capital_expenditure"].get(year),
                current_assets=annual_instant_values["current_assets"].get(year),
                current_liabilities=annual_instant_values["current_liabilities"].get(year),
                gross_profit=annual_flow_values["gross_profit"].get(year),
                operating_income=annual_flow_values["operating_income"].get(year),
                dividends_paid=annual_flow_values["dividends_paid"].get(year),
                share_repurchases=annual_flow_values["share_repurchases"].get(year),
                market_cap=annual_instant_values["market_cap"].get(year),
            )
        )

    warnings: list[str] = []
    if any(record.market_cap is not None for record in records):
        warnings.append("SEC 适配层使用 EntityPublicFloat 近似 market_cap，这不是完整历史总市值。")
    else:
        warnings.append("SEC companyfacts 中未找到可用的市值代理字段，留存收益创造市值分析可能不可比。")
    warnings.append("SEC companyfacts 常将折旧、摊销、损耗合并披露；本适配层优先映射到 depreciation，并将 amortization/depletion 留空。")
    if any(record.total_debt is None for record in records):
        warnings.append("部分年度未能从 SEC 标签中重建总负债，ROE 质量修正可能偏乐观。")
    if any(record.capital_expenditure is None for record in records):
        warnings.append("部分年度缺少资本开支标签，股东盈余估算将受影响。")
    return records, warnings


def load_sec_financial_data(
    company_query: str,
    user_agent: str = DEFAULT_USER_AGENT,
    lookback_years: int = 10,
) -> LoadedFinancialData:
    """Fetch public SEC data and normalize it for Buffett-style analysis."""

    client = SecClient(user_agent=user_agent)
    companies = client.get_company_directory()
    company = find_company(companies, company_query)
    facts = client.get_company_facts(company.cik)
    records, warnings = extract_sec_financial_records(facts, lookback_years=lookback_years)
    if not records:
        raise ValueError("SEC 财报数据不足，无法提取可用于巴菲特风格分析的年度数据。")
    return LoadedFinancialData(
        company_name=f"{company.title} ({company.ticker})",
        currency="USD",
        records=records,
        warnings=warnings,
        source_path=f"SEC:{company.cik}",
    )
