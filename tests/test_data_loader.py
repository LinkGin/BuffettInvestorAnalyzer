from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from buffett_investor.data_loader import load_financial_data, load_financial_data_from_text


class DataLoaderTests(unittest.TestCase):
    def test_load_csv_with_aliases_and_missing_values(self) -> None:
        csv_content = "\n".join(
            [
                "fy,sales,profit,equity,debt,capex,AssetsCurrent,LiabilitiesCurrent,ebit,buybacks,marketcapitalization",
                "2023,1000,120,800,100,35,300,120,150,10,2000",
                "2024,1100,130,860,90,40,320,130,160,,2300",
            ]
        )
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "sample.csv"
            path.write_text(csv_content, encoding="utf-8")
            data = load_financial_data(path)

        self.assertEqual(data.records[0].year, 2023)
        self.assertEqual(data.records[0].revenue, 1000.0)
        self.assertEqual(data.records[0].net_income, 120.0)
        self.assertEqual(data.records[0].shareholders_equity, 800.0)
        self.assertEqual(data.records[0].total_debt, 100.0)
        self.assertEqual(data.records[0].capital_expenditure, 35.0)
        self.assertEqual(data.records[0].current_assets, 300.0)
        self.assertIsNone(data.records[1].share_repurchases)

    def test_duplicate_year_keeps_latest_record(self) -> None:
        json_content = """
        {
          "company_name": "Test Co",
          "records": [
            {"year": 2024, "revenue": 1000, "net_income": 100},
            {"year": 2024, "revenue": 1200, "net_income": 150}
          ]
        }
        """
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "sample.json"
            path.write_text(json_content, encoding="utf-8")
            data = load_financial_data(path)

        self.assertEqual(len(data.records), 1)
        self.assertEqual(data.records[0].revenue, 1200.0)
        self.assertTrue(any("数据重复" in warning for warning in data.warnings))

    def test_load_from_text_supports_json(self) -> None:
        content = """
        {
          "company_name": "Text Co",
          "currency": "USD",
          "records": [
            {"year": 2023, "revenue": 1000, "net_income": 100},
            {"year": 2024, "revenue": 1100, "net_income": 120}
          ]
        }
        """
        data = load_financial_data_from_text(content, "text_company.json")

        self.assertEqual(data.company_name, "Text Co")
        self.assertEqual(data.currency, "USD")
        self.assertEqual([item.year for item in data.records], [2023, 2024])
        self.assertEqual(data.source_path, "text_company.json")


if __name__ == "__main__":
    unittest.main()
