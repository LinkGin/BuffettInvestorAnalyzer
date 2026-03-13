const modeButtons = Array.from(document.querySelectorAll(".mode"));
const localForm = document.getElementById("local-form");
const secForm = document.getElementById("sec-form");
const localFileInput = document.getElementById("local-file");
const localContentInput = document.getElementById("local-content");
const secCompanyInput = document.getElementById("sec-company");
const secUserAgentInput = document.getElementById("sec-user-agent");
const analyzeButton = document.getElementById("analyze-button");
const sampleButton = document.getElementById("sample-button");
const messageBox = document.getElementById("message");
const emptyState = document.getElementById("empty-state");
const dashboard = document.getElementById("dashboard");
const companyName = document.getElementById("company-name");
const coverageYears = document.getElementById("coverage-years");
const totalScore = document.getElementById("total-score");
const conclusionBadge = document.getElementById("conclusion-badge");
const methodNoteList = document.getElementById("method-note-list");
const sectionGrid = document.getElementById("section-grid");
const warningList = document.getElementById("warning-list");
const reportText = document.getElementById("report-text");
const downloadJsonButton = document.getElementById("download-json");
const downloadReportButton = document.getElementById("download-report");
const loadingOverlay = document.getElementById("loading-overlay");
const loadingText = document.getElementById("loading-text");

const state = {
  source: "local",
  localFileName: "uploaded.json",
  localFileContent: "",
  payload: null,
  isDesktopShell: false,
};

initializeRuntimeMode();

modeButtons.forEach((button) => {
  button.addEventListener("click", () => {
    state.source = button.dataset.source;
    modeButtons.forEach((item) => item.classList.toggle("active", item === button));
    localForm.classList.toggle("hidden", state.source !== "local");
    secForm.classList.toggle("hidden", state.source !== "sec");
    forceDesktopRelayout();
  });
});

localFileInput.addEventListener("change", async (event) => {
  const file = event.target.files?.[0];
  if (!file) {
    return;
  }
  state.localFileName = file.name;
  state.localFileContent = await file.text();
  localContentInput.value = state.localFileContent;
  showMessage(`已载入文件: ${file.name}`);
});

sampleButton.addEventListener("click", async () => {
  if (state.source === "local") {
    localContentInput.value = JSON.stringify(
      {
        company_name: "网页示例消费企业",
        currency: "CNY",
        records: [
          {
            year: 2021,
            revenue: 1195,
            net_income: 182,
            shareholders_equity: 1085,
            total_debt: 190,
            depreciation: 25,
            capital_expenditure: 50,
            current_assets: 382,
            current_liabilities: 169,
            gross_profit: 635,
            operating_income: 252,
            dividends_paid: 35,
            share_repurchases: 15,
            market_cap: 4300,
          },
          {
            year: 2022,
            revenue: 1310,
            net_income: 205,
            shareholders_equity: 1190,
            total_debt: 195,
            depreciation: 27,
            capital_expenditure: 55,
            current_assets: 410,
            current_liabilities: 178,
            gross_profit: 700,
            operating_income: 279,
            dividends_paid: 38,
            share_repurchases: 18,
            market_cap: 5200,
          },
          {
            year: 2023,
            revenue: 1470,
            net_income: 231,
            shareholders_equity: 1315,
            total_debt: 210,
            depreciation: 28,
            capital_expenditure: 62,
            current_assets: 445,
            current_liabilities: 190,
            gross_profit: 795,
            operating_income: 320,
            dividends_paid: 42,
            share_repurchases: 20,
            market_cap: 6550,
          },
          {
            year: 2024,
            revenue: 1655,
            net_income: 262,
            shareholders_equity: 1465,
            total_debt: 220,
            depreciation: 30,
            capital_expenditure: 68,
            current_assets: 482,
            current_liabilities: 205,
            gross_profit: 900,
            operating_income: 360,
            dividends_paid: 48,
            share_repurchases: 24,
            market_cap: 8100,
          },
        ],
      },
      null,
      2,
    );
    state.localFileName = "buffett_web_sample.json";
    state.localFileContent = localContentInput.value;
    showMessage("已填充内置示例。");
  } else {
    secCompanyInput.value = "AAPL";
    showMessage("已填入 SEC 示例公司代码 AAPL。");
  }
});

analyzeButton.addEventListener("click", async () => {
  hideMessage();
  setLoading(true);
  showLoading("正在评估财务数据...");
  try {
    await yieldToUi();
    const requestBody = await buildRequestBody();
    const response = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(requestBody),
    });
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.error || "评估失败");
    }
    state.payload = payload;
    showLoading("正在整理结果界面...");
    await renderPayload(payload);
    showMessage(`已生成 ${payload.company_name} 的长期投资评估报告。`);
  } catch (error) {
    showMessage(error.message || "评估失败", true);
  } finally {
    hideLoading();
    setLoading(false);
  }
});

downloadJsonButton.addEventListener("click", async () => {
  if (!state.payload) return;
  const fileName = `${state.payload.download_basename}_normalized.json`;
  const content = JSON.stringify(state.payload.normalized_data, null, 2);
  if (await saveWithDesktopBridge(content, fileName)) {
    return;
  }
  downloadBlob(content, fileName, "application/json;charset=utf-8");
});

downloadReportButton.addEventListener("click", async () => {
  if (!state.payload) return;
  const fileName = `${state.payload.download_basename}_report.txt`;
  if (await saveWithDesktopBridge(state.payload.report_text, fileName)) {
    return;
  }
  downloadBlob(state.payload.report_text, fileName, "text/plain;charset=utf-8");
});

async function buildRequestBody() {
  if (state.source === "sec") {
    const company = secCompanyInput.value.trim();
    if (!company) {
      throw new Error("请输入公司名称或股票代码。");
    }
    return {
      source: "sec",
      company,
      user_agent: secUserAgentInput.value.trim(),
    };
  }

  const content = localContentInput.value.trim() || state.localFileContent.trim();
  if (!content) {
    throw new Error("请选择本地 JSON/CSV 文件，或直接粘贴文本。");
  }
  return {
    source: "local",
    file_name: state.localFileName || inferFileName(content),
    content,
  };
}

function inferFileName(content) {
  return content.trim().startsWith("{") || content.trim().startsWith("[") ? "uploaded.json" : "uploaded.csv";
}

async function renderPayload(payload) {
  emptyState.classList.add("hidden");
  dashboard.classList.remove("hidden");
  companyName.textContent = payload.company_name;
  coverageYears.textContent = `${payload.years[0]} - ${payload.years[payload.years.length - 1]} · 数据源 ${payload.source_kind === "sec" ? "SEC 自动抓取" : "本地输入"}`;
  totalScore.textContent = `${payload.total_score.toFixed(2)} / 100`;
  conclusionBadge.textContent = payload.conclusion;
  conclusionBadge.className = `conclusion-badge ${conclusionClass(payload.conclusion)}`;
  await yieldToUi();
  replaceChildren(methodNoteList, payload.methodology_notes.map(renderMethodNote));
  replaceChildren(
    warningList,
    (payload.global_warnings.length ? payload.global_warnings : ["未发现额外的数据完整性警告。"]).map(renderListItem),
  );
  await yieldToUi();
  replaceChildren(sectionGrid, payload.sections.map(renderSectionCard));
  await yieldToUi();
  reportText.textContent = payload.report_text;
  forceDesktopRelayout();
}

function renderSectionCard(section) {
  const article = document.createElement("article");
  article.className = "panel section-card";

  const head = document.createElement("div");
  head.className = "section-head";

  const titleWrap = document.createElement("div");
  const miniLabel = document.createElement("div");
  miniLabel.className = "mini-label";
  miniLabel.textContent = "Section";
  const title = document.createElement("h3");
  title.textContent = section.name;
  titleWrap.append(miniLabel, title);

  const score = document.createElement("div");
  score.className = "section-score";
  score.textContent = `${section.score.toFixed(2)} / ${section.max_score.toFixed(0)}`;
  head.append(titleWrap, score);

  const status = document.createElement("div");
  status.className = `section-status ${statusClass(section.passed)}`;
  status.textContent = statusText(section.passed);

  const summary = document.createElement("p");
  summary.className = "section-summary";
  summary.textContent = section.summary;

  article.append(head, status, summary);
  article.append(
    renderSectionBlock("数据事实", section.facts),
    renderSectionBlock("程序推断", section.inference),
    renderSectionBlock("投资解释", section.interpretation),
  );

  if (section.limitations.length) {
    article.append(renderSectionBlock("局限与缺口", section.limitations));
  }

  return article;
}

function conclusionClass(value) {
  if (value === "适合长期关注") return "good";
  if (value === "谨慎观察") return "mid";
  return "bad";
}

function statusClass(value) {
  if (value === true) return "good";
  if (value === false) return "bad";
  return "neutral";
}

function statusText(value) {
  if (value === true) return "达标";
  if (value === false) return "未达标";
  return "不具备可比性 / 证据不足";
}

function setLoading(active) {
  analyzeButton.disabled = active;
  analyzeButton.textContent = active ? "评估中..." : "开始评估";
}

function showMessage(message, isError = false) {
  messageBox.textContent = message;
  messageBox.classList.remove("hidden", "error");
  if (isError) {
    messageBox.classList.add("error");
  }
}

function hideMessage() {
  messageBox.classList.add("hidden");
}

function initializeRuntimeMode() {
  const params = new URLSearchParams(window.location.search);
  state.isDesktopShell = params.get("desktop") === "1" || Boolean(window.pywebview);
  document.body.classList.toggle("desktop-shell", state.isDesktopShell);
}

function showLoading(message) {
  loadingText.textContent = message;
  loadingOverlay.classList.remove("hidden");
  loadingOverlay.setAttribute("aria-hidden", "false");
}

function hideLoading() {
  loadingOverlay.classList.add("hidden");
  loadingOverlay.setAttribute("aria-hidden", "true");
}

function renderMethodNote(text) {
  const node = document.createElement("div");
  node.className = "method-note";
  node.textContent = text;
  return node;
}

function renderListItem(text) {
  const item = document.createElement("li");
  item.textContent = text;
  return item;
}

function renderSectionBlock(titleText, items) {
  const block = document.createElement("div");
  block.className = "section-block";

  const title = document.createElement("h4");
  title.textContent = titleText;
  const list = document.createElement("ul");
  replaceChildren(list, items.map(renderListItem));

  block.append(title, list);
  return block;
}

function replaceChildren(container, nodes) {
  container.replaceChildren(...nodes);
}

function yieldToUi() {
  return new Promise((resolve) => {
    requestAnimationFrame(() => requestAnimationFrame(resolve));
  });
}

function forceDesktopRelayout() {
  if (!state.isDesktopShell) {
    return;
  }
  document.body.classList.add("desktop-reflow");
  void document.body.offsetHeight;
  requestAnimationFrame(() => {
    document.body.classList.remove("desktop-reflow");
  });
}

async function saveWithDesktopBridge(content, fileName) {
  const saveTextFile = window.pywebview?.api?.save_text_file;
  if (!saveTextFile) {
    return false;
  }
  try {
    const result = await saveTextFile(fileName, content);
    if (result?.saved) {
      showMessage(`文件已保存到 ${result.path}`);
      return true;
    }
    showMessage("已取消保存。");
    return true;
  } catch (error) {
    showMessage(error.message || "保存文件失败。", true);
    return true;
  }
}

function downloadBlob(content, fileName, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = fileName;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}
