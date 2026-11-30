use std::path::Path;

use chrono::NaiveDate;
use rusqlite::{Connection, OptionalExtension, params, types::Value as SqlValue};
use serde_json::{Value, json};

use crate::models::DocumentInput;

const SCHEMA: &str = include_str!("../sql/init.sql");
const DAYS_PASSED: &str =
    "CAST(julianday(date('now', 'localtime')) - julianday(d.received_date) AS INTEGER)";
pub const OVERDUE_DAYS: i64 = 10;

pub fn connect(path: &Path) -> rusqlite::Result<Connection> {
    let conn = Connection::open(path)?;
    conn.pragma_update(None, "foreign_keys", "ON")?;
    conn.busy_timeout(std::time::Duration::from_secs(5))?;
    Ok(conn)
}

pub fn initialize(path: &Path) -> rusqlite::Result<()> {
    let conn = connect(path)?;
    conn.execute_batch(SCHEMA)
}

pub fn lookups(path: &Path) -> rusqlite::Result<Value> {
    let conn = connect(path)?;
    let agencies = read_names(
        &conn,
        "SELECT agency_name FROM agencies ORDER BY agency_name",
    )?;
    let staff = read_names(&conn, "SELECT staff_name FROM staff ORDER BY staff_name")?;
    let categories = read_names(
        &conn,
        "SELECT category_name FROM project_categories ORDER BY category_name",
    )?;
    Ok(json!({"agencies": agencies, "staff": staff, "categories": categories}))
}

fn read_names(conn: &Connection, sql: &str) -> rusqlite::Result<Vec<String>> {
    let mut stmt = conn.prepare(sql)?;
    stmt.query_map([], |row| row.get(0))?.collect()
}

pub fn list(
    path: &Path,
    keyword: &str,
    archived: &str,
    date: &str,
) -> rusqlite::Result<Vec<Value>> {
    let conn = connect(path)?;
    let mut sql = format!(
        "SELECT d.doc_id, d.received_date, d.internal_doc_no, a.agency_name, d.sender_doc_no,
                s.staff_name, d.subject, d.copy_type, d.handling_method, p.category_name,
                d.is_archived, d.remarks, {DAYS_PASSED} AS days_passed
         FROM incoming_documents d
         LEFT JOIN agencies a ON d.agency_id = a.agency_id
         LEFT JOIN staff s ON d.staff_id = s.staff_id
         LEFT JOIN project_categories p ON d.category_id = p.category_id
         WHERE 1=1"
    );
    let mut values: Vec<SqlValue> = Vec::new();

    if !keyword.is_empty() {
        sql.push_str(" AND (d.subject LIKE ? ESCAPE '\\' OR d.internal_doc_no LIKE ? ESCAPE '\\' OR d.sender_doc_no LIKE ? ESCAPE '\\' OR a.agency_name LIKE ? ESCAPE '\\' OR d.remarks LIKE ? ESCAPE '\\')");
        let escaped = keyword
            .replace('\\', "\\\\")
            .replace('%', "\\%")
            .replace('_', "\\_");
        let pattern = format!("%{escaped}%");
        values.extend(std::iter::repeat_n(SqlValue::Text(pattern), 5));
    }
    match archived {
        "0" => sql.push_str(" AND d.is_archived = 0"),
        "1" => sql.push_str(" AND d.is_archived = 1"),
        "overdue" => {
            sql.push_str(&format!(" AND d.is_archived = 0 AND ({DAYS_PASSED}) > ?"));
            values.push(SqlValue::Integer(OVERDUE_DAYS));
        }
        _ => {}
    }
    if !date.is_empty() {
        sql.push_str(" AND d.received_date = ?");
        values.push(SqlValue::Text(date.to_owned()));
    }
    sql.push_str(" ORDER BY d.received_date DESC, d.doc_id DESC");

    let mut stmt = conn.prepare(&sql)?;
    let rows = stmt.query_map(rusqlite::params_from_iter(values.iter()), |row| {
        Ok(json!({
            "doc_id": row.get::<_, i64>(0)?,
            "received_date": row.get::<_, String>(1)?,
            "internal_doc_no": row.get::<_, Option<String>>(2)?.unwrap_or_default(),
            "agency_name": row.get::<_, Option<String>>(3)?,
            "sender_doc_no": row.get::<_, Option<String>>(4)?,
            "staff_name": row.get::<_, Option<String>>(5)?,
            "subject": row.get::<_, String>(6)?,
            "copy_type": row.get::<_, String>(7)?,
            "handling_method": row.get::<_, Option<String>>(8)?,
            "category_name": row.get::<_, Option<String>>(9)?,
            "is_archived": row.get::<_, i64>(10)?,
            "remarks": row.get::<_, Option<String>>(11)?,
            "days_passed": row.get::<_, i64>(12)?
        }))
    })?;
    rows.collect()
}

pub fn overdue(path: &Path) -> rusqlite::Result<Vec<Value>> {
    let conn = connect(path)?;
    let sql = format!(
        "SELECT d.doc_id, d.internal_doc_no, d.subject, s.staff_name, {DAYS_PASSED} AS days_passed
         FROM incoming_documents d LEFT JOIN staff s ON d.staff_id = s.staff_id
         WHERE d.is_archived = 0 AND ({DAYS_PASSED}) > ?1
         ORDER BY d.received_date ASC"
    );
    let mut stmt = conn.prepare(&sql)?;
    stmt.query_map([OVERDUE_DAYS], |row| {
        Ok(json!({
            "doc_id": row.get::<_, i64>(0)?,
            "internal_doc_no": row.get::<_, Option<String>>(1)?.unwrap_or_default(),
            "subject": row.get::<_, String>(2)?,
            "staff_name": row.get::<_, Option<String>>(3)?,
            "days_passed": row.get::<_, i64>(4)?
        }))
    })?
    .collect()
}

pub fn add(path: &Path, doc: &DocumentInput) -> rusqlite::Result<i64> {
    let mut conn = connect(path)?;
    let tx = conn.transaction()?;
    let (agency_id, staff_id, category_id) = upsert_lookups(&tx, doc)?;
    tx.execute(
        "INSERT INTO incoming_documents (is_archived, received_date, agency_id, sender_doc_no, internal_doc_no,
         staff_id, subject, copy_type, handling_method, category_id, remarks)
         VALUES (0, ?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10)",
        params![doc.received_date, agency_id, empty_to_none(&doc.sender_doc_no), doc.internal_doc_no,
            staff_id, doc.subject, doc.copy_type, doc.handling_method, category_id, empty_to_none(&doc.remarks)],
    )?;
    let id = tx.last_insert_rowid();
    tx.commit()?;
    Ok(id)
}

pub fn update(path: &Path, id: i64, doc: &DocumentInput) -> rusqlite::Result<bool> {
    let mut conn = connect(path)?;
    let tx = conn.transaction()?;
    let exists: bool = tx.query_row(
        "SELECT EXISTS(SELECT 1 FROM incoming_documents WHERE doc_id=?1)",
        [id],
        |row| row.get(0),
    )?;
    if !exists {
        return Ok(false);
    }
    let (agency_id, staff_id, category_id) = upsert_lookups(&tx, doc)?;
    let count = tx.execute(
        "UPDATE incoming_documents SET received_date=?1, internal_doc_no=?2, sender_doc_no=?3, agency_id=?4,
         staff_id=?5, copy_type=?6, handling_method=?7, category_id=?8, remarks=?9, subject=?10
         WHERE doc_id=?11",
        params![doc.received_date, doc.internal_doc_no, empty_to_none(&doc.sender_doc_no), agency_id,
            staff_id, doc.copy_type, doc.handling_method, category_id, empty_to_none(&doc.remarks), doc.subject, id],
    )?;
    tx.commit()?;
    Ok(count == 1)
}

pub fn toggle_archive(path: &Path, id: i64, archived: i64) -> rusqlite::Result<bool> {
    // 刻意不同於 app.py（原 Python 版會覆寫處理方式），避免結案造成資料遺失。
    let conn = connect(path)?;
    Ok(conn.execute(
        "UPDATE incoming_documents SET is_archived=?1 WHERE doc_id=?2",
        params![archived, id],
    )? == 1)
}

pub fn delete(path: &Path, id: i64) -> rusqlite::Result<bool> {
    let conn = connect(path)?;
    Ok(conn.execute("DELETE FROM incoming_documents WHERE doc_id=?1", [id])? == 1)
}

fn upsert_lookups(
    tx: &rusqlite::Transaction<'_>,
    doc: &DocumentInput,
) -> rusqlite::Result<(i64, Option<i64>, Option<i64>)> {
    tx.execute(
        "INSERT OR IGNORE INTO agencies (agency_name) VALUES (?1)",
        [&doc.agency_name],
    )?;
    let agency_id = tx.query_row(
        "SELECT agency_id FROM agencies WHERE agency_name=?1",
        [&doc.agency_name],
        |row| row.get(0),
    )?;
    let staff_id = optional_lookup(tx, "staff", "staff_name", "staff_id", &doc.staff_name)?;
    let category_id = optional_lookup(
        tx,
        "project_categories",
        "category_name",
        "category_id",
        &doc.category_name,
    )?;
    Ok((agency_id, staff_id, category_id))
}

fn optional_lookup(
    tx: &rusqlite::Transaction<'_>,
    table: &str,
    column: &str,
    id_column: &str,
    name: &str,
) -> rusqlite::Result<Option<i64>> {
    let name = name.trim();
    if name.is_empty() {
        return Ok(None);
    }
    let insert = format!("INSERT OR IGNORE INTO {table} ({column}) VALUES (?1)");
    tx.execute(&insert, [name])?;
    let select = format!("SELECT {id_column} FROM {table} WHERE {column}=?1");
    tx.query_row(&select, [name], |row| row.get(0)).optional()
}

fn empty_to_none(value: &str) -> Option<&str> {
    let value = value.trim();
    (!value.is_empty()).then_some(value)
}

pub fn export(path: &Path) -> rusqlite::Result<Vec<Vec<String>>> {
    let conn = connect(path)?;
    let sql = format!(
        "SELECT d.received_date, d.internal_doc_no, a.agency_name, d.sender_doc_no, s.staff_name, d.subject,
         d.copy_type, d.handling_method, p.category_name,
         CASE d.is_archived WHEN 1 THEN '已結案' ELSE '未結案' END,
         {DAYS_PASSED}, d.remarks
         FROM incoming_documents d
         LEFT JOIN agencies a ON d.agency_id=a.agency_id
         LEFT JOIN staff s ON d.staff_id=s.staff_id
         LEFT JOIN project_categories p ON d.category_id=p.category_id
         ORDER BY d.received_date DESC, d.doc_id DESC"
    );
    let mut stmt = conn.prepare(&sql)?;
    let rows = stmt.query_map([], |row| {
        let mut values = Vec::with_capacity(12);
        for index in 0..12 {
            if index == 10 {
                values.push(
                    row.get::<_, Option<i64>>(index)?
                        .map(|value| value.to_string())
                        .unwrap_or_default(),
                );
            } else {
                values.push(row.get::<_, Option<String>>(index)?.unwrap_or_default());
            }
        }
        Ok(values)
    })?;
    rows.collect()
}

pub fn validate_document(doc: &mut DocumentInput) -> Result<(), String> {
    doc.received_date = doc.received_date.trim().to_owned();
    doc.internal_doc_no = doc.internal_doc_no.trim().to_owned();
    doc.agency_name = doc.agency_name.trim().to_owned();
    doc.subject = doc.subject.trim().to_owned();
    for field in [
        &mut doc.sender_doc_no,
        &mut doc.staff_name,
        &mut doc.copy_type,
        &mut doc.handling_method,
        &mut doc.category_name,
        &mut doc.remarks,
    ] {
        *field = field.trim().to_owned();
    }
    if NaiveDate::parse_from_str(&doc.received_date, "%Y-%m-%d").is_err() {
        return Err("收文日期格式無效，請使用 YYYY-MM-DD。".into());
    }
    if doc.internal_doc_no.is_empty() {
        return Err("請輸入核火收文字號。".into());
    }
    if doc.agency_name.is_empty() {
        return Err("請輸入來文單位。".into());
    }
    if doc.subject.is_empty() {
        return Err("請輸入公文主旨。".into());
    }
    if !["正本", "副本", "抄件"].contains(&doc.copy_type.as_str()) {
        return Err("正本／副本欄位內容無效。".into());
    }
    if !["未處理", "存查", "函覆", "轉發", "會辦", "其他"].contains(&doc.handling_method.as_str())
    {
        return Err("處理方式欄位內容無效。".into());
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{SystemTime, UNIX_EPOCH};

    fn valid_document() -> DocumentInput {
        DocumentInput {
            received_date: "2026-11-12".into(),
            internal_doc_no: "府收字第001號".into(),
            sender_doc_no: "來文字號".into(),
            agency_name: "測試機關".into(),
            staff_name: "測試承辦".into(),
            subject: "測試主旨".into(),
            copy_type: "正本".into(),
            handling_method: "函覆".into(),
            category_name: "測試分類".into(),
            remarks: "測試備註".into(),
        }
    }

    fn temporary_db_path() -> std::path::PathBuf {
        let nonce = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        std::env::temp_dir().join(format!("weiru-docs-test-{}-{nonce}.db", std::process::id()))
    }

    #[test]
    fn validate_document_accepts_valid_input_and_rejects_invalid_fields() {
        let mut doc = valid_document();
        assert!(validate_document(&mut doc).is_ok());

        let mut invalid = valid_document();
        invalid.received_date = "2026/11/12".into();
        assert!(validate_document(&mut invalid).is_err());
        let mut invalid = valid_document();
        invalid.internal_doc_no.clear();
        assert!(validate_document(&mut invalid).is_err());
        let mut invalid = valid_document();
        invalid.agency_name.clear();
        assert!(validate_document(&mut invalid).is_err());
        let mut invalid = valid_document();
        invalid.subject.clear();
        assert!(validate_document(&mut invalid).is_err());
        let mut invalid = valid_document();
        invalid.copy_type = "密件".into();
        assert!(validate_document(&mut invalid).is_err());
        let mut invalid = valid_document();
        invalid.handling_method = "退回".into();
        assert!(validate_document(&mut invalid).is_err());
    }

    #[test]
    fn list_overdue_binds_integer_threshold_and_keeps_archived_filter() {
        let path = temporary_db_path();
        let result = (|| -> rusqlite::Result<()> {
            initialize(&path)?;
            let conn = connect(&path)?;
            conn.execute(
                "INSERT INTO agencies (agency_name) VALUES ('test-agency')",
                [],
            )?;
            let agency_id: i64 = conn.query_row(
                "SELECT agency_id FROM agencies WHERE agency_name='test-agency'",
                [],
                |row| row.get(0),
            )?;
            let today: String =
                conn.query_row("SELECT date('now', 'localtime')", [], |row| row.get(0))?;
            conn.execute(
                "INSERT INTO incoming_documents (received_date, agency_id, subject) VALUES (?1, ?2, ?3)",
                params!["2020-01-01", agency_id, "old-document"],
            )?;
            conn.execute(
                "INSERT INTO incoming_documents (received_date, agency_id, subject) VALUES (?1, ?2, ?3)",
                params![today, agency_id, "today-document"],
            )?;
            drop(conn);

            let overdue = list(&path, "", "overdue", "")?;
            assert!(
                overdue
                    .iter()
                    .any(|record| record["subject"] == "old-document")
            );
            assert!(
                !overdue
                    .iter()
                    .any(|record| record["subject"] == "today-document")
            );

            let unarchived = list(&path, "", "0", "")?;
            assert_eq!(unarchived.len(), 2);
            Ok(())
        })();
        let _ = std::fs::remove_file(&path);
        assert!(
            result.is_ok(),
            "overdue filter regression test failed: {result:?}"
        );
    }

    #[test]
    fn database_add_list_export_and_archive_preserve_handling_method() {
        let path = temporary_db_path();
        let result = (|| -> rusqlite::Result<()> {
            initialize(&path)?;
            let doc = valid_document();
            let id = add(&path, &doc)?;
            let records = list(&path, "", "", "")?;
            assert!(records.iter().any(|record| record["doc_id"] == id));

            let exported = export(&path)?;
            assert!(exported.iter().all(|row| row.len() == 12));
            assert_eq!(exported.len(), 1);

            assert!(toggle_archive(&path, id, 1)?);
            let conn = connect(&path)?;
            let (archived, handling): (i64, String) = conn.query_row(
                "SELECT is_archived, handling_method FROM incoming_documents WHERE doc_id=?1",
                [id],
                |row| Ok((row.get(0)?, row.get(1)?)),
            )?;
            assert_eq!(archived, 1);
            assert_eq!(handling, "函覆");
            Ok(())
        })();
        let _ = std::fs::remove_file(&path);
        assert!(result.is_ok(), "整合測試失敗：{result:?}");
    }
}
