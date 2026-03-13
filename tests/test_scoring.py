from __future__ import annotations

import unittest

from buffett_investor.metrics import calculate_debt_adjusted_roe, calculate_owner_earnings
from buffett_investor.models import FinancialRecord, LoadedFinancialData
from buffett_investor.scoring import evaluate_company


class ScoringTests(unittest.TestCase):
    def test_debt_adjusted_roe_penalizes_high_leverage(self) -> None:
        low_debt = calculate_debt_adjusted_roe(100, 500, 50)
        high_debt = calculate_debt_adjusted_roe(100, 500, 900)

        self.assertAlmostEqual(low_debt["roe"], 0.2)
        self.assertAlmostEqual(low_debt["adjusted_roe"], 0.2)
        self.assertLess(high_debt["adjusted_roe"], high_debt["roe"])

    def test_owner_earnings_formula(self) -> None:
        owner_earnings = calculate_owner_earnings(
            net_income=100,
            depreciation=10,
            depletion=None,
            amortization=5,
            capital_expenditure=20,
            working_capital_change=8,
        )
        self.assertEqual(owner_earnings, 87)

    def test_evaluate_company_handles_missing_market_cap(self) -> None:
        records = [
            FinancialRecord(
                year=2021,
                revenue=1000,
                net_income=100,
                shareholders_equity=700,
                total_debt=80,
                depreciation=20,
                capital_expenditure=30,
                current_assets=300,
                current_liabilities=100,
                gross_profit=450,
                operating_income=160,
            ),
            FinancialRecord(
                year=2022,
                revenue=1100,
                net_income=120,
                shareholders_equity=780,
                total_debt=70,
                depreciation=24,
                capital_expenditure=32,
                current_assets=320,
                current_liabilities=110,
                gross_profit=500,
                operating_income=180,
            ),
            FinancialRecord(
                year=2023,
                revenue=1250,
                net_income=135,
                shareholders_equity=860,
                total_debt=65,
                depreciation=25,
                capital_expenditure=36,
                current_assets=350,
                current_liabilities=120,
                gross_profit=575,
                operating_income=205,
            ),
        ]
        data = LoadedFinancialData(company_name="No Market Cap Co", currency="USD", records=records)
        result = evaluate_company(data)

        self.assertGreaterEqual(result.total_score, 55.0)
        value_creation = next(section for section in result.sections if section.name == "留存收益创造市值分析")
        self.assertIsNone(value_creation.passed)
        self.assertTrue(any("样本少于 5 年" in warning for warning in result.global_warnings))


if __name__ == "__main__":
    unittest.main()
