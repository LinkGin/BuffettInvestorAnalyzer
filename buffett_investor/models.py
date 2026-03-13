"""Data models for Buffett-style investment analysis."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class FinancialRecord:
    """One fiscal year's normalized financial data."""

    year: int
    revenue: float | None = None
    net_income: float | None = None
    shareholders_equity: float | None = None
    total_debt: float | None = None
    depreciation: float | None = None
    depletion: float | None = None
    amortization: float | None = None
    capital_expenditure: float | None = None
    current_assets: float | None = None
    current_liabilities: float | None = None
    gross_profit: float | None = None
    operating_income: float | None = None
    dividends_paid: float | None = None
    share_repurchases: float | None = None
    market_cap: float | None = None
    source_fields: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class LoadedFinancialData:
    """Input payload after normalization."""

    company_name: str
    currency: str | None
    records: list[FinancialRecord]
    warnings: list[str] = field(default_factory=list)
    source_path: str | None = None


@dataclass(slots=True)
class SectionResult:
    """Scored evaluation section."""

    name: str
    score: float
    max_score: float
    passed: bool | None
    summary: str
    facts: list[str]
    inference: list[str]
    interpretation: list[str]
    metrics: dict[str, Any]
    limitations: list[str] = field(default_factory=list)


@dataclass(slots=True)
class EvaluationResult:
    """Full company evaluation output."""

    company_name: str
    currency: str | None
    years: list[int]
    total_score: float
    conclusion: str
    sections: list[SectionResult]
    global_warnings: list[str]
    buffett_principles: list[str]
    methodology_notes: list[str]
