pub mod assistant;

use tauri::Manager;

use assistant::{engine, spawn_telemetry, telemetry::TELEMETRY_EVENT};

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .setup(|app| {
            let engine = engine::spawn(app.handle().clone());

            // Backend-side consumer: logs state transitions to stdout.
            let mut transitions = engine.subscribe();
            let _ = tauri::async_runtime::spawn(async move {
                loop {
                    match transitions.recv().await {
                        Ok(event) => println!(
                            "[assistant] {:?} -> {:?} ({})",
                            event.from, event.to, event.reason
                        ),
                        Err(
                            tokio::sync::broadcast::error::RecvError::Lagged(skipped),
                        ) => {
                            eprintln!(
                                "[assistant] subscriber lagged; skipped {skipped} transitions"
                            );
                        }
                        Err(tokio::sync::broadcast::error::RecvError::Closed) => break,
                    }
                }
            });

            // 1-second hardware telemetry loop -> system-metrics-updated event.
            spawn_telemetry(app.handle().clone());

            app.manage(engine);
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            assistant::commands::get_assistant_state,
            assistant::commands::set_assistant_state,
            assistant::commands::get_ollama_status,
            assistant::commands::get_docker_status,
            assistant::commands::get_github_summary,
            assistant::commands::request_assistant_action
        ])
        .run(tauri::generate_context!())
        .expect("error while running the Tauri application");
}
