import http.server
import sqlite3
import json
import urllib.parse
import webbrowser
import csv
import io
from datetime import datetime, date

PORT = 8501
DB_FILE = "official_documents.db"

# ==================== 資料庫初始化 (保留既有字典與資料) ====================
def init_db():
    conn = sqlite3.connect(DB_FILE)
    conn.execute("PRAGMA foreign_keys = ON;")
    cursor = conn.cursor()
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS agencies (
            agency_id INTEGER PRIMARY KEY AUTOINCREMENT,
            agency_name TEXT NOT NULL UNIQUE
        );
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS staff (
            staff_id INTEGER PRIMARY KEY AUTOINCREMENT,
            staff_name TEXT NOT NULL UNIQUE
        );
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS project_categories (
            category_id INTEGER PRIMARY KEY AUTOINCREMENT,
            category_name TEXT NOT NULL UNIQUE
        );
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS incoming_documents (
            doc_id INTEGER PRIMARY KEY AUTOINCREMENT,
            is_archived INTEGER NOT NULL DEFAULT 0,
            received_date DATE NOT NULL,
            agency_id INTEGER NOT NULL,
            sender_doc_no TEXT,
            internal_doc_no TEXT,
            staff_id INTEGER,
            subject TEXT NOT NULL,
            copy_type TEXT NOT NULL DEFAULT '正本',
            handling_method TEXT DEFAULT '未處理',
            category_id INTEGER,
            remarks TEXT,
            created_at DATETIME DEFAULT (DATETIME('now', 'localtime')),
            FOREIGN KEY (agency_id) REFERENCES agencies(agency_id),
            FOREIGN KEY (staff_id) REFERENCES staff(staff_id),
            FOREIGN KEY (category_id) REFERENCES project_categories(category_id)
        );
    """)
    conn.commit()
    conn.close()

# ==================== 前端介面 (依 design-taste-frontend 準則重構) ====================
HTML_PAGE = """<!DOCTYPE html>
<html lang="zh-TW" data-theme="system">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Weiru公文管理作業平台</title>
<style>
  :root {
    --bg-app: #f8fafc;
    --surface-card: #ffffff;
    --surface-subtle: #f1f5f9;
    --border-subtle: #e2e8f0;
    --border-strong: #cbd5e1;
    --text-primary: #0f172a;
    --text-secondary: #475569;
    --text-tertiary: #94a3b8;
    --brand-navy: #0f172a;
    --brand-accent: #2563eb;
    --brand-accent-hover: #1d4ed8;
    --danger-bg: #fef2f2;
    --danger-border: #fecaca;
    --danger-text: #b91c1c;
    --success-bg: #f0fdf4;
    --success-border: #bbf7d0;
    --success-text: #15803d;
    --warning-bg: #fffbeb;
    --warning-border: #fde68a;
    --warning-text: #b45309;
    --radius-sm: 4px;
    --radius-md: 6px;
    --radius-lg: 8px;
    --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang TC", "Microsoft JhengHei", sans-serif;
    --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
    --shadow-soft: 0 1px 3px 0 rgba(0, 0, 0, 0.05), 0 1px 2px -1px rgba(0, 0, 0, 0.05);
    --shadow-modal: 0 20px 25px -5px rgba(0, 0, 0, 0.1), 0 8px 10px -6px rgba(0, 0, 0, 0.1);
  }

  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: var(--font-sans);
    background-color: var(--bg-app);
    color: var(--text-primary);
    font-size: 16px; /* 全域基礎文字整體放大 */
    line-height: 1.6;
    -webkit-font-smoothing: antialiased;
    padding: 32px 24px;
  }

  /* 登記頁面：輸入框與標籤文字同步放大 */
  label { font-size: 15px !important; }
  input, select, textarea { font-size: 16px !important; padding: 10px 14px !important; }
  input.mono-input { font-size: 15.5px !important; }
  .btn-primary { font-size: 16px !important; padding: 12px 28px !important; }
  .nav-item { font-size: 16px !important; padding: 10px 22px !important; }

  /* 查詢頁面：表格與操作按鈕文字同步放大 */
  table.data-table { font-size: 15px !important; }
  table.data-table th { font-size: 13.5px !important; padding: 12px 14px !important; }
  table.data-table td { font-size: 15px !important; padding: 14px 14px !important; }
  .mono-cell { font-size: 15px !important; }
  .btn-icon-action { font-size: 14px !important; padding: 6px 10px !important; }
  .badge { font-size: 13.5px !important; padding: 3px 10px !important; }
  .shell {
    max-width: 1380px;
    margin: 0 auto;
  }

  /* 頂部標頭與系統狀態列 */
  header.app-header {
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    margin-bottom: 24px;
    padding-bottom: 16px;
    border-bottom: 1px solid var(--border-subtle);
  }
  .header-titles h1 {
    font-size: 20px;
    font-weight: 700;
    letter-spacing: -0.02em;
    color: var(--brand-navy);
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .header-titles p {
    font-size: 13px;
    color: var(--text-secondary);
    margin-top: 4px;
  }
  .system-meta {
    font-size: 12px;
    font-family: var(--font-mono);
    color: var(--text-tertiary);
    background: var(--surface-card);
    padding: 6px 12px;
    border: 1px solid var(--border-subtle);
    border-radius: var(--radius-sm);
  }

  /* 導航切換列 */
  .nav-bar {
    display: flex;
    gap: 4px;
    background: var(--surface-subtle);
    padding: 4px;
    border-radius: var(--radius-md);
    width: fit-content;
    margin-bottom: 24px;
    border: 1px solid var(--border-subtle);
  }
  .nav-item {
    border: none;
    background: transparent;
    padding: 8px 18px;
    font-size: 14px;
    font-weight: 500;
    color: var(--text-secondary);
    border-radius: var(--radius-sm);
    cursor: pointer;
    transition: all 0.15s ease;
  }
  .nav-item:hover { color: var(--text-primary); }
  .nav-item.active {
    background: var(--surface-card);
    color: var(--brand-navy);
    font-weight: 600;
    box-shadow: 0 1px 2px rgba(0,0,0,0.06);
  }

  /* 主內容容器 */
  .panel-view { display: none; }
  .panel-view.active { display: block; }

  /* 卡片與表單排版 */
  .card-container {
    background: var(--surface-card);
    border: 1px solid var(--border-subtle);
    border-radius: var(--radius-lg);
    box-shadow: var(--shadow-soft);
    padding: 28px;
  }

  .form-section-title {
    font-size: 15px;
    font-weight: 600;
    color: var(--text-primary);
    margin-bottom: 20px;
    letter-spacing: -0.01em;
  }

  .form-grid-layout {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 20px 24px;
  }
  .form-field { display: flex; flex-direction: column; gap: 6px; }
  .form-field.span-2 { grid-column: span 2; }
  .form-field.span-3 { grid-column: span 3; }

  label {
    font-size: 13px;
    font-weight: 600;
    color: var(--text-secondary);
  }
  label .req { color: var(--danger-text); margin-left: 2px; }

  input, select, textarea {
    font-family: inherit;
    font-size: 14px;
    color: var(--text-primary);
    background: var(--surface-card);
    border: 1px solid var(--border-strong);
    border-radius: var(--radius-sm);
    padding: 8px 12px;
    transition: border-color 0.15s ease, box-shadow 0.15s ease;
  }
  input.mono-input { font-family: var(--font-mono); font-size: 13.5px; }
  input:focus, select:focus, textarea:focus {
    outline: none;
    border-color: var(--brand-accent);
    box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.12);
  }

  /* 核心按鈕與微互動 */
  .btn-primary {
    background: var(--brand-navy);
    color: #ffffff;
    border: 1px solid var(--brand-navy);
    font-size: 14px;
    font-weight: 600;
    padding: 10px 24px;
    border-radius: var(--radius-sm);
    cursor: pointer;
    transition: transform 0.08s ease, background-color 0.15s ease;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
  }
  .btn-primary:hover { background: #1e293b; border-color: #1e293b; }
  .btn-primary:active { transform: scale(0.98); }

  .btn-secondary {
    background: var(--surface-card);
    color: var(--text-primary);
    border: 1px solid var(--border-strong);
    font-size: 13px;
    font-weight: 500;
    padding: 6px 14px;
    border-radius: var(--radius-sm);
    cursor: pointer;
    text-decoration: none;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    transition: all 0.15s ease;
  }
  .btn-secondary:hover { background: var(--surface-subtle); border-color: var(--text-tertiary); }
  .btn-secondary:active { transform: scale(0.98); }

  /* 展延通知警示橫幅 */
  .alert-banner {
    display: none;
    background: var(--danger-bg);
    border: 1px solid var(--danger-border);
    border-left: 4px solid var(--danger-text);
    padding: 16px 20px;
    border-radius: var(--radius-md);
    margin-bottom: 20px;
  }
  .alert-banner-header {
    font-size: 14px;
    font-weight: 700;
    color: var(--danger-text);
    display: flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 8px;
  }
  .alert-list {
    list-style: none;
    display: flex;
    flex-direction: column;
    gap: 6px;
    font-size: 13px;
    color: #7f1d1d;
  }
  .alert-list li {
    display: flex;
    align-items: baseline;
    gap: 8px;
  }
  .alert-tag {
    font-family: var(--font-mono);
    font-size: 11px;
    padding: 2px 6px;
    border-radius: 3px;
    background: #fee2e2;
    border: 1px solid var(--danger-border);
    font-weight: 600;
  }

  /* 篩選工作列 */
  .filter-toolbar {
    display: grid;
    grid-template-columns: 2.5fr 1fr 1fr auto;
    gap: 12px;
    margin-bottom: 16px;
    align-items: center;
  }

  /* 精緻表格系統 (Anti-slop) */
  .table-responsive {
    overflow-x: auto;
    border: 1px solid var(--border-subtle);
    border-radius: var(--radius-md);
    background: var(--surface-card);
  }
  table.data-table {
    width: 100%;
    border-collapse: collapse;
    text-align: left;
    font-size: 13px;
  }
  table.data-table th {
    background: var(--surface-subtle);
    padding: 10px 14px;
    font-weight: 600;
    color: var(--text-secondary);
    border-bottom: 1px solid var(--border-subtle);
    white-space: nowrap;
    text-transform: uppercase;
    font-size: 11.5px;
    letter-spacing: 0.04em;
  }
  table.data-table td {
    padding: 12px 14px;
    border-bottom: 1px solid var(--border-subtle);
    color: var(--text-primary);
    vertical-align: middle;
  }
  table.data-table tr.clickable-row {
    transition: background-color 0.12s ease;
    cursor: pointer;
  }
  table.data-table tr.clickable-row:hover {
    background-color: #f8fafc;
  }
  table.data-table tr:last-child td { border-bottom: none; }

.mono-cell {
    font-family: var(--font-mono);
    font-weight: 600;
    color: var(--brand-navy);
    letter-spacing: -0.01em;
    white-space: nowrap; /* 確保字號不被壓縮折行 */
  }

  /* 其餘所有欄位文字不換行、不壓縮 */
  table.data-table td {
    padding: 12px 14px;
    border-bottom: 1px solid var(--border-subtle);
    color: var(--text-primary);
    vertical-align: middle;
    white-space: nowrap; /* 鎖定其他欄位，避免被壓縮 */
  }

  /* 公文主旨：獨立啟用自動換行，保留舒適閱讀排版 */
  table.data-table td.subject-cell {
    white-space: normal !important;        /* 允許換行 */
    word-break: break-word !important;    /* 遇到長文字/英文/編號自動折行 */
    overflow-wrap: break-word !important;
    min-width: 300px;                     /* 設定保底寬度 */
    max-width: 480px;                     /* 避免過長佔滿整面 */
    line-height: 1.6;
    font-weight: 500;
  }

  /* 狀態標籤 (Pill Badges) */
  .badge {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 2px 8px;
    border-radius: 9999px;
    font-size: 12px;
    font-weight: 600;
    white-space: nowrap;
  }
  .badge-archived {
    background: var(--success-bg);
    color: var(--success-text);
    border: 1px solid var(--success-border);
  }
  .badge-pending {
    background: var(--surface-subtle);
    color: var(--text-secondary);
    border: 1px solid var(--border-subtle);
  }
  .badge-overdue {
    background: var(--danger-bg);
    color: var(--danger-text);
    border: 1px solid var(--danger-border);
  }

  /* 操作微按鈕群 */
  .action-group {
    display: flex;
    gap: 4px;
    align-items: center;
  }
  .btn-icon-action {
    border: 1px solid var(--border-subtle);
    background: var(--surface-card);
    color: var(--text-secondary);
    padding: 4px 8px;
    font-size: 12px;
    border-radius: var(--radius-sm);
    cursor: pointer;
    font-weight: 500;
    transition: all 0.12s ease;
  }
  .btn-icon-action:hover {
    background: var(--surface-subtle);
    color: var(--text-primary);
    border-color: var(--border-strong);
  }
  .btn-icon-action.delete:hover {
    background: var(--danger-bg);
    color: var(--danger-text);
    border-color: var(--danger-border);
  }

  /* 編輯對話框 (Modal) */
  .modal-backdrop {
    display: none;
    position: fixed;
    top: 0; left: 0; width: 100%; height: 100%;
    background: rgba(15, 23, 42, 0.45);
    backdrop-filter: blur(2px);
    z-index: 1000;
    justify-content: center;
    align-items: center;
  }
  .modal-box {
    background: var(--surface-card);
    width: 92%;
    max-width: 860px;
    border-radius: var(--radius-lg);
    box-shadow: var(--shadow-modal);
    border: 1px solid var(--border-subtle);
    padding: 28px;
    max-height: 90vh;
    overflow-y: auto;
  }
  .modal-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 20px;
    padding-bottom: 12px;
    border-bottom: 1px solid var(--border-subtle);
  }
  .modal-header h3 {
    font-size: 16px;
    font-weight: 700;
    color: var(--brand-navy);
  }
  .modal-close {
    border: none;
    background: transparent;
    font-size: 20px;
    cursor: pointer;
    color: var(--text-tertiary);
    line-height: 1;
  }
  .modal-close:hover { color: var(--text-primary); }
  .modal-footer {
    display: flex;
    justify-content: flex-end;
    gap: 10px;
    margin-top: 24px;
    padding-top: 16px;
    border-top: 1px solid var(--border-subtle);
  }
</style>
</head>
<body>
<div class="shell">
  <header class="app-header" style="display:flex; justify-content:space-between; align-items:flex-end;">
    <div class="header-titles">
      <h1 style="display:flex; align-items:center; gap:10px;">
        <!-- 圓形可愛公文圖示 -->
        <span style="display:inline-flex; align-items:center; justify-content:center; width:38px; height:38px; background:#EEF2FF; border:1.5px solid #C7D2FE; border-radius:50%; box-shadow:0 2px 4px rgba(123, 140, 222, 0.15);">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#7B8CDE" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M14 2H7a2.5 2.5 0 0 0-2.5 2.5v15A2.5 2.5 0 0 0 7 22h10a2.5 2.5 0 0 0 2.5-2.5V8l-5.5-6z" fill="#FFFFFF"></path>
            <path d="M14 2v4.5a1.5 1.5 0 0 0 1.5 1.5H20"></path>
            <circle cx="9" cy="13" r="1" fill="#7B8CDE"></circle>
            <line x1="12" y1="13" x2="15" y2="13"></line>
            <circle cx="9" cy="17" r="1" fill="#7B8CDE"></circle>
            <line x1="12" y1="17" x2="15" y2="17"></line>
          </svg>
        </span>
        Weiru公文管理作業平台
      </h1>
      <p style="margin-left:48px;">日常收發登記 · 逾期催辦管制 · 清冊匯出</p>
    </div>

    <!-- 靠最右側對齊 -->
    <div class="system-meta" id="system-time-stamp" style="margin-left:auto; text-align:right;">
      系統就緒 · 離線本機資料庫
    </div>
  </header>

  <!-- 頁籤導航 -->
  <nav class="nav-bar">
    <button class="nav-item active" onclick="switchTab('register')">每日收文登記</button>
    <button class="nav-item" onclick="switchTab('search')">查詢與調閱</button>
  </nav>

  <!-- 視圖 1: 登記 -->
  <section id="panel-register" class="panel-view active">
    <div class="card-container">
      <h2 class="form-section-title">公文收文建檔登記</h2>
      <form id="docForm" onsubmit="saveDocument(event)">
        <div class="form-grid-layout">
          <div class="form-field">
            <label>收文日期 <span class="req">*</span></label>
            <input type="date" id="received_date" required>
          </div>
          <div class="form-field">
            <label>核火收文字號 <span class="req">*</span></label>
            <input type="text" id="internal_doc_no" class="mono-input" placeholder="請手動鍵入核火字號" required>
          </div>
          <div class="form-field">
            <label>來文字號</label>
            <input type="text" id="sender_doc_no" class="mono-input" placeholder="來文機關字號">
          </div>

          <div class="form-field">
            <label>來文單位 <span class="req">*</span></label>
            <input list="agency-list" id="agency_name" placeholder="選擇或鍵入新單位" required>
            <datalist id="agency-list"></datalist>
          </div>
          <div class="form-field">
            <label>承辦人員</label>
            <input list="staff-list" id="staff_name" placeholder="承辦人姓名">
            <datalist id="staff-list"></datalist>
          </div>
          <div class="form-field">
            <label>正本 / 副本 <span class="req">*</span></label>
            <select id="copy_type">
              <option value="正本" selected>正本</option>
              <option value="副本">副本</option>
              <option value="抄件">抄件</option>
            </select>
          </div>

          <div class="form-field">
            <label>處理方式 <span class="req">*</span></label>
            <select id="handling_method">
              <option value="未處理" selected>未處理</option>
              <option value="存查">存查</option>
              <option value="函覆">函覆</option>
              <option value="轉發">轉發</option>
              <option value="會辦">會辦</option>
              <option value="其他">其他</option>
            </select>
          </div>
          <div class="form-field">
            <label>分類計畫</label>
            <input list="cat-list" id="category_name" placeholder="歸屬專案或計畫代稱">
            <datalist id="cat-list"></datalist>
          </div>
          <div class="form-field">
            <label>備註事項</label>
            <input type="text" id="remarks" placeholder="會辦單位、限期回覆等說明">
          </div>

          <div class="form-field span-3">
            <label>公文主旨 <span class="req">*</span></label>
            <textarea id="subject" rows="3" placeholder="請輸入公文完整主旨摘述..." required></textarea>
          </div>
        </div>

      <div style="margin-top: 28px; width: 100%; display: flex; flex-direction: column; align-items: center;">
          <button type="submit" class="btn-primary" style="width: 100%; justify-content: center; padding: 13px 0; font-size: 16px; letter-spacing: 0.03em; background-color: #7B8CDE; border-color: #7B8CDE;" onmouseover="this.style.backgroundColor='#6A7BC9'; this.style.borderColor='#6A7BC9';" onmouseout="this.style.backgroundColor='#7B8CDE'; this.style.borderColor='#7B8CDE';">
            確認登錄收文
          </button>
          <div id="register-msg" style="margin-top: 10px; font-size: 14px; font-weight: 600; min-height: 22px; text-align: center;"></div>
        </div>
      </form>
    </div>
  </section>

  <!-- 視圖 2: 查詢與稽核 -->
  <section id="panel-search" class="panel-view">
    <!-- 逾期展延通知橫幅 -->
    <div id="alert-banner" class="alert-banner">
      <div class="alert-banner-header">
        <span>逾期管制警示：以下公文收文已逾 10 日尚未結案，請儘速辦理或完成展延作業</span>
      </div>
      <ul id="alert-list" class="alert-list"></ul>
    </div>

    <div class="card-container">
      <div class="filter-toolbar">
        <input type="text" id="search-keyword" placeholder="檢索公文主旨、核火字號、來文字號或備註..." oninput="loadRecords()">
        <select id="search-archived" onchange="loadRecords()">
          <option value="">全部結案狀態</option>
          <option value="0">未結案 (辦理中)</option>
          <option value="1">已結案</option>
          <option value="overdue">逾 10 日未結案</option>
        </select>
        <input type="date" id="search-date" onchange="loadRecords()">
        <a href="/api/export" target="_blank" class="btn-secondary">匯出清冊 (CSV)</a>
      </div>

      <div class="table-responsive">
        <table class="data-table">
          <thead>
            <tr>
              <th>收文日期</th>
              <th>核火收文字號</th>
              <th>來文單位</th>
              <th>來文字號</th>
              <th>承辦員</th>
              <th>公文主旨</th>
              <th>類別</th>
              <th>處理方式</th>
              <th>分類計畫</th>
              <th>狀態 (辦理天數)</th>
              <th style="text-align: right;">操作管制</th>
            </tr>
          </thead>
          <tbody id="records-tbody"></tbody>
        </table>
      </div>
    </div>
  </section>
</div>

<!-- 編輯彈出視窗 -->
<div id="editModal" class="modal-backdrop">
  <div class="modal-box">
    <div class="modal-header">
      <h3>編輯公文收文資料</h3>
      <button class="modal-close" onclick="closeEditModal()">✕</button>
    </div>
    <form id="editForm" onsubmit="submitEditForm(event)">
      <input type="hidden" id="edit_doc_id">
      <div class="form-grid-layout">
        <div class="form-field">
          <label>收文日期 <span class="req">*</span></label>
          <input type="date" id="edit_received_date" required>
        </div>
        <div class="form-field">
          <label>核火收文字號 <span class="req">*</span></label>
          <input type="text" id="edit_internal_doc_no" class="mono-input" required>
        </div>
        <div class="form-field">
          <label>來文字號</label>
          <input type="text" id="edit_sender_doc_no" class="mono-input">
        </div>

        <div class="form-field">
          <label>來文單位 <span class="req">*</span></label>
          <input list="agency-list" id="edit_agency_name" required>
        </div>
        <div class="form-field">
          <label>承辦人員</label>
          <input list="staff-list" id="edit_staff_name">
        </div>
        <div class="form-field">
          <label>正本 / 副本 <span class="req">*</span></label>
          <select id="edit_copy_type">
            <option value="正本">正本</option>
            <option value="副本">副本</option>
            <option value="抄件">抄件</option>
          </select>
        </div>

        <div class="form-field">
          <label>處理方式 <span class="req">*</span></label>
          <select id="edit_handling_method">
            <option value="未處理">未處理</option>
            <option value="存查">存查</option>
            <option value="函覆">函覆</option>
            <option value="轉發">轉發</option>
            <option value="會辦">會辦</option>
            <option value="其他">其他</option>
          </select>
        </div>
        <div class="form-field">
          <label>分類計畫</label>
          <input list="cat-list" id="edit_category_name">
        </div>
        <div class="form-field">
          <label>備註事項</label>
          <input type="text" id="edit_remarks">
        </div>

        <div class="form-field span-3">
          <label>公文主旨 <span class="req">*</span></label>
          <textarea id="edit_subject" rows="3" required></textarea>
        </div>
      </div>
      <div class="modal-footer">
        <button type="button" class="btn-secondary" onclick="closeEditModal()">取消</button>
        <button type="submit" class="btn-primary">儲存異動</button>
      </div>
    </form>
  </div>
</div>

<script>
document.getElementById('received_date').valueAsDate = new Date();

let currentRecords = [];

function switchTab(tab) {
  document.querySelectorAll('.nav-item').forEach(b => b.classList.remove('active'));
  document.querySelectorAll('.panel-view').forEach(c => c.classList.remove('active'));
  if (tab === 'register') {
    document.querySelector('.nav-bar button:nth-child(1)').classList.add('active');
    document.getElementById('panel-register').classList.add('active');
  } else {
    document.querySelector('.nav-bar button:nth-child(2)').classList.add('active');
    document.getElementById('panel-search').classList.add('active');
    loadRecords();
    checkOverdueDocs();
  }
}

async function loadLookups() {
  const res = await fetch('/api/lookups');
  const data = await res.json();
  fillDataList('agency-list', data.agencies);
  fillDataList('staff-list', data.staff);
  fillDataList('cat-list', data.categories);
}

function fillDataList(id, items) {
  const dl = document.getElementById(id);
  dl.innerHTML = '';
  items.forEach(i => {
    const opt = document.createElement('option');
    opt.value = i;
    dl.appendChild(opt);
  });
}

async function saveDocument(e) {
  e.preventDefault();
  const payload = {
    received_date: document.getElementById('received_date').value,
    internal_doc_no: document.getElementById('internal_doc_no').value.trim(),
    sender_doc_no: document.getElementById('sender_doc_no').value.trim(),
    agency_name: document.getElementById('agency_name').value.trim(),
    staff_name: document.getElementById('staff_name').value.trim(),
    copy_type: document.getElementById('copy_type').value,
    handling_method: document.getElementById('handling_method').value,
    category_name: document.getElementById('category_name').value.trim(),
    is_archived: 0,
    subject: document.getElementById('subject').value.trim(),
    remarks: document.getElementById('remarks').value.trim()
  };

  const res = await fetch('/api/add', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  const result = await res.json();
  const msgSpan = document.getElementById('register-msg');
  if (result.success) {
    msgSpan.style.color = 'var(--success-text)';
    msgSpan.innerHTML = `✓ 已登錄收文：${payload.internal_doc_no}`;
    document.getElementById('docForm').reset();
    document.getElementById('received_date').valueAsDate = new Date();
    document.getElementById('copy_type').value = '正本';
    document.getElementById('handling_method').value = '未處理';
    loadLookups();
    setTimeout(() => { msgSpan.innerHTML = ''; }, 4000);
  } else {
    msgSpan.style.color = 'var(--danger-text)';
    msgSpan.innerHTML = `✕ 登錄失敗：${result.error}`;
  }
}

async function checkOverdueDocs() {
  const res = await fetch('/api/overdue');
  const overdueDocs = await res.json();
  const banner = document.getElementById('alert-banner');
  const list = document.getElementById('alert-list');
  
  if (overdueDocs.length > 0) {
    list.innerHTML = '';
    overdueDocs.forEach(d => {
      const li = document.createElement('li');
      li.innerHTML = `
        <span class="alert-tag">${d.internal_doc_no || '未編號'}</span>
        <span>已辦理 <strong>${d.days_passed}</strong> 天 ｜ 承辦員：${d.staff_name || '未指派'} ｜ 主旨：${d.subject}</span>
      `;
      list.appendChild(li);
    });
    banner.style.display = 'block';
  } else {
    banner.style.display = 'none';
  }
}

async function loadRecords() {
  const kw = document.getElementById('search-keyword').value;
  const arch = document.getElementById('search-archived').value;
  const d = document.getElementById('search-date').value;
  const query = new URLSearchParams({ kw, arch, date: d });
  
  const res = await fetch('/api/list?' + query.toString());
  currentRecords = await res.json();
  const tbody = document.getElementById('records-tbody');
  tbody.innerHTML = '';

  if (currentRecords.length === 0) {
    tbody.innerHTML = `<tr><td colspan="11" style="text-align:center; padding: 36px; color: var(--text-tertiary);">查無符合條件的公文紀錄</td></tr>`;
    return;
  }

  currentRecords.forEach(r => {
    const isOverdue = (!r.is_archived && r.days_passed > 10);
    let statusBadge = '';
    if (r.is_archived) {
      statusBadge = '<span class="badge badge-archived">已結案</span>';
    } else if (isOverdue) {
      statusBadge = `<span class="badge badge-overdue">逾期 ${r.days_passed} 天</span>`;
    } else {
      statusBadge = `<span class="badge badge-pending">辦理中 · ${r.days_passed}天</span>`;
    }

    const editBtn = `<button class="btn-icon-action" onclick="openEditModal(${r.doc_id})">編輯</button>`;
    const toggleBtn = r.is_archived 
      ? `<button class="btn-icon-action" onclick="toggleArchive(${r.doc_id}, 0)">回復未結</button>`
      : `<button class="btn-icon-action" onclick="toggleArchive(${r.doc_id}, 1)">結案</button>`;
    const deleteBtn = `<button class="btn-icon-action delete" onclick="deleteRecord(${r.doc_id}, '${r.internal_doc_no || r.subject.substring(0, 8)}')">刪除</button>`;

    const tr = document.createElement('tr');
    tr.className = 'clickable-row';
    tr.ondblclick = () => openEditModal(r.doc_id);
    tr.innerHTML = `
      <td style="font-family: var(--font-mono);">${r.received_date}</td>
      <td class="mono-cell">${r.internal_doc_no || '-'}</td>
      <td>${r.agency_name}</td>
      <td style="font-family: var(--font-mono); font-size:12px;">${r.sender_doc_no || '-'}</td>
      <td>${r.staff_name || '-'}</td>
      <td class="subject-cell" title="${r.subject}">${r.subject}</td>
      <td>${r.copy_type}</td>
      <td>${r.handling_method}</td>
      <td>${r.category_name || '-'}</td>
      <td>${statusBadge}</td>
      <td style="text-align: right;" onclick="event.stopPropagation()">
        <div class="action-group" style="justify-content: flex-end;">
          ${editBtn}${toggleBtn}${deleteBtn}
        </div>
      </td>
    `;
    tbody.appendChild(tr);
  });
}

function openEditModal(docId) {
  const r = currentRecords.find(item => item.doc_id === docId);
  if (!r) return;

  document.getElementById('edit_doc_id').value = r.doc_id;
  document.getElementById('edit_received_date').value = r.received_date;
  document.getElementById('edit_internal_doc_no').value = r.internal_doc_no || '';
  document.getElementById('edit_sender_doc_no').value = r.sender_doc_no || '';
  document.getElementById('edit_agency_name').value = r.agency_name || '';
  document.getElementById('edit_staff_name').value = r.staff_name || '';
  document.getElementById('edit_copy_type').value = r.copy_type || '正本';
  document.getElementById('edit_handling_method').value = r.handling_method || '未處理';
  document.getElementById('edit_category_name').value = r.category_name || '';
  document.getElementById('edit_remarks').value = r.remarks || '';
  document.getElementById('edit_subject').value = r.subject || '';

  document.getElementById('editModal').style.display = 'flex';
}

function closeEditModal() {
  document.getElementById('editModal').style.display = 'none';
}

async function submitEditForm(e) {
  e.preventDefault();
  const payload = {
    doc_id: parseInt(document.getElementById('edit_doc_id').value),
    received_date: document.getElementById('edit_received_date').value,
    internal_doc_no: document.getElementById('edit_internal_doc_no').value.trim(),
    sender_doc_no: document.getElementById('edit_sender_doc_no').value.trim(),
    agency_name: document.getElementById('edit_agency_name').value.trim(),
    staff_name: document.getElementById('edit_staff_name').value.trim(),
    copy_type: document.getElementById('edit_copy_type').value,
    handling_method: document.getElementById('edit_handling_method').value,
    category_name: document.getElementById('edit_category_name').value.trim(),
    remarks: document.getElementById('edit_remarks').value.trim(),
    subject: document.getElementById('edit_subject').value.trim()
  };

  const res = await fetch('/api/update', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  const result = await res.json();
  if (result.success) {
    closeEditModal();
    loadRecords();
    checkOverdueDocs();
    loadLookups();
  } else {
    alert('儲存失敗：' + result.error);
  }
}

async function toggleArchive(docId, newStatus) {
  await fetch('/api/toggle_archive', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ doc_id: docId, is_archived: newStatus })
  });
  loadRecords();
  checkOverdueDocs();
}

async function deleteRecord(docId, docNo) {
  if (confirm(`⚠️ 警告：確定要永久刪除【${docNo}】這筆公文紀錄嗎？此動作無法復原！`)) {
    await fetch('/api/delete', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ doc_id: docId })
    });
    loadRecords();
    checkOverdueDocs();
  }
}

loadLookups();
</script>
</body>
</html>
"""

# ==================== 伺服器請求處理 ====================
class OfficialDocHandler(http.server.BaseHTTPRequestHandler):
    def _send_json(self, data, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        
        if parsed.path == '/' or parsed.path == '/index.html':
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(HTML_PAGE.encode('utf-8'))
            
        elif parsed.path == '/api/lookups':
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            agencies = [r[0] for r in cursor.execute("SELECT agency_name FROM agencies ORDER BY agency_name").fetchall()]
            staff = [r[0] for r in cursor.execute("SELECT staff_name FROM staff ORDER BY staff_name").fetchall()]
            categories = [r[0] for r in cursor.execute("SELECT category_name FROM project_categories ORDER BY category_name").fetchall()]
            conn.close()
            self._send_json({"agencies": agencies, "staff": staff, "categories": categories})

        elif parsed.path == '/api/overdue':
            sql = """
                SELECT d.doc_id, d.internal_doc_no, d.subject, s.staff_name,
                       CAST(julianday('now', 'localtime') - julianday(d.received_date) AS INTEGER) AS days_passed
                FROM incoming_documents d
                LEFT JOIN staff s ON d.staff_id = s.staff_id
                WHERE d.is_archived = 0 AND (julianday('now', 'localtime') - julianday(d.received_date)) > 10
                ORDER BY d.received_date ASC
            """
            conn = sqlite3.connect(DB_FILE)
            conn.row_factory = sqlite3.Row
            rows = [dict(r) for r in conn.execute(sql).fetchall()]
            conn.close()
            self._send_json(rows)

        elif parsed.path == '/api/list':
            qs = urllib.parse.parse_qs(parsed.query)
            kw = qs.get('kw', [''])[0].strip()
            arch = qs.get('arch', [''])[0].strip()
            date_filter = qs.get('date', [''])[0].strip()
            
            sql = """
                SELECT d.doc_id, d.received_date, d.internal_doc_no, a.agency_name, d.sender_doc_no,
                       s.staff_name, d.subject, d.copy_type, d.handling_method, p.category_name,
                       d.is_archived, d.remarks,
                       CAST(julianday('now', 'localtime') - julianday(d.received_date) AS INTEGER) AS days_passed
                FROM incoming_documents d
                LEFT JOIN agencies a ON d.agency_id = a.agency_id
                LEFT JOIN staff s ON d.staff_id = s.staff_id
                LEFT JOIN project_categories p ON d.category_id = p.category_id
                WHERE 1=1
            """
            params = []
            if kw:
                sql += " AND (d.subject LIKE ? OR d.internal_doc_no LIKE ? OR d.sender_doc_no LIKE ? OR a.agency_name LIKE ? OR d.remarks LIKE ?)"
                pattern = f"%{kw}%"
                params.extend([pattern, pattern, pattern, pattern, pattern])
            
            if arch == '0':
                sql += " AND d.is_archived = 0"
            elif arch == '1':
                sql += " AND d.is_archived = 1"
            elif arch == 'overdue':
                sql += " AND d.is_archived = 0 AND (julianday('now', 'localtime') - julianday(d.received_date)) > 10"
                
            if date_filter:
                sql += " AND d.received_date = ?"
                params.append(date_filter)
                
            sql += " ORDER BY d.received_date DESC, d.doc_id DESC"
            
            conn = sqlite3.connect(DB_FILE)
            conn.row_factory = sqlite3.Row
            rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
            conn.close()
            self._send_json(rows)

        elif parsed.path == '/api/export':
            conn = sqlite3.connect(DB_FILE)
            cursor = conn.cursor()
            cursor.execute("""
                SELECT d.received_date, d.internal_doc_no, a.agency_name, d.sender_doc_no,
                       s.staff_name, d.subject, d.copy_type, d.handling_method, p.category_name,
                       CASE d.is_archived WHEN 1 THEN '已結案' ELSE '未結案' END,
                       CAST(julianday('now', 'localtime') - julianday(d.received_date) AS INTEGER),
                       d.remarks
                FROM incoming_documents d
                LEFT JOIN agencies a ON d.agency_id = a.agency_id
                LEFT JOIN staff s ON d.staff_id = s.staff_id
                LEFT JOIN project_categories p ON d.category_id = p.category_id
                ORDER BY d.received_date DESC, d.doc_id DESC
            """)
            rows = cursor.fetchall()
            conn.close()

            output = io.StringIO()
            output.write('\ufeff')
            writer = csv.writer(output)
            writer.writerow(['收文日', '核火收文字號', '來文單位', '來文字號', '承辦員', '公文主旨', '正副本', '處理方式', '分類計畫', '狀態', '辦理天數', '備註'])
            writer.writerows(rows)
            
            data_bytes = output.getvalue().encode('utf-8-sig')
            self.send_response(200)
            self.send_header('Content-Type', 'text/csv; charset=utf-8')
            self.send_header('Content-Disposition', f'attachment; filename=incoming_docs_{datetime.now().strftime("%Y%m%d")}.csv')
            self.end_headers()
            self.wfile.write(data_bytes)
        else:
            self.send_error(404, "Not Found")

    def do_POST(self):
        length = int(self.headers.get('Content-Length', 0))
        post_data = self.rfile.read(length)
        data = json.loads(post_data.decode('utf-8'))
        
        # 1. 登記新公文
        if self.path == '/api/add':
            conn = sqlite3.connect(DB_FILE)
            conn.execute("PRAGMA foreign_keys = ON;")
            cursor = conn.cursor()
            
            cursor.execute("INSERT OR IGNORE INTO agencies (agency_name) VALUES (?)", (data['agency_name'],))
            cursor.execute("SELECT agency_id FROM agencies WHERE agency_name = ?", (data['agency_name'],))
            agency_id = cursor.fetchone()[0]

            staff_id = None
            if data.get('staff_name'):
                cursor.execute("INSERT OR IGNORE INTO staff (staff_name) VALUES (?)", (data['staff_name'],))
                cursor.execute("SELECT staff_id FROM staff WHERE staff_name = ?", (data['staff_name'],))
                staff_id = cursor.fetchone()[0]

            category_id = None
            if data.get('category_name'):
                cursor.execute("INSERT OR IGNORE INTO project_categories (category_name) VALUES (?)", (data['category_name'],))
                cursor.execute("SELECT category_id FROM project_categories WHERE category_name = ?", (data['category_name'],))
                category_id = cursor.fetchone()[0]

            cursor.execute("""
                INSERT INTO incoming_documents (
                    is_archived, received_date, agency_id, sender_doc_no, internal_doc_no,
                    staff_id, subject, copy_type, handling_method, category_id, remarks
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (data.get('is_archived', 0), data['received_date'], agency_id, data['sender_doc_no'],
                  data['internal_doc_no'], staff_id, data['subject'], data['copy_type'],
                  data['handling_method'], category_id, data['remarks']))
            conn.commit()
            conn.close()
            self._send_json({"success": True})

        # 2. 編輯修改公文
        elif self.path == '/api/update':
            conn = sqlite3.connect(DB_FILE)
            conn.execute("PRAGMA foreign_keys = ON;")
            cursor = conn.cursor()
            
            cursor.execute("INSERT OR IGNORE INTO agencies (agency_name) VALUES (?)", (data['agency_name'],))
            cursor.execute("SELECT agency_id FROM agencies WHERE agency_name = ?", (data['agency_name'],))
            agency_id = cursor.fetchone()[0]

            staff_id = None
            if data.get('staff_name'):
                cursor.execute("INSERT OR IGNORE INTO staff (staff_name) VALUES (?)", (data['staff_name'],))
                cursor.execute("SELECT staff_id FROM staff WHERE staff_name = ?", (data['staff_name'],))
                staff_id = cursor.fetchone()[0]

            category_id = None
            if data.get('category_name'):
                cursor.execute("INSERT OR IGNORE INTO project_categories (category_name) VALUES (?)", (data['category_name'],))
                cursor.execute("SELECT category_id FROM project_categories WHERE category_name = ?", (data['category_name'],))
                category_id = cursor.fetchone()[0]

            cursor.execute("""
                UPDATE incoming_documents SET
                    received_date = ?,
                    internal_doc_no = ?,
                    sender_doc_no = ?,
                    agency_id = ?,
                    staff_id = ?,
                    copy_type = ?,
                    handling_method = ?,
                    category_id = ?,
                    remarks = ?,
                    subject = ?
                WHERE doc_id = ?
            """, (data['received_date'], data['internal_doc_no'], data['sender_doc_no'],
                  agency_id, staff_id, data['copy_type'], data['handling_method'],
                  category_id, data['remarks'], data['subject'], data['doc_id']))
            conn.commit()
            conn.close()
            self._send_json({"success": True})

        # 3. 切換結案狀態
        elif self.path == '/api/toggle_archive':
            doc_id = data.get('doc_id')
            new_status = data.get('is_archived')
            new_handling = '存查' if new_status == 1 else '未處理'
            conn = sqlite3.connect(DB_FILE)
            conn.execute("UPDATE incoming_documents SET is_archived = ?, handling_method = ? WHERE doc_id = ?", 
                         (new_status, new_handling, doc_id))
            conn.commit()
            conn.close()
            self._send_json({"success": True})

        # 4. 刪除公文紀錄
        elif self.path == '/api/delete':
            doc_id = data.get('doc_id')
            conn = sqlite3.connect(DB_FILE)
            conn.execute("DELETE FROM incoming_documents WHERE doc_id = ?", (doc_id,))
            conn.commit()
            conn.close()
            self._send_json({"success": True})

# ==================== 伺服器啟動 ====================
if __name__ == '__main__':
    init_db()
    server_address = ('127.0.0.1', PORT)
    httpd = http.server.HTTPServer(server_address, OfficialDocHandler)
    print(f"公文系統伺服器已啟動：http://127.0.0.1:{PORT}")
    print("正在開啟瀏覽器...")
    webbrowser.open(f"http://127.0.0.1:{PORT}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n系統已停止。")
        httpd.server_close()