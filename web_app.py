#!/usr/bin/env python3
"""Lightweight web app for the Buffett-style analyzer."""

from __future__ import annotations

import argparse
import json
import os
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import requests

from buffett_investor import (
    evaluate_company,
    evaluation_result_to_dict,
    load_financial_data_from_text,
    load_sec_financial_data,
    loaded_data_to_dict,
    render_text_report,
)
from buffett_investor.sec_client import DEFAULT_USER_AGENT


def resolve_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        bundle_dir = getattr(sys, "_MEIPASS", None)
        if bundle_dir:
            return Path(bundle_dir)
    return Path(__file__).resolve().parent


BASE_DIR = resolve_base_dir()
STATIC_DIR = BASE_DIR / "static"


def json_bytes(payload: dict) -> bytes:
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def guess_content_type(suffix: str) -> str:
    if suffix == ".html":
        return "text/html; charset=utf-8"
    if suffix == ".js":
        return "application/javascript; charset=utf-8"
    if suffix == ".css":
        return "text/css; charset=utf-8"
    return "application/octet-stream"


def build_payload(source_kind: str, data) -> dict:
    result = evaluate_company(data)
    payload = evaluation_result_to_dict(result)
    payload["report_text"] = render_text_report(result)
    payload["normalized_data"] = loaded_data_to_dict(data)
    payload["source_kind"] = source_kind
    payload["download_basename"] = data.company_name.replace(" ", "_")
    return payload


class AppHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        self.handle_static(parsed.path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/analyze":
            self.handle_analyze()
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not Found")

    def handle_analyze(self) -> None:
        try:
            body = self.read_json_body()
            source = str(body.get("source", "")).strip().lower()
            if source == "sec":
                company = str(body.get("company", "")).strip()
                if not company:
                    raise ValueError("请选择 SEC 模式后输入公司名称或股票代码。")
                user_agent = str(body.get("user_agent", "")).strip() or os.environ.get("SEC_USER_AGENT", DEFAULT_USER_AGENT)
                data = load_sec_financial_data(company, user_agent=user_agent)
            elif source == "local":
                file_name = str(body.get("file_name", "uploaded.json")).strip() or "uploaded.json"
                content = str(body.get("content", ""))
                if not content.strip():
                    raise ValueError("请选择本地文件或粘贴 JSON/CSV 内容。")
                data = load_financial_data_from_text(content, input_name=file_name)
            else:
                raise ValueError("source 必须是 local 或 sec。")
            self.send_json(build_payload(source, data), HTTPStatus.OK)
        except json.JSONDecodeError:
            self.send_json({"error": "请求体不是合法 JSON。"}, HTTPStatus.BAD_REQUEST)
        except requests.HTTPError as exc:
            self.send_json({"error": f"请求 SEC 接口失败: {exc}"}, HTTPStatus.BAD_GATEWAY)
        except requests.RequestException as exc:
            self.send_json({"error": f"网络请求失败: {exc}"}, HTTPStatus.BAD_GATEWAY)
        except ValueError as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def handle_static(self, path: str) -> None:
        normalized = "/index.html" if not path or path == "/" else path
        file_path = (STATIC_DIR / normalized.lstrip("/")).resolve()
        if not str(file_path).startswith(str(STATIC_DIR)) or not file_path.exists() or not file_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
            return
        self.send_bytes(file_path.read_bytes(), guess_content_type(file_path.suffix), HTTPStatus.OK)

    def read_json_body(self) -> dict:
        content_length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(content_length) if content_length > 0 else b"{}"
        payload = json.loads(raw.decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("请求体必须是 JSON 对象。")
        return payload

    def send_json(self, payload: dict, status: HTTPStatus) -> None:
        self.send_bytes(json_bytes(payload), "application/json; charset=utf-8", status)

    def send_bytes(self, payload: bytes, content_type: str, status: HTTPStatus) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args) -> None:
        return


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="运行巴菲特风格投资评估网页。")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址，默认 127.0.0.1")
    parser.add_argument("--port", default=8000, type=int, help="监听端口，默认 8000")
    return parser.parse_args()


def create_server(host: str, port: int) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), AppHandler)


def main() -> int:
    args = parse_args()
    server = create_server(args.host, args.port)
    actual_host, actual_port = server.server_address
    print(f"Buffett web app running at http://{actual_host}:{actual_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
