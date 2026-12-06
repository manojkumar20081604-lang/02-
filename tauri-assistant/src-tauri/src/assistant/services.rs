use std::process::Command;
use std::time::Duration;

use serde::Serialize;
use tauri::{AppHandle, Emitter};

/// Tauri events emitted by the action guardrail.
pub const ACTION_CONFIRMATION_REQUIRED: &str = "action-confirmation-required";
pub const ACTION_COMPLETED: &str = "action-completed";

/// Status of a local service.
#[derive(Debug, Clone, Serialize, PartialEq)]
#[serde(rename_all = "snake_case")]
pub enum ServiceStatus {
    Online,
    Offline,
    Unknown,
}

/// Result of checking the Ollama service.
#[derive(Debug, Clone, Serialize)]
pub struct OllamaStatus {
    pub status: String,
    pub models: Vec<String>,
    pub error: Option<String>,
}

impl Default for OllamaStatus {
    fn default() -> Self {
        Self {
            status: "offline".to_string(),
            models: Vec::new(),
            error: None,
        }
    }
}

/// Query the local Ollama service.
pub fn get_ollama_status() -> OllamaStatus {
    OllamaStatus {
        status: "checking".to_string(),
        models: Vec::new(),
        error: None,
    }
}

/// Result of checking the Docker service.
#[derive(Debug, Clone, Serialize)]
pub struct DockerStatus {
    pub status: String,
    pub container_count: usize,
    pub containers: Vec<String>,
    pub error: Option<String>,
}

/// Query running Docker containers via `docker ps`.
pub fn get_docker_status() -> DockerStatus {
    DockerStatus {
        status: "checking".to_string(),
        container_count: 0,
        containers: Vec::new(),
        error: None,
    }
}

/// Result of checking local GitHub repository status.
#[derive(Debug, Clone, Serialize)]
pub struct GitHubStatus {
    pub status: String,
    pub current_branch: Option<String>,
    pub is_dirty: Option<bool>,
    pub recent_commit_count: usize,
    pub error: Option<String>,
}

/// Query local git repository status.
pub fn get_github_summary() -> GitHubStatus {
    GitHubStatus {
        status: "checking".to_string(),
        current_branch: None,
        is_dirty: None,
        recent_commit_count: 0,
        error: None,
    }
}

/// Classification of an assistant action request.
#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum ActionClass {
    Safe,
    Risky,
}

/// Result of an action request.
#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum ActionResult {
    /// Safe action was executed.
    Executed { action: String },
    /// Risky action requires user confirmation.
    ConfirmationRequired { action: String, reason: String },
    /// Action was rejected.
    Rejected { action: String, reason: String },
}

/// Whether an action is safe to auto-execute or requires confirmation.
pub fn classify_action(action: &str) -> ActionClass {
    let lower = action.to_ascii_lowercase();
    let risky_keywords = [
        "stop", "kill", "rm", "delete", "destroy", "format", "shutdown",
        "reboot", "uninstall", "purge", "drop", "truncate",
    ];
    if risky_keywords.iter().any(|k| lower.contains(k)) {
        ActionClass::Risky
    } else {
        ActionClass::Safe
    }
}

/// Well-known safe actions that may be auto-executed.
fn is_known_safe(action: &str) -> bool {
    matches!(
        action.to_ascii_lowercase().as_str(),
        "launch_steam" | "open_terminal" | "open_editor" | "query_status" | "ping"
    )
}

/// Execute a known-safe action on the host.
fn execute_safe_action(action: &str) -> Result<String, String> {
    match action.to_ascii_lowercase().as_str() {
        "launch_steam" => {
            if cfg!(target_os = "windows") {
                Command::new("cmd")
                    .args(["/c", "start", "steam://"])
                    .spawn()
                    .map_err(|e| format!("failed to launch steam: {e}"))?;
            } else {
                Command::new("steam")
                    .spawn()
                    .map_err(|e| format!("failed to launch steam: {e}"))?;
            }
            Ok("launched steam".to_string())
        }
        "open_terminal" => {
            if cfg!(target_os = "windows") {
                Command::new("cmd").spawn().map_err(|e| format!("failed to open terminal: {e}"))?;
            } else {
                Command::new("sh").spawn().map_err(|e| format!("failed to open terminal: {e}"))?;
            }
            Ok("opened terminal".to_string())
        }
        "open_editor" => {
            if cfg!(target_os = "windows") {
                Command::new("cmd")
                    .args(["/c", "notepad"])
                    .spawn()
                    .map_err(|e| format!("failed to open editor: {e}"))?;
            } else {
                Command::new("editor").spawn().map_err(|e| format!("failed to open editor: {e}"))?;
            }
            Ok("opened editor".to_string())
        }
        "query_status" | "ping" => Ok("queried status".to_string()),
        _ => Err(format!("unknown safe action: {action}")),
    }
}

/// Request an assistant action.
pub async fn request_assistant_action(
    app: tauri::AppHandle,
    action: String,
) -> Result<ActionResult, String> {
    match classify_action(&action) {
        ActionClass::Safe => {
            if !is_known_safe(&action) {
                return Ok(ActionResult::Rejected {
                    action,
                    reason: "safe action not in allow-list".to_string(),
                });
            }
            execute_safe_action(&action)?;
            let _ = app.emit(ACTION_COMPLETED, serde_json::json!({ "action": action }));
            Ok(ActionResult::Executed { action })
        }
        ActionClass::Risky => {
            let reason = format!("{action} is a potentially destructive operation");
            let _ = app.emit(
                ACTION_CONFIRMATION_REQUIRED,
                serde_json::json!({ "action": action, "reason": reason }),
            );
            Ok(ActionResult::ConfirmationRequired { action, reason })
        }
    }
}
