"""Load and normalize local JSON/CSV financial data."""

from __future__ import annotations

import csv
import json
from io import StringIO
from pathlib import Path
from typing import Any

from .models import FinancialRecord, LoadedFinancialData


FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "year": ("year", "fiscal_year", "fy", "date"),
    "revenue": ("revenue", "sales", "total_revenue"),
    "net_income": ("net_income", "netincome", "profit", "net_profit"),
    "shareholders_equity": ("shareholders_equity", "equity", "total_equity", "shareholder_equity"),
    "total_debt": ("total_debt", "debt", "interest_bearing_debt"),
    "depreciation": ("depreciation", "depreciation_expense"),
    "depletion": ("depletion",),
    "amortization": ("amortization", "amortisation"),
    "capital_expenditure": ("capital_expenditure", "capex", "capital_expenditures"),
    "current_assets": ("current_assets", "assets_current", "AssetsCurrent"),
    "current_liabilities": ("current_liabilities", "liabilities_current", "LiabilitiesCurrent"),
    "gross_profit": ("gross_profit",),
    "operating_income": ("operating_income", "ebit", "operating_profit"),
    "dividends_paid": ("dividends_paid", "dividends", "cash_dividends"),
    "share_repurchases": ("share_repurchases", "repurchases", "buybacks", "share_buybacks"),
    "market_cap": ("market_cap", "market_value", "marketcapitalization"),
}


def _canonicalize(value: str) -> str:
    return "".join(ch for ch in value.strip().lower() if ch.isalnum())


CANONICAL_LOOKUP: dict[str, str] = {
    _canonicalize(alias): field for field, aliases in FIELD_ALIASES.items() for alias in aliases
}


def _parse_number(raw: Any) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)

    text = str(raw).strip()
    if not text or text.lower() in {"na", "n/a", "null", "none", "-"}:
        return None

    negative = text.startswith("(") and text.endswith(")")
    cleaned = text.replace(",", "").replace("$", "").replace("%", "").strip("() ")
    try:
        value = float(cleaned)
    except ValueError:
        return None
    return -value if negative else value


def _normalize_row(row: dict[str, Any], warnings: list[str], row_index: int) -> FinancialRecord | None:
    normalized: dict[str, Any] = {}
    source_fields: dict[str, str] = {}
    unknown_fields: list[str] = []

    for key, value in row.items():
        canonical = CANONICAL_LOOKUP.get(_canonicalize(str(key)))
        if canonical is None:
            unknown_fields.append(str(key))
            continue
        normalized[canonical] = value
        source_fields[canonical] = str(key)

    raw_year = normalized.get("year")
    year_value = _parse_number(raw_year)
    if year_value is None:
        warnings.append(f"第 {row_index} 行缺少可识别的 year 字段，已跳过。")
        return None

    record = FinancialRecord(
        year=int(year_value),
        revenue=_parse_number(normalized.get("revenue")),
        net_income=_parse_number(normalized.get("net_income")),
        shareholders_equity=_parse_number(normalized.get("shareholders_equity")),
        total_debt=_parse_number(normalized.get("total_debt")),
        depreciation=_parse_number(normalized.get("depreciation")),
        depletion=_parse_number(normalized.get("depletion")),
        amortization=_parse_number(normalized.get("amortization")),
        capital_expenditure=_parse_number(normalized.get("capital_expenditure")),
        current_assets=_parse_number(normalized.get("current_assets")),
        current_liabilities=_parse_number(normalized.get("current_liabilities")),
        gross_profit=_parse_number(normalized.get("gross_profit")),
        operating_income=_parse_number(normalized.get("operating_income")),
        dividends_paid=_parse_number(normalized.get("dividends_paid")),
        share_repurchases=_parse_number(normalized.get("share_repurchases")),
        market_cap=_parse_number(normalized.get("market_cap")),
        source_fields=source_fields,
    )

    if unknown_fields:
        warnings.append(
            f"{record.year} 年存在未识别字段 {unknown_fields}，程序已忽略这些字段。"
        )
    return record


def _load_json(path: Path) -> tuple[str, str | None, list[dict[str, Any]], list[str]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    warnings: list[str] = []

    if isinstance(payload, list):
        return path.stem, None, payload, warnings

    if not isinstance(payload, dict):
        raise ValueError("JSON 文件必须是对象或年度记录数组。")

    company_name = str(payload.get("company_name") or payload.get("company") or path.stem)
    currency = payload.get("currency")
    records = payload.get("records")
    if not isinstance(records, list):
        raise ValueError("JSON 对象需要包含 records 数组。")
    return company_name, str(currency) if currency else None, records, warnings


def _load_csv(path: Path) -> tuple[str, str | None, list[dict[str, Any]], list[str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError("CSV 文件没有可读取的数据行。")
    return path.stem, None, rows, []


def _build_loaded_data(
    company_name: str,
    currency: str | None,
    rows: list[dict[str, Any]],
    warnings: list[str],
    source_path: str | None,
) -> LoadedFinancialData:
    normalized_records: list[FinancialRecord] = []
    seen_years: set[int] = set()
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            warnings.append(f"第 {index} 行不是对象结构，已跳过。")
            continue
        record = _normalize_row(row, warnings, index)
        if record is None:
            continue
        if record.year in seen_years:
            warnings.append(f"{record.year} 年数据重复，已使用后出现的记录覆盖前值。")
            normalized_records = [item for item in normalized_records if item.year != record.year]
        seen_years.add(record.year)
        normalized_records.append(record)

    normalized_records.sort(key=lambda item: item.year)
    if not normalized_records:
        raise ValueError("没有可用于分析的年度数据。")
    if len(normalized_records) < 2:
        warnings.append("仅有 1 个年度记录，多年度稳定性和留存收益分析会明显失真。")

    return LoadedFinancialData(
        company_name=company_name,
        currency=currency,
        records=normalized_records,
        warnings=warnings,
        source_path=source_path,
    )


def load_financial_data(path: str | Path) -> LoadedFinancialData:
    """Load local JSON or CSV financial data into normalized records."""

    source_path = Path(path)
    if not source_path.exists():
        raise FileNotFoundError(f"找不到输入文件: {source_path}")

    if source_path.suffix.lower() == ".json":
        company_name, currency, rows, warnings = _load_json(source_path)
    elif source_path.suffix.lower() == ".csv":
        company_name, currency, rows, warnings = _load_csv(source_path)
    else:
        raise ValueError("当前仅支持 .json 或 .csv 文件。")

    return _build_loaded_data(company_name, currency, rows, warnings, str(source_path))


def load_financial_data_from_text(
    content: str,
    input_name: str = "uploaded.json",
) -> LoadedFinancialData:
    """Load financial data from raw JSON/CSV text for web and API use."""

    suffix = Path(input_name).suffix.lower()
    warnings: list[str] = []
    if suffix == ".json":
        payload = json.loads(content)
        if isinstance(payload, list):
            company_name, currency, rows = Path(input_name).stem, None, payload
        elif isinstance(payload, dict):
            company_name = str(payload.get("company_name") or payload.get("company") or Path(input_name).stem)
            currency = str(payload["currency"]) if payload.get("currency") else None
            rows = payload.get("records")
            if not isinstance(rows, list):
                raise ValueError("JSON 对象需要包含 records 数组。")
        else:
            raise ValueError("JSON 文件必须是对象或年度记录数组。")
    elif suffix == ".csv":
        rows = list(csv.DictReader(StringIO(content)))
        if not rows:
            raise ValueError("CSV 文本没有可读取的数据行。")
        company_name, currency = Path(input_name).stem, None
    else:
        raise ValueError("网页输入当前仅支持 .json 或 .csv 文本。")

    return _build_loaded_data(company_name, currency, rows, warnings, input_name)
