# Weiru 公文管理

Weiru 是 Windows 本機桌面程式，以 Rust、Tauri 2 與 SQLite 管理收文資料。程式直接開啟桌面視窗，不啟動 HTTP 伺服器，也不會另開瀏覽器。原始 Python 版保留在 `app.py`，供功能比對。

## 開發與啟動

需要 Rust stable、Windows 11 開發工具，以及 WebView2 Runtime。這台開發機沒有 Visual Studio Build Tools 的 C++ 元件（包含 MSVC linker `link.exe`），因此使用 GNU toolchain 建置：

```powershell
cargo +stable-x86_64-pc-windows-gnu install tauri-cli --version '^2' --locked
cargo +stable-x86_64-pc-windows-gnu tauri dev --target x86_64-pc-windows-gnu
```

若已安裝 Visual Studio Build Tools 的「使用 C++ 的桌面開發」元件，也可改用 MSVC：

```powershell
cargo install tauri-cli --version '^2'
cargo tauri dev
```

預設資料庫會建立在目前 Windows 使用者的本機應用程式資料目錄，檔名為 `official_documents.db`。指定舊資料庫：

```powershell
cargo +stable-x86_64-pc-windows-gnu tauri dev --target x86_64-pc-windows-gnu -- --db 'D:\資料\official_documents.db'
```

MSVC 環境則使用 `cargo tauri dev -- --db 'D:\資料\official_documents.db'`。

關閉視窗即可結束程式。登記、編輯、刪除、結案、搜尋與 CSV 匯出都在本機執行。

## 建置

```powershell
cargo +stable-x86_64-pc-windows-gnu tauri build --target x86_64-pc-windows-gnu
```

已安裝 Visual Studio Build Tools 時，可改用 `cargo tauri build`。

NSIS 安裝程式會輸出在 `target\release\bundle\nsis`。安裝後可以從開始選單或桌面捷徑啟動。程式內含 SQLite，不需要 Python、Node.js 或資料庫伺服器；Windows 11 提供 WebView2 Runtime。

## 直接啟動

已建置版本放在 `dist`。請讓 `Weiru.exe` 與 `WebView2Loader.dll` 留在同一個資料夾，再雙擊 `Weiru.exe`。Windows 11 會使用系統提供的 WebView2 Runtime。

本機重建可使用：

```powershell
cargo +stable-x86_64-pc-windows-gnu build --release --target x86_64-pc-windows-gnu
```

## 資料與備份

資料沿用原版的四張 SQLite 表：`agencies`、`staff`、`project_categories`、`incoming_documents`。可從「查詢與調閱」頁面查看資料庫完整路徑，並用 CSV 匯出全部公文。請在關閉程式後備份 `.db` 檔案。

CSV 會使用 UTF-8 BOM，欄位順序與原版相同。匯出不套用畫面上的搜尋與篩選條件。

介面字型檔隨程式放在 `web\assets\fonts`，授權文件也放在同一個資料夾；程式不需要連線下載字型。
