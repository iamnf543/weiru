use std::path::PathBuf;

use chrono::Local;
use csv::WriterBuilder;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use tauri::{AppHandle, State};
use tauri_plugin_dialog::DialogExt;

use crate::{DatabasePath, db, models::DocumentInput};

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct AppInfo {
    pub version: &'static str,
    pub database_path: String,
    pub overdue_days: i64,
}

#[derive(Debug, Default, Deserialize)]
pub struct DocumentFilter {
    #[serde(default)]
    pub kw: String,
    #[serde(default)]
    pub arch: String,
    #[serde(default)]
    pub date: String,
}

async fn run_db<T, F>(path: PathBuf, action: F) -> Result<T, String>
where
    T: Send + 'static,
    F: FnOnce(PathBuf) -> rusqlite::Result<T> + Send + 'static,
{
    tauri::async_runtime::spawn_blocking(move || action(path))
        .await
        .map_err(|error| format!("資料庫工作未完成：{error}"))?
        .map_err(|error| format!("資料庫操作失敗：{error}"))
}

#[tauri::command]
pub fn get_app_info(state: State<'_, DatabasePath>) -> AppInfo {
    AppInfo {
        version: env!("CARGO_PKG_VERSION"),
        database_path: state.0.display().to_string(),
        overdue_days: db::OVERDUE_DAYS,
    }
}

#[tauri::command]
pub async fn get_lookups(state: State<'_, DatabasePath>) -> Result<Value, String> {
    run_db(state.0.clone(), |path| db::lookups(&path)).await
}

#[tauri::command]
pub async fn list_documents(
    state: State<'_, DatabasePath>,
    filter: DocumentFilter,
) -> Result<Vec<Value>, String> {
    let keyword = filter.kw.trim().to_owned();
    let archived = filter.arch.trim().to_owned();
    let date = filter.date.trim().to_owned();
    run_db(state.0.clone(), move |path| {
        db::list(&path, &keyword, &archived, &date)
    })
    .await
}

#[tauri::command]
pub async fn list_overdue(state: State<'_, DatabasePath>) -> Result<Vec<Value>, String> {
    run_db(state.0.clone(), |path| db::overdue(&path)).await
}

#[tauri::command]
pub async fn add_document(
    state: State<'_, DatabasePath>,
    mut document: DocumentInput,
) -> Result<i64, String> {
    db::validate_document(&mut document)?;
    run_db(state.0.clone(), move |path| db::add(&path, &document)).await
}

#[tauri::command]
pub async fn update_document(
    state: State<'_, DatabasePath>,
    doc_id: i64,
    mut document: DocumentInput,
) -> Result<(), String> {
    if doc_id <= 0 {
        return Err("公文編號無效。".into());
    }
    db::validate_document(&mut document)?;
    let updated = run_db(state.0.clone(), move |path| {
        db::update(&path, doc_id, &document)
    })
    .await?;
    if !updated {
        return Err("找不到這筆公文紀錄。".into());
    }
    Ok(())
}

#[tauri::command]
pub async fn toggle_archive(
    state: State<'_, DatabasePath>,
    doc_id: i64,
    is_archived: i64,
) -> Result<(), String> {
    if doc_id <= 0 || ![0, 1].contains(&is_archived) {
        return Err("公文編號或結案狀態無效。".into());
    }
    let updated = run_db(state.0.clone(), move |path| {
        db::toggle_archive(&path, doc_id, is_archived)
    })
    .await?;
    if !updated {
        return Err("找不到這筆公文紀錄。".into());
    }
    Ok(())
}

#[tauri::command]
pub async fn delete_document(state: State<'_, DatabasePath>, doc_id: i64) -> Result<(), String> {
    if doc_id <= 0 {
        return Err("公文編號無效。".into());
    }
    let deleted = run_db(state.0.clone(), move |path| db::delete(&path, doc_id)).await?;
    if !deleted {
        return Err("找不到這筆公文紀錄。".into());
    }
    Ok(())
}

#[tauri::command]
pub async fn export_csv(
    app: AppHandle,
    state: State<'_, DatabasePath>,
) -> Result<Option<String>, String> {
    let rows = run_db(state.0.clone(), |path| db::export(&path)).await?;
    let filename = format!("incoming_docs_{}.csv", Local::now().format("%Y%m%d"));
    let Some(file) = app
        .dialog()
        .file()
        .set_file_name(&filename)
        .add_filter("CSV", &["csv"])
        .blocking_save_file()
    else {
        return Ok(None);
    };
    let path = file
        .into_path()
        .map_err(|error| format!("無法使用選取的檔案路徑：{error}"))?;
    let mut writer = WriterBuilder::new().from_writer(Vec::new());
    writer
        .write_record([
            "收文日",
            "核火收文字號",
            "來文單位",
            "來文字號",
            "承辦員",
            "公文主旨",
            "正副本",
            "處理方式",
            "分類計畫",
            "狀態",
            "辦理天數",
            "備註",
        ])
        .map_err(|error| format!("CSV 標題寫入失敗：{error}"))?;
    for row in rows {
        writer
            .write_record(row)
            .map_err(|error| format!("CSV 資料寫入失敗：{error}"))?;
    }
    let content = writer
        .into_inner()
        .map_err(|error| format!("CSV 資料整理失敗：{}", error.into_error()))?;
    let mut bytes = Vec::with_capacity(content.len() + 3);
    bytes.extend_from_slice(&[0xEF, 0xBB, 0xBF]);
    bytes.extend_from_slice(&content);
    let output_path = path.clone();
    tauri::async_runtime::spawn_blocking(move || std::fs::write(&output_path, bytes))
        .await
        .map_err(|error| format!("CSV 儲存未完成：{error}"))?
        .map_err(|error| format!("CSV 儲存失敗：{error}"))?;
    Ok(Some(path.display().to_string()))
}

#[tauri::command]
pub async fn export_pdf(app: AppHandle) -> Result<Option<String>, String> {
    let filename = format!("公文調閱報表_{}.pdf", Local::now().format("%Y%m%d"));
    let Some(file) = app
        .dialog()
        .file()
        .set_file_name(&filename)
        .add_filter("PDF", &["pdf"])
        .blocking_save_file()
    else {
        return Ok(None);
    };
    let mut path = file
        .into_path()
        .map_err(|error| format!("無法使用選取的檔案路徑：{error}"))?;
    if path.extension().is_none() {
        path.set_extension("pdf");
    }

    #[cfg(windows)]
    print_webview_to_pdf(&app, path.clone())?;

    #[cfg(not(windows))]
    return Err("PDF 直接匯出目前僅支援 Windows。".into());

    Ok(Some(path.display().to_string()))
}

#[cfg(windows)]
fn print_webview_to_pdf(app: &AppHandle, path: PathBuf) -> Result<(), String> {
    use std::{
        os::windows::ffi::OsStrExt,
        sync::mpsc,
    };

    use tauri::Manager;
    use webview2_com::{
        Microsoft::Web::WebView2::Win32::{
            COREWEBVIEW2_PRINT_ORIENTATION_LANDSCAPE, ICoreWebView2_7,
            ICoreWebView2Environment6,
        },
        PrintToPdfCompletedHandler,
    };
    use windows::core::{Error, HRESULT, Interface, PCWSTR};

    let window = app
        .get_webview_window("main")
        .ok_or_else(|| "找不到主視窗。".to_owned())?;
    let (sender, receiver) = mpsc::channel();
    window
        .with_webview(move |webview| {
            let result = (|| {
                let environment = webview
                    .environment()
                    .cast::<ICoreWebView2Environment6>()
                    .map_err(|error| error.to_string())?;
                let settings = unsafe {
                    environment
                        .CreatePrintSettings()
                        .map_err(|error| error.to_string())?
                };
                unsafe {
                    settings
                        .SetOrientation(COREWEBVIEW2_PRINT_ORIENTATION_LANDSCAPE)
                        .map_err(|error| error.to_string())?;
                    settings
                        .SetPageWidth(11.69)
                        .map_err(|error| error.to_string())?;
                    settings
                        .SetPageHeight(8.27)
                        .map_err(|error| error.to_string())?;
                    settings
                        .SetShouldPrintBackgrounds(true)
                        .map_err(|error| error.to_string())?;
                    settings
                        .SetShouldPrintHeaderAndFooter(false)
                        .map_err(|error| error.to_string())?;
                }
                let core = unsafe {
                    webview
                        .controller()
                        .CoreWebView2()
                        .map_err(|error| error.to_string())?
                };
                let core = core
                    .cast::<ICoreWebView2_7>()
                    .map_err(|error| error.to_string())?;
                let path_wide = path
                    .as_os_str()
                    .encode_wide()
                    .chain(std::iter::once(0))
                    .collect::<Vec<_>>();
                PrintToPdfCompletedHandler::wait_for_async_operation(
                    Box::new(move |handler| unsafe {
                        core.PrintToPdf(
                            PCWSTR::from_raw(path_wide.as_ptr()),
                            &settings,
                            &handler,
                        )
                        .map_err(Into::into)
                    }),
                    Box::new(|status, succeeded| {
                        status?;
                        if succeeded {
                            Ok(())
                        } else {
                            Err(Error::new(HRESULT(0x80004005u32 as i32), "PDF 輸出失敗"))
                        }
                    }),
                )
                .map_err(|error| error.to_string())
            })();
            let _ = sender.send(result);
        })
        .map_err(|error| format!("無法啟動 PDF 輸出：{error}"))?;
    receiver
        .recv()
        .map_err(|error| format!("PDF 輸出未完成：{error}"))?
}
