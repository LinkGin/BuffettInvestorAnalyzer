# Buffett Investor Analyzer

一个独立的“巴菲特风格长期投资评估程序”。

## 能力

- 读取本地 JSON/CSV 财务数据
- 通过 SEC `companyfacts` 自动抓取公开财报数据
- 评估 ROE 质量、股东盈余、利润率稳定性、留存收益创造市值能力
- 输出文本报告
- 导出标准化 JSON
- 提供独立网页端

## 目录结构

```text
buffett_investor_analyzer/
├── buffett_analyzer.py
├── buffett_investor/
├── examples/
├── static/
├── tests/
├── web_app.py
├── README.md
└── requirements.txt
```

## CLI

```bash
cd /home/akali/Codex/buffett_investor_analyzer
python3 buffett_analyzer.py examples/buffett_sample.json
python3 buffett_analyzer.py examples/buffett_sample.json --export-normalized examples/normalized.json
python3 buffett_analyzer.py --sec-company AAPL --user-agent "MyApp/1.0 me@example.com"
```

## Web

```bash
cd /home/akali/Codex/buffett_investor_analyzer
python3 web_app.py --host 127.0.0.1 --port 8001
```

打开 `http://127.0.0.1:8001/`。

## Desktop

桌面版现在使用原生 Qt 界面，直接调用分析引擎，不再嵌入网页，因此更适合 Linux 桌面环境下长期使用。

```bash
cd /home/akali/Codex/buffett_investor_analyzer
python3 -m pip install -r requirements-desktop.txt
python3 desktop_app.py
```

桌面版特性：

- 原生桌面界面，无浏览器嵌套层
- 保留现有本地文件 / SEC 抓取分析能力
- SEC 请求和评估在后台线程执行，避免界面长时间卡死
- 导出 JSON / 文本报告时调用原生“另存为”对话框

### 打包桌面可执行文件

```bash
cd /home/akali/Codex/buffett_investor_analyzer
python3 -m pip install -r requirements-desktop.txt
pyinstaller buffett_investor_analyzer.spec
```

默认输出目录：

- 当前 spec 会生成单文件可执行程序：`dist/BuffettInvestorAnalyzer`
- Linux 下可直接运行 `dist/BuffettInvestorAnalyzer`

## 测试

```bash
cd /home/akali/Codex/buffett_investor_analyzer
python3 -m unittest discover -s tests -v
```
