PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS agencies (
    agency_id INTEGER PRIMARY KEY AUTOINCREMENT,
    agency_name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS staff (
    staff_id INTEGER PRIMARY KEY AUTOINCREMENT,
    staff_name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS project_categories (
    category_id INTEGER PRIMARY KEY AUTOINCREMENT,
    category_name TEXT NOT NULL UNIQUE
);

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

CREATE INDEX IF NOT EXISTS idx_incoming_archived_date ON incoming_documents(is_archived, received_date);
