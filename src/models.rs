use serde::Deserialize;

#[derive(Debug, Deserialize)]
pub struct DocumentInput {
    pub received_date: String,
    pub internal_doc_no: String,
    #[serde(default)]
    pub sender_doc_no: String,
    pub agency_name: String,
    #[serde(default)]
    pub staff_name: String,
    pub subject: String,
    #[serde(default = "default_copy_type")]
    pub copy_type: String,
    #[serde(default = "default_handling_method")]
    pub handling_method: String,
    #[serde(default)]
    pub category_name: String,
    #[serde(default)]
    pub remarks: String,
}

fn default_copy_type() -> String {
    "正本".to_owned()
}

fn default_handling_method() -> String {
    "未處理".to_owned()
}
