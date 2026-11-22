use std::net::{SocketAddr, TcpStream};
use std::time::Duration;

#[tauri::command]
fn greet(name: &str) -> String {
    format!("Hello, {}! You've been greeted from Rust!", name)
}

#[tauri::command]
fn check_backend_status() -> bool {
    let addr_res = "127.0.0.1:8000".parse::<SocketAddr>();
    if let Ok(addr) = addr_res {
        TcpStream::connect_timeout(&addr, Duration::from_millis(500)).is_ok()
    } else {
        false
    }
}

#[tauri::command]
fn get_desktop_info() -> serde_json::Value {
    serde_json::json!({
        "app_name": "Software Intelligence Platform",
        "version": "0.1.0",
        "os": std::env::consts::OS,
        "arch": std::env::consts::ARCH,
        "backend_url": "http://127.0.0.1:8000/api"
    })
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .invoke_handler(tauri::generate_handler![
            greet,
            check_backend_status,
            get_desktop_info
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
