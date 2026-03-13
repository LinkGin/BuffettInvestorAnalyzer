from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from buffett_investor.sec_adapter import extract_sec_financial_records, load_sec_financial_data


def _annual_flow(val: float, fy: int, filed: str) -> dict:
    return {
        "start": f"{fy - 1}-01-01",
        "end": f"{fy - 1}-12-31",
        "val": val,
        "fy": fy,
        "fp": "FY",
        "form": "10-K",
        "filed": filed,
    }


def _annual_instant(val: float, fy: int, filed: str, end: str | None = None) -> dict:
    return {
        "end": end or f"{fy - 1}-12-31",
        "val": val,
        "fy": fy,
        "fp": "FY",
        "form": "10-K",
        "filed": filed,
    }


class SecAdapterTests(unittest.TestCase):
    def test_extract_sec_financial_records_maps_common_tags(self) -> None:
        facts = {
            "facts": {
                "us-gaap": {
                    "Revenues": {"units": {"USD": [_annual_flow(1000, 2024, "2025-02-01")]}},
                    "NetIncomeLoss": {"units": {"USD": [_annual_flow(150, 2024, "2025-02-01")]}},
                    "StockholdersEquity": {"units": {"USD": [_annual_instant(900, 2024, "2025-02-01")]}},
                    "LongTermDebtCurrent": {"units": {"USD": [_annual_instant(40, 2024, "2025-02-01")]}},
                    "LongTermDebtNoncurrent": {"units": {"USD": [_annual_instant(160, 2024, "2025-02-01")]}},
                    "DepreciationDepletionAndAmortization": {
                        "units": {"USD": [_annual_flow(30, 2024, "2025-02-01")]}
                    },
                    "PaymentsToAcquirePropertyPlantAndEquipment": {
                        "units": {"USD": [_annual_flow(25, 2024, "2025-02-01")]}
                    },
                    "AssetsCurrent": {"units": {"USD": [_annual_instant(300, 2024, "2025-02-01")]}},
                    "LiabilitiesCurrent": {"units": {"USD": [_annual_instant(120, 2024, "2025-02-01")]}},
                    "GrossProfit": {"units": {"USD": [_annual_flow(520, 2024, "2025-02-01")]}},
                    "OperatingIncomeLoss": {"units": {"USD": [_annual_flow(210, 2024, "2025-02-01")]}},
                    "PaymentsOfDividends": {"units": {"USD": [_annual_flow(20, 2024, "2025-02-01")]}},
                    "PaymentsForRepurchaseOfCommonStock": {
                        "units": {"USD": [_annual_flow(10, 2024, "2025-02-01")]}
                    },
                },
                "dei": {
                    "EntityPublicFloat": {"units": {"USD": [_annual_instant(2500, 2024, "2025-02-01", "2024-06-30")]}}
                },
            }
        }

        records, warnings = extract_sec_financial_records(facts)

        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record.year, 2024)
        self.assertEqual(record.revenue, 1000.0)
        self.assertEqual(record.total_debt, 200.0)
        self.assertEqual(record.market_cap, 2500.0)
        self.assertTrue(any("EntityPublicFloat" in warning for warning in warnings))

    @patch("buffett_investor.sec_adapter.SecClient")
    @patch("buffett_investor.sec_adapter.find_company")
    def test_load_sec_financial_data_uses_sec_client(self, mock_find_company: MagicMock, mock_client_cls: MagicMock) -> None:
        mock_client = MagicMock()
        mock_client_cls.return_value = mock_client
        mock_client.get_company_directory.return_value = [{"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."}]
        mock_find_company.return_value = MagicMock(cik="0000320193", ticker="AAPL", title="Apple Inc.")
        mock_client.get_company_facts.return_value = {
            "facts": {
                "us-gaap": {
                    "Revenues": {
                        "units": {
                            "USD": [
                                _annual_flow(1000, 2023, "2024-02-01"),
                                _annual_flow(1100, 2024, "2025-02-01"),
                            ]
                        }
                    },
                    "NetIncomeLoss": {
                        "units": {
                            "USD": [
                                _annual_flow(120, 2023, "2024-02-01"),
                                _annual_flow(140, 2024, "2025-02-01"),
                            ]
                        }
                    },
                    "StockholdersEquity": {
                        "units": {
                            "USD": [
                                _annual_instant(800, 2023, "2024-02-01"),
                                _annual_instant(900, 2024, "2025-02-01"),
                            ]
                        }
                    },
                },
                "dei": {},
            }
        }

        data = load_sec_financial_data("Apple", user_agent="TestAgent/1.0 test@example.com")

        self.assertEqual(data.company_name, "Apple Inc. (AAPL)")
        self.assertEqual([record.year for record in data.records], [2023, 2024])
        mock_client_cls.assert_called_once()
        mock_client.get_company_facts.assert_called_once_with("0000320193")


if __name__ == "__main__":
    unittest.main()
