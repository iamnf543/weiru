const invoke = window.__TAURI__.core.invoke;
const state = { currentView: "register", deleteId: null, toastTimer: null, records: [], overdueDays: 10, reportOutput: "print" };
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const themePreferenceKey = "weiru.theme";
const fontPreferenceKey = "weiru.fontScale";
const systemTheme = window.matchMedia("(prefers-color-scheme: dark)");
const fontScales = [0.9, 1, 1.1];

function applyTheme(mode) {
  const resolved = mode === "system" ? (systemTheme.matches ? "dark" : "light") : mode;
  document.documentElement.dataset.theme = resolved;
  $("#theme-mode").value = mode;
  localStorage.setItem(themePreferenceKey, mode);
}

function applyFontScale(scale) {
  const normalized = fontScales.includes(scale) ? scale : 1;
  const index = fontScales.indexOf(normalized);
  document.documentElement.style.setProperty("--font-scale", normalized);
  $("#font-size-label").textContent = `${Math.round(normalized * 100)}%`;
  $("#font-smaller").disabled = index === 0;
  $("#font-larger").disabled = index === fontScales.length - 1;
  localStorage.setItem(fontPreferenceKey, String(normalized));
}

function initDisplaySettings() {
  const savedTheme = localStorage.getItem(themePreferenceKey);
  const theme = ["system", "light", "dark"].includes(savedTheme) ? savedTheme : "system";
  const savedScale = Number(localStorage.getItem(fontPreferenceKey));
  applyTheme(theme);
  applyFontScale(fontScales.includes(savedScale) ? savedScale : 1);
  systemTheme.addEventListener("change", () => {
    if ($("#theme-mode").value === "system") applyTheme("system");
  });
  $("#theme-mode").addEventListener("change", (event) => applyTheme(event.target.value));
  $("#font-smaller").addEventListener("click", () => {
    const current = Number(document.documentElement.style.getPropertyValue("--font-scale")) || 1;
    applyFontScale(fontScales[Math.max(0, fontScales.indexOf(current) - 1)]);
  });
  $("#font-larger").addEventListener("click", () => {
    const current = Number(document.documentElement.style.getPropertyValue("--font-scale")) || 1;
    applyFontScale(fontScales[Math.min(fontScales.length - 1, fontScales.indexOf(current) + 1)]);
  });
}

function initWindowScaling() {
  let resizeFrame = 0;
  const updateScale = () => {
    resizeFrame = 0;
    const scale = Math.min(1.12, Math.max(0.88, window.outerWidth / 1320));
    document.documentElement.style.zoom = String(scale);
  };
  window.addEventListener("resize", () => {
    if (resizeFrame) cancelAnimationFrame(resizeFrame);
    resizeFrame = requestAnimationFrame(updateScale);
  });
  updateScale();
}

function localDate() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
}

function showToast(message, isError = false) {
  const toast = $("#toast");
  toast.textContent = message;
  toast.classList.toggle("is-error", isError);
  toast.hidden = false;
  clearTimeout(state.toastTimer);
  state.toastTimer = setTimeout(() => { toast.hidden = true; }, 3600);
}

function setMessage(element, message, kind = "") {
  element.textContent = message;
  element.classList.toggle("is-error", kind === "error");
  element.classList.toggle("is-success", kind === "success");
}

function collectForm(form) {
  return Object.fromEntries(new FormData(form).entries());
}

function setBusy(button, busy, label) {
  button.disabled = busy;
  if (busy) {
    button.setAttribute("aria-busy", "true");
    button.dataset.previousAriaLabel = button.getAttribute("aria-label") ?? "";
    button.setAttribute("aria-label", label);
  } else {
    button.removeAttribute("aria-busy");
    if (button.dataset.previousAriaLabel) button.setAttribute("aria-label", button.dataset.previousAriaLabel);
    else button.removeAttribute("aria-label");
    delete button.dataset.previousAriaLabel;
  }
}

function fillDatalist(id, values) {
  const list = document.getElementById(id);
  list.replaceChildren(...values.map((value) => {
    const option = document.createElement("option");
    option.value = value;
    return option;
  }));
}

async function loadLookups() {
  try {
    const data = await invoke("get_lookups");
    fillDatalist("agency-list", data.agencies);
    fillDatalist("staff-list", data.staff);
    fillDatalist("category-list", data.categories);
  } catch (error) {
    showToast(`讀取選單資料失敗：${error}`, true);
  }
}

function renderOverdueDescription() {
  $("#overdue-description").textContent = `收文超過 ${state.overdueDays} 天且尚未結案`;
}

async function loadAppInfo() {
  try {
    const info = await invoke("get_app_info");
    state.overdueDays = info.overdueDays;
    renderOverdueDescription();
    $("#database-path").textContent = info.databasePath;
    $("#database-path").title = info.databasePath;
    $("#database-status").lastChild.textContent = "本機資料庫已就緒";
    $(".sidebar-caption").textContent = `版本 ${info.version}`;
  } catch (error) {
    renderOverdueDescription();
    $("#database-path").textContent = `讀取失敗：${error}`;
  }
}

function switchView(name) {
  state.currentView = name;
  $$(".workspace-view").forEach((view) => {
    const active = view.id === `view-${name}`;
    view.classList.toggle("is-visible", active);
    view.hidden = !active;
  });
  $$(".nav-link").forEach((button) => {
    const active = button.dataset.view === name;
    button.classList.toggle("is-active", active);
    if (active) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
  $("#current-section").textContent = name === "register" ? "收文登記" : "查詢與調閱";
  if (name === "search") refreshSearch();
}

async function saveDocument(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const message = $("#register-message");
  if (!form.reportValidity()) return;
  const button = $("#save-document");
  setBusy(button, true, "儲存中…");
  setMessage(message, "");
  try {
    const id = await invoke("add_document", { document: collectForm(form) });
    form.reset();
    $("#received_date").value = localDate();
    setMessage(message, `收文紀錄已建立，編號 ${id}`, "success");
    await loadLookups();
    showToast("收文紀錄已儲存");
  } catch (error) {
    setMessage(message, String(error), "error");
  } finally {
    setBusy(button, false);
  }
}

function filterValues() {
  return {
    kw: $("#search-keyword").value.trim(),
    arch: $("#search-archived").value,
    date: $("#search-date").value,
  };
}

function addCell(row, value, className = "") {
  const cell = document.createElement("td");
  cell.textContent = value ?? "";
  if (className) cell.className = className;
  row.append(cell);
  return cell;
}

function makeAction(label, action, id, danger = false) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = `row-action${danger ? " is-danger" : ""}`;
  button.dataset.action = action;
  button.dataset.id = String(id);
  button.textContent = label;
  button.setAttribute("aria-label", `${label}，公文編號 ${id}`);
  return button;
}

function renderRecords(records) {
  state.records = records;
  const body = $("#records-body");
  if (records.length === 0) {
    const row = document.createElement("tr");
    const cell = addCell(row, "沒有符合條件的公文紀錄。調整篩選條件，或先登錄一筆收文。", "table-state");
    cell.colSpan = 11;
    body.replaceChildren(row);
    return;
  }
  const rows = records.map((record) => {
    const row = document.createElement("tr");
    addCell(row, record.received_date);
    addCell(row, record.internal_doc_no || "", "mono-cell");
    addCell(row, record.agency_name);
    addCell(row, record.sender_doc_no);
    addCell(row, record.staff_name);
    addCell(row, record.subject, "subject-cell");
    addCell(row, record.copy_type);
    addCell(row, record.handling_method);
    addCell(row, record.category_name);
    const statusCell = document.createElement("td");
    const badge = document.createElement("span");
    const overdue = !record.is_archived && Number(record.days_passed) > state.overdueDays;
    badge.className = `status-badge${record.is_archived ? " is-archived" : overdue ? " is-overdue" : ""}`;
    badge.textContent = record.is_archived ? "已結案" : overdue ? "逾期" : "未結案";
    statusCell.append(badge);
    row.append(statusCell);
    const actions = document.createElement("td");
    const group = document.createElement("div");
    group.className = "row-actions";
    group.append(makeAction("編輯", "edit", record.doc_id));
    group.append(makeAction(record.is_archived ? "回復未結" : "結案", "archive", record.doc_id));
    group.append(makeAction("刪除", "delete", record.doc_id, true));
    actions.append(group);
    row.append(actions);
    return row;
  });
  body.replaceChildren(...rows);
}

async function loadRecords() {
  const errorBox = $("#records-error");
  const summary = $("#result-summary");
  summary.textContent = "正在載入紀錄…";
  errorBox.hidden = true;
  try {
    const records = await invoke("list_documents", { filter: filterValues() });
    renderRecords(records);
    summary.textContent = `共 ${records.length} 筆紀錄`;
  } catch (error) {
    state.records = [];
    summary.textContent = "紀錄讀取失敗";
    errorBox.textContent = `無法讀取公文紀錄：${error}`;
    errorBox.hidden = false;
  }
}

function openReportDialog(output) {
  state.reportOutput = output;
  $("#report-dialog-title").textContent = output === "pdf" ? "另存報表 PDF" : "列印報表";
  $("#run-report").textContent = output === "pdf" ? "選擇儲存位置" : "開始列印";
  setMessage($("#report-message"), "");
  $("#report-dialog").showModal();
}

function reportColumnWidths(includeDays, includeRemarks) {
  if (includeDays && includeRemarks) return [6, 9, 10, 8, 7, 20, 5, 7, 7, 7, 6, 8];
  if (includeDays) return [7, 10, 11, 9, 8, 23, 5, 7, 7, 7, 6];
  if (includeRemarks) return [6, 9, 10, 8, 7, 21, 5, 7, 7, 7, 13];
  return [7, 11, 12, 10, 8, 22, 6, 8, 8, 8];
}

function renderReport(records, { includeDays, includeRemarks, scope, filters }) {
  const columns = [
    ["received_date", "收文日期"], ["internal_doc_no", "收文字號"], ["agency_name", "來文單位"],
    ["sender_doc_no", "來文字號"], ["staff_name", "承辦人"], ["subject", "公文主旨"],
    ["copy_type", "類型"], ["handling_method", "處理方式"], ["category_name", "分類計畫"], ["status", "狀態"],
  ];
  if (includeDays) columns.push(["days_passed", "辦理天數"]);
  if (includeRemarks) columns.push(["remarks", "備註"]);

  const head = $("#report-table-head");
  const headerRow = document.createElement("tr");
  const colgroup = document.createElement("colgroup");
  for (const width of reportColumnWidths(includeDays, includeRemarks)) {
    const col = document.createElement("col");
    col.style.width = `${width}%`;
    colgroup.append(col);
  }
  const header = document.createElement("thead");
  for (const [, label] of columns) {
    const cell = document.createElement("th");
    cell.scope = "col";
    cell.textContent = label;
    headerRow.append(cell);
  }
  header.append(headerRow);
  head.replaceWith(header);
  header.id = "report-table-head";
  const table = $("#report-table");
  table.replaceChildren(colgroup, header, $("#report-table-body"));

  const rows = records.map((record) => {
    const row = document.createElement("tr");
    for (const [key] of columns) {
      const value = key === "status"
        ? (record.is_archived ? "已結案" : Number(record.days_passed) > state.overdueDays ? "逾期" : "未結案")
        : key === "days_passed" ? (record.days_passed == null ? "" : `${record.days_passed} 天`)
          : record[key] ?? "";
      addCell(row, String(value));
    }
    return row;
  });
  $("#report-table-body").replaceChildren(...rows);

  const conditions = [];
  if (filters.kw) conditions.push(`關鍵字：${filters.kw}`);
  if (filters.arch) conditions.push(`狀態：${$("#search-archived").selectedOptions[0].textContent}`);
  if (filters.date) conditions.push(`收文日期：${filters.date}`);
  const scopeText = scope === "all" ? "全部紀錄" : "目前篩選結果";
  const filterText = scope === "all" ? "篩選條件：無" : conditions.length ? `篩選條件：${conditions.join("、")}` : "篩選條件：無";
  const printedAt = new Intl.DateTimeFormat("zh-TW", { dateStyle: "medium" }).format(new Date());
  $("#report-print-meta").textContent = `${printedAt}　｜　${scopeText}　｜　共 ${records.length} 筆　｜　${filterText}`;
}

async function runReport(event) {
  event.preventDefault();
  const button = $("#run-report");
  setBusy(button, true, "正在準備報表…");
  setMessage($("#report-message"), "");
  try {
    const scope = $("input[name='report-scope']:checked").value;
    const filters = scope === "all" ? { kw: "", arch: "", date: "" } : filterValues();
    const records = await invoke("list_documents", { filter: filters });
    if (records.length === 0) {
      setMessage($("#report-message"), "目前沒有符合條件的紀錄，請調整範圍或篩選條件。", "error");
      return;
    }
    renderReport(records, {
      includeDays: $("input[name='include-days']").checked,
      includeRemarks: $("input[name='include-remarks']").checked,
      scope,
      filters,
    });
    $("#report-dialog").close();
    document.body.dataset.printReport = "true";
    if (state.reportOutput === "pdf") {
      const path = await invoke("export_pdf");
      if (path) showToast(`PDF 已儲存：${path}`);
    } else {
      window.print();
    }
  } catch (error) {
    setMessage($("#report-message"), `報表輸出失敗：${error}`, "error");
    if (!$("#report-dialog").open) $("#report-dialog").showModal();
  } finally {
    delete document.body.dataset.printReport;
    setBusy(button, false);
  }
}

async function loadOverdue() {
  const panel = $("#overdue-panel");
  const list = $("#overdue-list");
  try {
    const records = await invoke("list_overdue");
    $("#overdue-count").textContent = String(records.length);
    list.replaceChildren(...records.map((record) => {
      const item = document.createElement("li");
      const docNo = document.createElement("span");
      docNo.className = "overdue-doc-no";
      docNo.textContent = record.internal_doc_no || "未填字號";
      const subject = document.createElement("span");
      subject.textContent = record.subject;
      const days = document.createElement("span");
      days.textContent = `${record.days_passed} 天`;
      item.append(docNo, subject, days);
      return item;
    }));
    panel.hidden = records.length === 0;
  } catch (error) {
    panel.hidden = true;
    showToast(`讀取逾期清單失敗：${error}`, true);
  }
}

async function refreshSearch() {
  await Promise.all([loadRecords(), loadOverdue()]);
}

function openEditDialog(id) {
  const record = state.records.find((item) => item.doc_id === id);
  if (!record) return;
  $("#edit_doc_id").value = String(record.doc_id);
  for (const key of ["received_date", "internal_doc_no", "sender_doc_no", "agency_name", "staff_name", "category_name", "copy_type", "handling_method", "subject", "remarks"]) {
    $(`#edit_${key}`).value = record[key] ?? "";
  }
  setMessage($("#edit-message"), "");
  $("#edit-dialog").showModal();
}

async function submitEdit(event) {
  event.preventDefault();
  const form = event.currentTarget;
  if (!form.reportValidity()) return;
  const button = $("#save-edit");
  setBusy(button, true, "儲存中…");
  try {
    const document = collectForm(form);
    const docId = Number(document.doc_id);
    delete document.doc_id;
    await invoke("update_document", { docId, document });
    $("#edit-dialog").close();
    showToast("公文資料已更新");
    await refreshSearch();
    await loadLookups();
  } catch (error) {
    setMessage($("#edit-message"), String(error), "error");
  } finally {
    setBusy(button, false);
  }
}

async function setArchived(id, archived) {
  try {
    await invoke("toggle_archive", { docId: id, isArchived: archived ? 1 : 0 });
    showToast(archived ? "公文已結案" : "公文已回復未結");
    await refreshSearch();
  } catch (error) {
    showToast(`更新結案狀態失敗：${error}`, true);
  }
}

function askDelete(id) {
  const record = state.records.find((item) => item.doc_id === id);
  if (!record) return;
  state.deleteId = id;
  $("#delete-copy").textContent = `確定永久刪除「${record.internal_doc_no || "未填字號"}」這筆公文嗎？刪除後無法復原。`;
  $("#delete-dialog").showModal();
}

async function confirmDelete(event) {
  if (event.submitter?.value !== "confirm") return;
  event.preventDefault();
  const id = state.deleteId;
  if (id == null) return;
  try {
    await invoke("delete_document", { docId: id });
    $("#delete-dialog").close();
    showToast("公文紀錄已刪除");
    await refreshSearch();
  } catch (error) {
    $("#delete-dialog").close();
    showToast(`刪除公文失敗：${error}`, true);
  } finally {
    state.deleteId = null;
  }
}

async function exportCsv() {
  const button = $("#export-csv");
  setBusy(button, true, "準備匯出…");
  try {
    const path = await invoke("export_csv");
    if (path) showToast(`CSV 已儲存：${path}`);
  } catch (error) {
    showToast(`CSV 匯出失敗：${error}`, true);
  } finally {
    setBusy(button, false);
  }
}

let searchTimer;
function queueSearch() {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadRecords, 240);
}

document.addEventListener("DOMContentLoaded", async () => {
  initDisplaySettings();
  initWindowScaling();
  $("#today-label").textContent = new Intl.DateTimeFormat("zh-TW", { dateStyle: "full" }).format(new Date());
  $("#received_date").value = localDate();
  await Promise.all([loadLookups(), loadAppInfo()]);
  $("#document-form").addEventListener("submit", saveDocument);
  $("#document-form").addEventListener("reset", () => {
    setTimeout(() => { $("#received_date").value = localDate(); }, 0);
  });
  $("#edit-form").addEventListener("submit", submitEdit);
  $("#delete-dialog form").addEventListener("submit", confirmDelete);
  $$("[data-view]").forEach((button) => button.addEventListener("click", () => switchView(button.dataset.view)));
  $$("[data-close-dialog]").forEach((button) => button.addEventListener("click", () => $("#edit-dialog").close()));
  $("#search-keyword").addEventListener("input", queueSearch);
  $("#search-archived").addEventListener("change", loadRecords);
  $("#search-date").addEventListener("change", loadRecords);
  $("#clear-filters").addEventListener("click", () => {
    $("#search-keyword").value = "";
    $("#search-archived").value = "";
    $("#search-date").value = "";
    loadRecords();
  });
  $("#refresh-records").addEventListener("click", refreshSearch);
  $("#export-csv").addEventListener("click", exportCsv);
  $("#print-report").addEventListener("click", () => openReportDialog("print"));
  $("#export-pdf").addEventListener("click", () => openReportDialog("pdf"));
  $("#report-form").addEventListener("submit", runReport);
  $$('[data-close-report]').forEach((button) => button.addEventListener("click", () => $("#report-dialog").close()));
  $("#copy-db-path").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText($("#database-path").textContent);
      showToast("資料庫位置已複製");
    } catch {
      showToast("無法複製資料庫位置，請選取文字後複製", true);
    }
  });
  $("#records-body").addEventListener("click", (event) => {
    const button = event.target.closest("[data-action]");
    if (!button) return;
    const id = Number(button.dataset.id);
    const record = state.records.find((item) => item.doc_id === id);
    if (button.dataset.action === "edit") openEditDialog(id);
    if (button.dataset.action === "archive" && record) setArchived(id, !record.is_archived);
    if (button.dataset.action === "delete") askDelete(id);
  });
  $("#edit-dialog").addEventListener("click", (event) => {
    if (event.target === event.currentTarget) event.currentTarget.close();
  });
  $("#report-dialog").addEventListener("click", (event) => {
    if (event.target === event.currentTarget) event.currentTarget.close();
  });
});
