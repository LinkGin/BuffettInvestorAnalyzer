"""Minimal SEC client and lookup helpers for the Buffett analyzer."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import requests


DEFAULT_USER_AGENT = "BuffettInvestorAnalyzer/1.0 analyst@example.com"
CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache"
CACHE_TTL_SECONDS = 60 * 60 * 24
COMPANY_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
COMPANY_FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
ALLOWED_FORMS = {"10-K", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A"}
REVENUE_TAGS = (
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
    "SalesRevenueNet",
    "Revenues",
)
NET_INCOME_TAGS = ("NetIncomeLoss", "ProfitLoss")
OPERATING_INCOME_TAGS = ("OperatingIncomeLoss",)


@dataclass
class CompanyMatch:
    cik: str
    ticker: str
    title: str
    score: float


class SecClient:
    """Simple cached SEC JSON client."""

    def __init__(self, user_agent: str, cache_dir: Path = CACHE_DIR) -> None:
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": user_agent,
                "Accept-Encoding": "gzip, deflate",
                "Accept": "application/json, text/plain, */*",
            }
        )
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _cache_path(self, name: str) -> Path:
        safe_name = re.sub(r"[^a-zA-Z0-9_.-]+", "_", name)
        return self.cache_dir / safe_name

    def get_json(self, url: str, cache_name: str, ttl_seconds: int = CACHE_TTL_SECONDS) -> Any:
        cache_path = self._cache_path(cache_name)
        if cache_path.exists():
            age = time.time() - cache_path.stat().st_mtime
            if age <= ttl_seconds:
                return json.loads(cache_path.read_text(encoding="utf-8"))

        response = self.session.get(url, timeout=30)
        response.raise_for_status()
        payload = response.json()
        cache_path.write_text(json.dumps(payload), encoding="utf-8")
        return payload

    def get_company_directory(self) -> list[dict[str, Any]]:
        raw = self.get_json(COMPANY_TICKERS_URL, "company_tickers.json")
        if isinstance(raw, dict):
            return [raw[key] for key in sorted(raw.keys(), key=int)]
        return raw

    def get_company_facts(self, cik: str) -> dict[str, Any]:
        return self.get_json(COMPANY_FACTS_URL.format(cik=cik), f"companyfacts_{cik}.json")


def normalize_name(value: str) -> str:
    normalized = value.lower().strip()
    normalized = re.sub(r"[^\w\s]", " ", normalized)
    normalized = re.sub(
        r"\b(incorporated|inc|corp|corporation|co|company|holdings|holding|limited|ltd|plc)\b",
        " ",
        normalized,
    )
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized.strip()


def score_company_match(company_query: str, ticker_query: str, entry: dict[str, Any]) -> float:
    title = str(entry.get("title", ""))
    ticker = str(entry.get("ticker", ""))
    normalized_title = normalize_name(title)
    normalized_company_query = normalize_name(company_query)

    if ticker_query and ticker == ticker_query:
        return 1.0
    if title.lower() == company_query.lower():
        return 0.99
    if normalized_title == normalized_company_query:
        return 0.97
    if normalized_company_query and normalized_company_query in normalized_title:
        return 0.93
    return SequenceMatcher(None, normalized_company_query, normalized_title).ratio()


def find_company(companies: list[dict[str, Any]], query: str) -> CompanyMatch:
    query = query.strip()
    ticker_query = query.upper() if re.fullmatch(r"[A-Za-z.\-]{1,10}", query) else ""
    ranked = sorted(
        (
            CompanyMatch(
                cik=str(int(entry["cik_str"])).zfill(10),
                ticker=str(entry["ticker"]),
                title=str(entry["title"]),
                score=score_company_match(query, ticker_query, entry),
            )
            for entry in companies
        ),
        key=lambda item: item.score,
        reverse=True,
    )
    best = ranked[0]
    if best.score < 0.55:
        raise ValueError(f"未找到与“{query}”足够接近的 SEC 上市公司。")
    return best


def select_facts_series(facts: dict[str, Any], taxonomy: str, tags: tuple[str, ...]) -> list[dict[str, Any]]:
    namespace = facts.get("facts", {}).get(taxonomy, {})
    combined: list[dict[str, Any]] = []
    for tag in tags:
        tag_data = namespace.get(tag)
        if not tag_data:
            continue
        units = tag_data.get("units", {})
        for unit in ("USD", "USDm"):
            if unit in units:
                combined.extend(units[unit])
                break
    return combined
