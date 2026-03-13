#!/usr/bin/env python3
"""Native Qt desktop application for the Buffett Investor Analyzer."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import requests
from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtGui import QAction, QColor, QBrush, QFont
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QSplitter,
    QStatusBar,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
    QProgressBar,
)

from buffett_investor import (
    evaluate_company,
    evaluation_result_to_dict,
    load_financial_data_from_text,
    load_sec_financial_data,
    loaded_data_to_dict,
    render_text_report,
)
from buffett_investor.sec_client import DEFAULT_USER_AGENT


LOCAL_SAMPLE = json.dumps(
    {
        "company_name": "原生桌面示例消费企业",
        "currency": "CNY",
        "records": [
            {
                "year": 2021,
                "revenue": 1195,
                "net_income": 182,
                "shareholders_equity": 1085,
                "total_debt": 190,
                "depreciation": 25,
                "capital_expenditure": 50,
                "current_assets": 382,
                "current_liabilities": 169,
                "gross_profit": 635,
                "operating_income": 252,
                "dividends_paid": 35,
                "share_repurchases": 15,
                "market_cap": 4300,
            },
            {
                "year": 2022,
                "revenue": 1310,
                "net_income": 205,
                "shareholders_equity": 1190,
                "total_debt": 195,
                "depreciation": 27,
                "capital_expenditure": 55,
                "current_assets": 410,
                "current_liabilities": 178,
                "gross_profit": 700,
                "operating_income": 279,
                "dividends_paid": 38,
                "share_repurchases": 18,
                "market_cap": 5200,
            },
            {
                "year": 2023,
                "revenue": 1470,
                "net_income": 231,
                "shareholders_equity": 1315,
                "total_debt": 210,
                "depreciation": 28,
                "capital_expenditure": 62,
                "current_assets": 445,
                "current_liabilities": 190,
                "gross_profit": 795,
                "operating_income": 320,
                "dividends_paid": 42,
                "share_repurchases": 20,
                "market_cap": 6550,
            },
            {
                "year": 2024,
                "revenue": 1655,
                "net_income": 262,
                "shareholders_equity": 1465,
                "total_debt": 220,
                "depreciation": 30,
                "capital_expenditure": 68,
                "current_assets": 482,
                "current_liabilities": 205,
                "gross_profit": 900,
                "operating_income": 360,
                "dividends_paid": 48,
                "share_repurchases": 24,
                "market_cap": 8100,
            },
        ],
    },
    indent=2,
    ensure_ascii=False,
)


def build_payload(source_kind: str, data) -> dict:
    result = evaluate_company(data)
    payload = evaluation_result_to_dict(result)
    payload["report_text"] = render_text_report(result)
    payload["normalized_data"] = loaded_data_to_dict(data)
    payload["source_kind"] = source_kind
    payload["download_basename"] = data.company_name.replace(" ", "_")
    return payload


def infer_file_name(content: str) -> str:
    stripped = content.lstrip()
    return "uploaded.json" if stripped.startswith("{") or stripped.startswith("[") else "uploaded.csv"


def status_text(value: bool | None) -> str:
    if value is True:
        return "达标"
    if value is False:
        return "未达标"
    return "证据不足"


def conclusion_tone(conclusion: str) -> str:
    if conclusion == "适合长期关注":
        return "good"
    if conclusion == "谨慎观察":
        return "mid"
    return "bad"


def status_tone(value: bool | None) -> str:
    if value is True:
        return "good"
    if value is False:
        return "bad"
    return "neutral"


class AnalysisWorker(QObject):
    finished = Signal(dict)
    failed = Signal(str)

    def __init__(self, task: dict) -> None:
        super().__init__()
        self.task = task

    def run(self) -> None:
        try:
            if self.task["source"] == "local":
                data = load_financial_data_from_text(self.task["content"], input_name=self.task["file_name"])
            else:
                data = load_sec_financial_data(self.task["company"], user_agent=self.task["user_agent"])
            payload = build_payload(self.task["source"], data)
        except json.JSONDecodeError:
            self.failed.emit("输入内容不是合法 JSON。")
        except requests.HTTPError as exc:
            self.failed.emit(f"请求 SEC 接口失败: {exc}")
        except requests.RequestException as exc:
            self.failed.emit(f"网络请求失败: {exc}")
        except ValueError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:
            self.failed.emit(f"评估失败: {exc}")
        else:
            self.finished.emit(payload)


class SummaryCard(QFrame):
    def __init__(self, title: str) -> None:
        super().__init__()
        self.setObjectName("SummaryCard")
        self.setProperty("tone", "neutral")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(4)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("SummaryTitle")
        self.value_label = QLabel("-")
        self.value_label.setObjectName("SummaryValue")
        self.value_label.setWordWrap(True)
        self.meta_label = QLabel("")
        self.meta_label.setObjectName("SummaryMeta")
        self.meta_label.setWordWrap(True)
        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.meta_label)

    def set_value(self, value: str) -> None:
        self.value_label.setText(value)

    def set_meta(self, value: str) -> None:
        self.meta_label.setText(value)

    def set_tone(self, tone: str) -> None:
        self.setProperty("tone", tone)
        self.style().unpolish(self)
        self.style().polish(self)


class DesktopWindow(QMainWindow):
    def __init__(self, width: int, height: int) -> None:
        super().__init__()
        self.setWindowTitle("Buffett Investor Analyzer")
        self.resize(width, height)
        self.setMinimumSize(1280, 820)

        self.current_payload: dict | None = None
        self.worker_thread: QThread | None = None
        self.worker: AnalysisWorker | None = None

        self._build_ui()
        self._apply_styles()
        self._connect_signals()
        self._switch_source_mode()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(14)

        hero_card = QFrame()
        hero_card.setObjectName("HeroCard")
        hero_layout = QHBoxLayout(hero_card)
        hero_layout.setContentsMargins(20, 18, 20, 18)
        hero_layout.setSpacing(16)

        hero_copy = QVBoxLayout()
        hero_copy.setSpacing(4)
        eyebrow = QLabel("Long-Term Compounder Desk")
        eyebrow.setObjectName("HeroEyebrow")
        title = QLabel("巴菲特风格长期投资评估台")
        title.setObjectName("WindowTitle")
        subtitle = QLabel("简洁原生的桌面研究界面，专注输入、评分、解释与导出。")
        subtitle.setObjectName("WindowSubtitle")
        subtitle.setWordWrap(True)
        hero_copy.addWidget(eyebrow)
        hero_copy.addWidget(title)
        hero_copy.addWidget(subtitle)

        hero_side = QFrame()
        hero_side.setObjectName("HeroBadge")
        hero_side_layout = QVBoxLayout(hero_side)
        hero_side_layout.setContentsMargins(16, 14, 16, 14)
        hero_side_layout.setSpacing(6)
        hero_side_title = QLabel("Native")
        hero_side_title.setObjectName("HeroBadgeTitle")
        hero_side_body = QLabel("轻界面\n快响应\n稳输出")
        hero_side_body.setObjectName("HeroBadgeBody")
        hero_side_body.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        hero_side_layout.addWidget(hero_side_title)
        hero_side_layout.addWidget(hero_side_body)

        hero_layout.addLayout(hero_copy, 1)
        hero_layout.addWidget(hero_side, 0, Qt.AlignTop)
        root.addWidget(hero_card)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(10)
        root.addWidget(splitter, 1)

        left_panel = QFrame()
        left_panel.setObjectName("Panel")
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(14, 14, 14, 14)
        left_layout.setSpacing(12)
        left_panel.setMinimumWidth(430)
        left_panel.setMaximumWidth(520)
        splitter.addWidget(left_panel)

        mode_group = QGroupBox("输入方式")
        mode_layout = QHBoxLayout(mode_group)
        self.local_radio = QRadioButton("本地文件 / 文本")
        self.sec_radio = QRadioButton("SEC 自动抓取")
        self.local_radio.setChecked(True)
        self.source_group = QButtonGroup(self)
        self.source_group.addButton(self.local_radio)
        self.source_group.addButton(self.sec_radio)
        mode_layout.addWidget(self.local_radio)
        mode_layout.addWidget(self.sec_radio)
        mode_layout.addStretch(1)
        left_layout.addWidget(mode_group)

        self.local_box = QGroupBox("本地输入")
        local_layout = QVBoxLayout(self.local_box)
        local_layout.setSpacing(8)
        self.file_name_label = QLabel("已选文件: uploaded.json")
        self.file_name_label.setObjectName("MetaChip")
        self.file_name_label.setWordWrap(True)
        file_btn_row = QHBoxLayout()
        self.open_file_button = QPushButton("打开文件")
        self.open_file_button.setObjectName("SecondaryButton")
        self.clear_text_button = QPushButton("清空文本")
        self.clear_text_button.setObjectName("GhostButton")
        file_btn_row.addWidget(self.open_file_button)
        file_btn_row.addWidget(self.clear_text_button)
        file_btn_row.addStretch(1)
        local_caption = QLabel("JSON / CSV 文本")
        local_caption.setObjectName("FieldLabel")
        self.local_text = QPlainTextEdit()
        self.local_text.setPlaceholderText('例如 {"company_name": "...", "records": [...]} 或 CSV 文本')
        local_layout.addWidget(self.file_name_label)
        local_layout.addLayout(file_btn_row)
        local_layout.addWidget(local_caption)
        local_layout.addWidget(self.local_text, 1)
        left_layout.addWidget(self.local_box, 1)

        self.sec_box = QGroupBox("SEC 输入")
        sec_layout = QVBoxLayout(self.sec_box)
        sec_layout.setSpacing(8)
        company_label = QLabel("公司名称 / 股票代码")
        company_label.setObjectName("FieldLabel")
        sec_layout.addWidget(company_label)
        self.company_input = QLineEdit()
        self.company_input.setPlaceholderText("例如 Apple、AAPL、Microsoft")
        sec_layout.addWidget(self.company_input)
        user_agent_label = QLabel("SEC User-Agent")
        user_agent_label.setObjectName("FieldLabel")
        sec_layout.addWidget(user_agent_label)
        self.user_agent_input = QLineEdit(DEFAULT_USER_AGENT)
        sec_layout.addWidget(self.user_agent_input)
        sec_hint = QLabel("建议保留带联系方式的 User-Agent，便于 SEC 接口稳定访问。")
        sec_hint.setObjectName("HintLabel")
        sec_hint.setWordWrap(True)
        sec_layout.addWidget(sec_hint)
        left_layout.addWidget(self.sec_box, 1)

        button_row = QGridLayout()
        button_row.setHorizontalSpacing(8)
        button_row.setVerticalSpacing(8)
        self.analyze_button = QPushButton("开始评估")
        self.analyze_button.setObjectName("PrimaryButton")
        self.sample_button = QPushButton("载入示例")
        self.sample_button.setObjectName("SecondaryButton")
        self.export_json_button = QPushButton("导出 JSON")
        self.export_json_button.setObjectName("GhostButton")
        self.export_report_button = QPushButton("导出报告")
        self.export_report_button.setObjectName("GhostButton")
        self.export_json_button.setEnabled(False)
        self.export_report_button.setEnabled(False)
        self.analyze_button.setMinimumHeight(42)
        self.sample_button.setMinimumHeight(42)
        self.export_json_button.setMinimumHeight(42)
        self.export_report_button.setMinimumHeight(42)
        button_row.addWidget(self.analyze_button, 0, 0)
        button_row.addWidget(self.sample_button, 0, 1)
        button_row.addWidget(self.export_json_button, 1, 0)
        button_row.addWidget(self.export_report_button, 1, 1)
        button_row.setColumnStretch(0, 1)
        button_row.setColumnStretch(1, 1)
        left_layout.addLayout(button_row)

        self.progress = QProgressBar()
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.hide()
        left_layout.addWidget(self.progress)

        right_panel = QFrame()
        right_panel.setObjectName("Panel")
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(14, 14, 14, 14)
        right_layout.setSpacing(12)
        splitter.addWidget(right_panel)
        splitter.setStretchFactor(1, 1)

        summary_grid = QGridLayout()
        summary_grid.setHorizontalSpacing(10)
        summary_grid.setVerticalSpacing(10)
        self.summary_company = SummaryCard("公司")
        self.summary_years = SummaryCard("年份")
        self.summary_score = SummaryCard("总评分")
        self.summary_conclusion = SummaryCard("结论")
        self.summary_company.set_meta("等待评估")
        self.summary_years.set_meta("建议至少 3 年")
        self.summary_score.set_meta("满分 100")
        self.summary_conclusion.set_meta("自动更新")
        summary_grid.addWidget(self.summary_company, 0, 0)
        summary_grid.addWidget(self.summary_years, 0, 1)
        summary_grid.addWidget(self.summary_score, 0, 2)
        summary_grid.addWidget(self.summary_conclusion, 0, 3)
        right_layout.addLayout(summary_grid)

        result_bar = QHBoxLayout()
        result_title = QLabel("结果概览")
        result_title.setObjectName("SectionTitle")
        self.result_chip = QLabel("未评估")
        self.result_chip.setObjectName("ResultChip")
        self.result_chip.setProperty("tone", "neutral")
        result_bar.addWidget(result_title)
        result_bar.addStretch(1)
        result_bar.addWidget(self.result_chip)
        right_layout.addLayout(result_bar)

        self.tabs = QTabWidget()
        right_layout.addWidget(self.tabs, 1)

        self.overview_text = QPlainTextEdit()
        self.overview_text.setReadOnly(True)
        self.overview_text.setPlaceholderText("评估完成后，这里会展示方法说明、关键结论和风险提示。")
        self.tabs.addTab(self.overview_text, "总览")

        sections_page = QWidget()
        sections_layout = QVBoxLayout(sections_page)
        sections_layout.setContentsMargins(0, 0, 0, 0)
        sections_splitter = QSplitter(Qt.Horizontal)
        self.sections_tree = QTreeWidget()
        self.sections_tree.setHeaderLabels(["分项", "评分", "状态"])
        self.sections_tree.setRootIsDecorated(False)
        self.sections_tree.setUniformRowHeights(True)
        self.sections_tree.setMinimumWidth(360)
        self.sections_tree.setAlternatingRowColors(True)
        self.section_detail_text = QPlainTextEdit()
        self.section_detail_text.setReadOnly(True)
        self.section_detail_text.setPlaceholderText("从左侧选择一个分项，这里会展示数据事实、程序推断和投资解释。")
        sections_splitter.addWidget(self.sections_tree)
        sections_splitter.addWidget(self.section_detail_text)
        sections_splitter.setStretchFactor(1, 1)
        sections_layout.addWidget(sections_splitter)
        self.tabs.addTab(sections_page, "分项")

        self.report_text = QPlainTextEdit()
        self.report_text.setReadOnly(True)
        self.report_text.setPlaceholderText("完整文本报告将在评估完成后显示在这里。")
        self.tabs.addTab(self.report_text, "完整报告")

        mono_font = QFont("Noto Sans Mono", 11)
        mono_font.setStyleHint(QFont.Monospace)
        for widget in (self.local_text, self.overview_text, self.section_detail_text, self.report_text):
            widget.setFont(mono_font)

        status_bar = QStatusBar()
        self.setStatusBar(status_bar)
        self.status_label = QLabel("等待输入")
        status_bar.addWidget(self.status_label, 1)

        file_menu = self.menuBar().addMenu("文件")
        export_json_action = QAction("导出 JSON", self)
        export_json_action.triggered.connect(self._export_json)
        export_report_action = QAction("导出报告", self)
        export_report_action.triggered.connect(self._export_report)
        file_menu.addAction(export_json_action)
        file_menu.addAction(export_report_action)

    def _apply_styles(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow, QWidget {
                background: #f5f5f7;
                color: #1d1d1f;
                font-size: 15px;
            }
            QMenuBar {
                background: #f5f5f7;
                color: #6e6e73;
                border: 0;
                padding: 4px 8px;
            }
            QMenuBar::item {
                background: transparent;
                padding: 6px 10px;
                border-radius: 8px;
            }
            QMenuBar::item:selected {
                background: rgba(0, 113, 227, 0.08);
                color: #1d1d1f;
            }
            QMenu {
                background: #ffffff;
                border: 1px solid #d2d2d7;
                padding: 6px;
            }
            QMenu::item {
                padding: 8px 16px;
                border-radius: 8px;
            }
            QMenu::item:selected {
                background: rgba(0, 113, 227, 0.08);
            }
            #HeroCard {
                background: #ffffff;
                border: 1px solid #e0e0e5;
                border-radius: 24px;
            }
            #HeroEyebrow {
                color: #6e6e73;
                font-size: 13px;
                font-weight: 700;
            }
            #WindowTitle {
                background: transparent;
                font-size: 35px;
                font-weight: 700;
                color: #1d1d1f;
            }
            #WindowSubtitle {
                background: transparent;
                color: #6e6e73;
                font-size: 15px;
            }
            #HeroBadge {
                background: #f7f8fa;
                border: 1px solid #e4e5e9;
                border-radius: 18px;
            }
            #HeroBadgeTitle {
                background: transparent;
                color: #6e6e73;
                font-size: 13px;
                font-weight: 700;
            }
            #HeroBadgeBody {
                background: transparent;
                color: #1d1d1f;
                font-size: 15px;
                font-weight: 700;
            }
            #HintLabel {
                color: #86868b;
                font-size: 14px;
            }
            #FieldLabel {
                color: #6e6e73;
                font-size: 13px;
                font-weight: 700;
            }
            #Panel, QGroupBox, #SummaryCard {
                background: #ffffff;
                border: 1px solid #e0e0e5;
                border-radius: 18px;
            }
            QGroupBox {
                margin-top: 8px;
                padding-top: 16px;
                font-weight: 700;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 14px;
                padding: 0 6px;
                color: #1d1d1f;
            }
            #MetaChip {
                background: #f5f5f7;
                border: 1px solid #e4e4e8;
                border-radius: 999px;
                color: #515154;
                padding: 6px 12px;
            }
            #SummaryTitle {
                color: #6e6e73;
                font-size: 13px;
                font-weight: 600;
            }
            #SummaryValue {
                color: #1d1d1f;
                font-size: 22px;
                font-weight: 700;
            }
            #SummaryMeta {
                color: #86868b;
                font-size: 13px;
            }
            #SummaryCard[tone="good"] {
                background: #f6fbf6;
                border: 1px solid #dbe8db;
            }
            #SummaryCard[tone="mid"] {
                background: #fffaf0;
                border: 1px solid #ebe0bf;
            }
            #SummaryCard[tone="bad"] {
                background: #fff4f2;
                border: 1px solid #edd2cb;
            }
            #ResultChip {
                background: #f5f5f7;
                border: 1px solid #e4e4e8;
                border-radius: 999px;
                padding: 6px 12px;
                font-weight: 700;
                color: #515154;
            }
            #ResultChip[tone="good"] {
                background: #eef7ee;
                border-color: #d6e6d6;
                color: #3f6a40;
            }
            #ResultChip[tone="mid"] {
                background: #fcf6e8;
                border-color: #eadbb1;
                color: #8a6b1d;
            }
            #ResultChip[tone="bad"] {
                background: #fceeea;
                border-color: #e7c8bf;
                color: #a24539;
            }
            #SectionTitle {
                color: #1d1d1f;
                font-size: 18px;
                font-weight: 700;
            }
            QPushButton {
                border-radius: 12px;
                padding: 10px 16px;
                border: 1px solid #d2d2d7;
                background: #ffffff;
                color: #1d1d1f;
                font-size: 15px;
            }
            QPushButton:hover {
                background: #f5f5f7;
            }
            QPushButton:disabled {
                color: #a1a1a6;
                background: #f5f5f7;
                border-color: #e5e5ea;
            }
            QPushButton#PrimaryButton {
                background: #0071e3;
                color: #ffffff;
                border: 1px solid #0071e3;
                font-weight: 700;
            }
            QPushButton#PrimaryButton:hover {
                background: #0077ed;
                border-color: #0077ed;
            }
            QPushButton#SecondaryButton {
                background: #ffffff;
                color: #1d1d1f;
                font-weight: 700;
            }
            QPushButton#GhostButton {
                background: transparent;
                color: #515154;
            }
            QPlainTextEdit, QLineEdit, QTreeWidget {
                background: #fbfbfd;
                border: 1px solid #e1e1e6;
                border-radius: 12px;
                selection-background-color: #d9e9ff;
                padding: 8px;
                font-size: 15px;
            }
            QLineEdit:focus, QPlainTextEdit:focus, QTreeWidget:focus {
                border: 1px solid #0071e3;
            }
            QRadioButton {
                spacing: 8px;
                padding: 9px 14px;
                border-radius: 999px;
                color: #515154;
                background: #ffffff;
                border: 1px solid #e0e0e5;
                font-size: 15px;
            }
            QRadioButton::indicator {
                width: 0;
                height: 0;
            }
            QRadioButton:checked {
                background: #eaf3ff;
                color: #005fca;
                border: 1px solid #b9d7fb;
                font-weight: 700;
            }
            QHeaderView::section {
                background: #f7f7f9;
                border: 0;
                border-bottom: 1px solid #e1e1e6;
                padding: 8px 6px;
                font-weight: 700;
                color: #6e6e73;
                font-size: 14px;
            }
            QTreeWidget {
                alternate-background-color: #f7f7fa;
            }
            QTreeWidget::item {
                padding: 6px 4px;
            }
            QTreeWidget::item:selected {
                background: #eaf3ff;
                color: #1d1d1f;
            }
            QTabWidget::pane {
                border: 1px solid #e0e0e5;
                background: #ffffff;
                border-radius: 18px;
                top: -1px;
            }
            QTabBar::tab {
                background: #f2f2f5;
                border: 1px solid #e0e0e5;
                padding: 9px 16px;
                margin-right: 6px;
                border-top-left-radius: 11px;
                border-top-right-radius: 11px;
                color: #6e6e73;
                font-size: 15px;
            }
            QTabBar::tab:selected {
                background: #ffffff;
                color: #1d1d1f;
            }
            QProgressBar {
                background: #ececf1;
                border: 0;
                border-radius: 8px;
                min-height: 8px;
            }
            QProgressBar::chunk {
                background: #0071e3;
                border-radius: 8px;
            }
            QSplitter::handle {
                background: transparent;
            }
            QSplitter::handle:hover {
                background: rgba(0, 113, 227, 0.08);
            }
            QStatusBar {
                background: #f5f5f7;
                border-top: 1px solid #e5e5ea;
            }
            QStatusBar QLabel {
                color: #6e6e73;
                font-size: 14px;
            }
            """
        )

    def _connect_signals(self) -> None:
        self.local_radio.toggled.connect(self._switch_source_mode)
        self.open_file_button.clicked.connect(self._load_local_file)
        self.clear_text_button.clicked.connect(self.local_text.clear)
        self.sample_button.clicked.connect(self._load_sample)
        self.analyze_button.clicked.connect(self._start_analysis)
        self.export_json_button.clicked.connect(self._export_json)
        self.export_report_button.clicked.connect(self._export_report)
        self.sections_tree.currentItemChanged.connect(self._on_section_selected)

    def _switch_source_mode(self) -> None:
        use_local = self.local_radio.isChecked()
        self.local_box.setVisible(use_local)
        self.sec_box.setVisible(not use_local)

    def _set_busy(self, busy: bool, status: str) -> None:
        self.status_label.setText(status)
        self.analyze_button.setEnabled(not busy)
        self.sample_button.setEnabled(not busy)
        self.export_json_button.setEnabled(not busy and self.current_payload is not None)
        self.export_report_button.setEnabled(not busy and self.current_payload is not None)
        self.progress.setVisible(busy)
        self.progress.setRange(0, 0 if busy else 1)
        self.progress.setValue(0)
        if busy:
            self._set_result_chip("评估中", "neutral")

    def _load_local_file(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择本地 JSON 或 CSV 文件",
            "",
            "Data Files (*.json *.csv);;All Files (*)",
        )
        if not file_path:
            return
        path = Path(file_path)
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            content = path.read_text(encoding="utf-8-sig")
        except OSError as exc:
            QMessageBox.critical(self, "读取失败", str(exc))
            return
        self.file_name_label.setText(f"已选文件: {path.name}")
        self.local_text.setPlainText(content)
        self.status_label.setText(f"已载入文件: {path.name}")

    def _load_sample(self) -> None:
        if self.local_radio.isChecked():
            self.file_name_label.setText("已选文件: buffett_desktop_sample.json")
            self.local_text.setPlainText(LOCAL_SAMPLE)
            self.status_label.setText("已载入本地示例数据")
            return
        self.company_input.setText("AAPL")
        self.status_label.setText("已填入 SEC 示例公司代码 AAPL")

    def _start_analysis(self) -> None:
        if self.worker_thread and self.worker_thread.isRunning():
            return

        if self.local_radio.isChecked():
            content = self.local_text.toPlainText().strip()
            if not content:
                QMessageBox.warning(self, "缺少输入", "请选择本地文件，或直接粘贴 JSON/CSV 文本。")
                return
            task = {
                "source": "local",
                "content": content,
                "file_name": self._current_file_name() or infer_file_name(content),
            }
            self._set_busy(True, "正在解析本地财务数据...")
        else:
            company = self.company_input.text().strip()
            if not company:
                QMessageBox.warning(self, "缺少输入", "请输入公司名称或股票代码。")
                return
            task = {
                "source": "sec",
                "company": company,
                "user_agent": self.user_agent_input.text().strip() or DEFAULT_USER_AGENT,
            }
            self._set_busy(True, "正在抓取 SEC 数据并评估...")

        self.worker_thread = QThread(self)
        self.worker = AnalysisWorker(task)
        self.worker.moveToThread(self.worker_thread)
        self.worker_thread.started.connect(self.worker.run)
        self.worker.finished.connect(self._on_analysis_success)
        self.worker.failed.connect(self._on_analysis_failure)
        self.worker.finished.connect(self.worker_thread.quit)
        self.worker.failed.connect(self.worker_thread.quit)
        self.worker_thread.finished.connect(self._cleanup_worker)
        self.worker_thread.start()

    def _cleanup_worker(self) -> None:
        if self.worker is not None:
            self.worker.deleteLater()
            self.worker = None
        if self.worker_thread is not None:
            self.worker_thread.deleteLater()
            self.worker_thread = None

    def _on_analysis_success(self, payload: dict) -> None:
        self.current_payload = payload
        self._render_payload(payload)
        self._set_busy(False, f'已完成 {payload["company_name"]} 的投资评估')

    def _on_analysis_failure(self, message: str) -> None:
        self._set_result_chip("评估失败", "bad")
        self._set_busy(False, "评估失败")
        QMessageBox.critical(self, "评估失败", message)

    def _current_file_name(self) -> str:
        prefix = "已选文件: "
        label_text = self.file_name_label.text()
        return label_text[len(prefix):].strip() if label_text.startswith(prefix) else label_text.strip()

    def _render_payload(self, payload: dict) -> None:
        self.summary_company.set_value(payload["company_name"])
        self.summary_company.set_meta("最新一次评估对象")
        self.summary_company.set_tone("neutral")
        self.summary_years.set_value(f'{payload["years"][0]} - {payload["years"][-1]}')
        self.summary_years.set_meta(f'覆盖 {len(payload["years"])} 个会计年度')
        self.summary_years.set_tone("neutral")
        self.summary_score.set_value(f'{payload["total_score"]:.2f} / 100')
        self.summary_score.set_meta("四项核心维度汇总")
        self.summary_score.set_tone("neutral")
        self.summary_conclusion.set_value(payload["conclusion"])
        self.summary_conclusion.set_meta("基于当前输入自动生成")
        conclusion_style = conclusion_tone(payload["conclusion"])
        self.summary_conclusion.set_tone(conclusion_style)
        self._set_result_chip(payload["conclusion"], conclusion_style)

        self.overview_text.setPlainText(self._build_overview_text(payload))
        self.report_text.setPlainText(payload["report_text"])

        self.sections_tree.clear()
        for index, section in enumerate(payload["sections"]):
            item = QTreeWidgetItem(
                [
                    section["name"],
                    f'{section["score"]:.2f} / {section["max_score"]:.0f}',
                    status_text(section["passed"]),
                ]
            )
            item.setData(0, Qt.UserRole, index)
            tone = status_tone(section["passed"])
            if tone == "good":
                color = QColor("#496431")
                bg = QColor("#eef6e9")
            elif tone == "bad":
                color = QColor("#94493a")
                bg = QColor("#fbefec")
            else:
                color = QColor("#7b651e")
                bg = QColor("#faf3df")
            for col in range(3):
                item.setForeground(col, QBrush(color))
            item.setBackground(2, QBrush(bg))
            self.sections_tree.addTopLevelItem(item)
        self.sections_tree.resizeColumnToContents(0)
        self.sections_tree.resizeColumnToContents(1)
        if self.sections_tree.topLevelItemCount():
            self.sections_tree.setCurrentItem(self.sections_tree.topLevelItem(0))

        self.export_json_button.setEnabled(True)
        self.export_report_button.setEnabled(True)

    def _build_overview_text(self, payload: dict) -> str:
        lines = [
            f'公司名称: {payload["company_name"]}',
            f'数据来源: {"SEC 自动抓取" if payload["source_kind"] == "sec" else "本地输入"}',
            f'总评分: {payload["total_score"]:.2f} / 100',
            f'最终结论: {payload["conclusion"]}',
            "",
            "方法说明与边界",
        ]
        lines.extend(f"· {item}" for item in payload["methodology_notes"])
        lines.append("")
        lines.append("风险提示与局限")
        warnings = payload["global_warnings"] or ["未发现额外的数据完整性警告。"]
        lines.extend(f"· {item}" for item in warnings)
        lines.append("")
        lines.append("关键分项")
        for section in payload["sections"]:
            lines.append(
                f'· {section["name"]}: {section["score"]:.2f}/{section["max_score"]:.0f} | '
                f'{status_text(section["passed"])} | {section["summary"]}'
            )
        return "\n".join(lines)

    def _set_result_chip(self, text: str, tone: str) -> None:
        self.result_chip.setText(text)
        self.result_chip.setProperty("tone", tone)
        self.result_chip.style().unpolish(self.result_chip)
        self.result_chip.style().polish(self.result_chip)

    def _on_section_selected(self, current: QTreeWidgetItem | None, _previous: QTreeWidgetItem | None) -> None:
        if current is None or self.current_payload is None:
            self.section_detail_text.clear()
            return
        index = int(current.data(0, Qt.UserRole))
        section = self.current_payload["sections"][index]
        lines = [
            section["name"],
            "=" * len(section["name"]),
            f'评分: {section["score"]:.2f} / {section["max_score"]:.0f}',
            f'状态: {status_text(section["passed"])}',
            f'摘要: {section["summary"]}',
            "",
            "数据事实",
        ]
        lines.extend(f"· {item}" for item in section["facts"])
        lines.append("")
        lines.append("程序推断")
        lines.extend(f"· {item}" for item in section["inference"])
        lines.append("")
        lines.append("投资解释")
        lines.extend(f"· {item}" for item in section["interpretation"])
        if section["limitations"]:
            lines.append("")
            lines.append("局限与缺口")
            lines.extend(f"· {item}" for item in section["limitations"])
        self.section_detail_text.setPlainText("\n".join(lines))

    def _export_json(self) -> None:
        if self.current_payload is None:
            return
        target, _ = QFileDialog.getSaveFileName(
            self,
            "导出标准化 JSON",
            f'{self.current_payload["download_basename"]}_normalized.json',
            "JSON Files (*.json);;All Files (*)",
        )
        if not target:
            return
        Path(target).write_text(
            json.dumps(self.current_payload["normalized_data"], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        self.status_label.setText(f"已导出 JSON: {target}")

    def _export_report(self) -> None:
        if self.current_payload is None:
            return
        target, _ = QFileDialog.getSaveFileName(
            self,
            "导出文本报告",
            f'{self.current_payload["download_basename"]}_report.txt',
            "Text Files (*.txt);;All Files (*)",
        )
        if not target:
            return
        Path(target).write_text(self.current_payload["report_text"], encoding="utf-8")
        self.status_label.setText(f"已导出报告: {target}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="运行巴菲特投资评估桌面版。")
    parser.add_argument("--width", default=1480, type=int, help="窗口宽度，默认 1480")
    parser.add_argument("--height", default=920, type=int, help="窗口高度，默认 920")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = DesktopWindow(width=args.width, height=args.height)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
