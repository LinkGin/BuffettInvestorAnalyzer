"""Serialization helpers for CLI export and web responses."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from .models import EvaluationResult, LoadedFinancialData, SectionResult


def loaded_data_to_dict(data: LoadedFinancialData) -> dict[str, Any]:
    """Serialize normalized input data into a stable JSON-friendly structure."""

    return {
        "company_name": data.company_name,
        "currency": data.currency,
        "warnings": data.warnings,
        "source_path": data.source_path,
        "records": [asdict(record) for record in data.records],
    }


def section_to_dict(section: SectionResult) -> dict[str, Any]:
    return {
        "name": section.name,
        "score": section.score,
        "max_score": section.max_score,
        "passed": section.passed,
        "summary": section.summary,
        "facts": section.facts,
        "inference": section.inference,
        "interpretation": section.interpretation,
        "metrics": section.metrics,
        "limitations": section.limitations,
    }


def evaluation_result_to_dict(result: EvaluationResult) -> dict[str, Any]:
    """Serialize evaluation result into a JSON-friendly structure."""

    return {
        "company_name": result.company_name,
        "currency": result.currency,
        "years": result.years,
        "total_score": result.total_score,
        "conclusion": result.conclusion,
        "sections": [section_to_dict(section) for section in result.sections],
        "global_warnings": result.global_warnings,
        "buffett_principles": result.buffett_principles,
        "methodology_notes": result.methodology_notes,
    }
