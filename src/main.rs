#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod commands;
mod db;
mod models;

use std::path::PathBuf;

use clap::Parser;
use tauri::Manager;

#[derive(Clone)]
pub struct DatabasePath(pub PathBuf);

#[derive(Debug, Parser)]
#[command(name = "weiru-docs", about = "Weiru 本機公文管理程式")]
struct Args {
    /// 指定既有 SQLite 資料庫檔案
    #[arg(long)]
    db: Option<PathBuf>,
}

fn main() {
    let db_override = match Args::try_parse() {
        Ok(args) => args.db,
        Err(error) => {
            let message = error.to_string();
            let log_path = std::env::var_os("LOCALAPPDATA")
                .map(PathBuf::from)
                .map(|path| {
                    path.join("tw.weiru.document-manager")
                        .join("startup-error.log")
                })
                .unwrap_or_else(|| std::env::temp_dir().join("startup-error.log"));
            if let Some(parent) = log_path.parent() {
                let _ = std::fs::create_dir_all(parent);
            }
            let _ = std::fs::write(log_path, message);
            return;
        }
    };

    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .setup(move |app| {
            let db_path = match db_override.clone() {
                Some(path) if path.is_absolute() => path,
                Some(path) => std::env::current_dir()?.join(path),
                None => app
                    .path()
                    .app_local_data_dir()?
                    .join("official_documents.db"),
            };
            if let Some(parent) = db_path.parent() {
                std::fs::create_dir_all(parent)?;
            }
            db::initialize(&db_path)?;
            app.manage(DatabasePath(db_path));
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            commands::get_app_info,
            commands::get_lookups,
            commands::list_documents,
            commands::list_overdue,
            commands::add_document,
            commands::update_document,
            commands::toggle_archive,
            commands::delete_document,
            commands::export_csv,
            commands::export_pdf
        ])
        .run(tauri::generate_context!())
        .expect("Weiru 啟動失敗");
}
