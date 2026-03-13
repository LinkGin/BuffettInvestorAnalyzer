"""Financial metrics used by the Buffett-style rules engine."""

from __future__ import annotations

from math import isfinite
from statistics import pstdev
from typing import Any

from .models import FinancialRecord


def safe_divide(numerator: float | None, denominator: float | None) -> float | None:
    """Return numerator / denominator while protecting against missing or zero values."""

    if numerator is None or denominator in (None, 0):
        return None
    try:
        result = numerator / denominator
    except ZeroDivisionError:
        return None
    return result if isfinite(result) else None


def calculate_roe(net_income: float | None, shareholders_equity: float | None) -> float | None:
    """ROE = net income / shareholders' equity."""

    return safe_divide(net_income, shareholders_equity)


def calculate_debt_adjusted_roe(
    net_income: float | None,
    shareholders_equity: float | None,
    total_debt: float | None,
) -> dict[str, float | None]:
    """Adjust ROE quality when leverage appears to be doing the heavy lifting.

    Assumption:
    - Debt-to-equity <= 0.30 is treated as low leverage and receives no penalty.
    - Between 0.30 and 1.00 the leverage penalty rises gradually.
    - Above 1.00 we apply a stronger penalty, but never reduce the multiplier below 0.45.
    """

    roe = calculate_roe(net_income, shareholders_equity)
    debt_to_equity = safe_divide(total_debt, shareholders_equity)

    if roe is None:
        return {
            "roe": None,
            "debt_to_equity": debt_to_equity,
            "leverage_factor": None,
            "adjusted_roe": None,
        }

    leverage_factor = 1.0
    if debt_to_equity is not None:
        if debt_to_equity <= 0.30:
            leverage_factor = 1.0
        elif debt_to_equity <= 1.00:
            leverage_factor = max(0.75, 1.0 - (debt_to_equity - 0.30) * 0.25 / 0.70)
        else:
            leverage_factor = max(0.45, 0.75 - min(debt_to_equity - 1.00, 2.00) * 0.15)

    return {
        "roe": roe,
        "debt_to_equity": debt_to_equity,
        "leverage_factor": leverage_factor,
        "adjusted_roe": roe * leverage_factor,
    }


def calculate_working_capital(current_assets: float | None, current_liabilities: float | None) -> float | None:
    """Working capital = current assets - current liabilities."""

    if current_assets is None or current_liabilities is None:
        return None
    return current_assets - current_liabilities


def calculate_owner_earnings(
    net_income: float | None,
    depreciation: float | None,
    depletion: float | None,
    amortization: float | None,
    capital_expenditure: float | None,
    working_capital_change: float | None,
) -> float | None:
    """Estimate Buffett-style owner earnings.

    Formula:
    owner earnings = net income + depreciation + depletion + amortization
                     - capital expenditure - required working capital increase

    Approximation:
    - If depletion is unavailable we treat it as 0.
    - Required working capital increase is approximated by the year-over-year change in
      working capital. A negative change means capital was released back to the business.
    """

    if net_income is None or capital_expenditure is None:
        return None
    non_cash = (depreciation or 0.0) + (depletion or 0.0) + (amortization or 0.0)
    wc_change = working_capital_change or 0.0
    return net_income + non_cash - capital_expenditure - wc_change


def calculate_margin_ratios(record: FinancialRecord) -> dict[str, float | None]:
    """Calculate gross, operating, and net margin for one year."""

    return {
        "gross_margin": safe_divide(record.gross_profit, record.revenue),
        "operating_margin": safe_divide(record.operating_income, record.revenue),
        "net_margin": safe_divide(record.net_income, record.revenue),
    }


def calculate_retained_earnings_value_creation(records: list[FinancialRecord]) -> dict[str, Any]:
    """Estimate whether retained earnings created at least equivalent market value.

    Buybacks are subtracted together with dividends because they are cash returned to
    shareholders rather than capital kept inside the business. This follows the user's
    requested approximation and makes the retained-capital base more conservative.
    """

    usable = [
        item
        for item in records
        if item.net_income is not None and item.market_cap is not None
    ]
    if len(usable) < 2:
        return {
            "start_year": None,
            "end_year": None,
            "cumulative_retained_earnings": None,
            "market_cap_change": None,
            "value_creation_ratio": None,
            "comparable": False,
            "message": "缺少至少两个年度的净利润和市值数据，无法评估留存收益转化效率。",
        }

    start = usable[0]
    end = usable[-1]
    cumulative_retained = 0.0
    for record in usable:
        dividends = record.dividends_paid or 0.0
        buybacks = record.share_repurchases or 0.0
        cumulative_retained += (record.net_income or 0.0) - dividends - buybacks

    market_cap_change = (end.market_cap or 0.0) - (start.market_cap or 0.0)
    if cumulative_retained <= 0:
        return {
            "start_year": start.year,
            "end_year": end.year,
            "cumulative_retained_earnings": cumulative_retained,
            "market_cap_change": market_cap_change,
            "value_creation_ratio": None,
            "comparable": False,
            "message": "累计留存收益小于等于 0，该指标在此区间内不具备可比性。",
        }

    return {
        "start_year": start.year,
        "end_year": end.year,
        "cumulative_retained_earnings": cumulative_retained,
        "market_cap_change": market_cap_change,
        "value_creation_ratio": market_cap_change / cumulative_retained,
        "comparable": True,
        "message": "已按累计净利润减去分红与回购估算留存资本，再比较对应市值增量。",
    }


def average(values: list[float | None]) -> float | None:
    numeric = [item for item in values if item is not None]
    if not numeric:
        return None
    return sum(numeric) / len(numeric)


def stability(values: list[float | None]) -> float | None:
    numeric = [item for item in values if item is not None]
    if len(numeric) < 2:
        return None
    return pstdev(numeric)
