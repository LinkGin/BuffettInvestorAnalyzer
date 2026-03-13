#!/usr/bin/env python3
"""CLI entry point for Buffett-style long-term investment evaluation."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from buffett_investor import (
    evaluate_company,
    load_financial_data,
    load_sec_financial_data,
    loaded_data_to_dict,
    render_text_report,
)
from buffett_investor.sec_client import DEFAULT_USER_AGENT


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="读取本地数据或自动抓取 SEC 财报数据，并输出巴菲特风格的长期投资评估报告。"
    )
    parser.add_argument("input_file", nargs="?", help="本地 JSON 或 CSV 财务数据文件路径")
    parser.add_argument(
        "--sec-company",
        help="公司名称或美股代码；传入后会通过 SEC companyfacts 自动抓取公开财务数据",
    )
    parser.add_argument(
        "--user-agent",
        default=DEFAULT_USER_AGENT,
        help="访问 SEC 时使用的 User-Agent；建议改成包含联系方式的自定义值",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="将文本报告写入指定文件；不传则直接输出到终端",
    )
    parser.add_argument(
        "--export-normalized",
        help="将标准化后的财务数据导出为 JSON 文件，便于复盘或后续二次分析",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if bool(args.input_file) == bool(args.sec_company):
        parser.error("请在本地文件输入和 --sec-company 之间二选一。")

    try:
        if args.sec_company:
            data = load_sec_financial_data(args.sec_company, user_agent=args.user_agent)
        else:
            data = load_financial_data(args.input_file)
        result = evaluate_company(data)
        report = render_text_report(result)
    except FileNotFoundError as exc:
        print(f"输入错误: {exc}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"数据错误: {exc}", file=sys.stderr)
        return 3
    except Exception as exc:  # pragma: no cover - top-level guard for CLI usability
        print(f"程序异常: {exc}", file=sys.stderr)
        return 1

    if args.output:
        output_path = Path(args.output)
        output_path.write_text(report, encoding="utf-8")
        print(f"报告已写入: {output_path}")
    else:
        print(report)
    if args.export_normalized:
        normalized_path = Path(args.export_normalized)
        normalized_payload = json.dumps(loaded_data_to_dict(data), ensure_ascii=False, indent=2)
        normalized_path.write_text(normalized_payload, encoding="utf-8")
        print(f"标准化数据已写入: {normalized_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
