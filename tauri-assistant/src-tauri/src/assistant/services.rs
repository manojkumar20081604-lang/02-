use std::process::Command;
use std::time::Duration;

use serde::Serialize;
use tauri::{AppHandle, Emitter, State};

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
    pub status: ServiceStatus,
    pub models: Vec<String>,
    pub model_count: usize,
    pub error: Option<String>,
}

/// Result of checking the Docker service.
#[derive(Debug, Clone, Serialize)]
pub struct DockerStatus {
    pub status: ServiceStatus,
    pub container_count: usize,
    pub containers: Vec<String>,
    pub error: Option<String>,
}

/// Result of checking local git / GitHub repo status.
#[derive(Debug, Clone, Serialize)]
pub struct GitHubStatus {
    pub status: ServiceStatus,
    pub current_branch: Option<String>,
    pub is_dirty: Option<bool>,
    pub recent_commit_count: usize,
    pub workflow_run_count: Option<usize>,
    pub error: Option<String>,
}

impl Default for OllamaStatus {
    fn default() -> Self {
        Self {
            status: ServiceStatus::Offline,
            models: Vec::new(),
            model_count: 0,
            error: None,
        }
    }
}

impl Default for DockerStatus {
    fn default() -> Self {
        Self {
            status: ServiceStatus::Offline,
            container_count: 0,
            containers: Vec::new(),
            error: None,
        }
    }
}

impl Default for GitHubStatus {
    fn default() -> Self {
        Self {
            status: ServiceStatus::Unknown,
            current_branch: None,
            is_dirty: None,
            recent_commit_count: 0,
            workflow_run_count: None,
            error: None,
        }
    }
}

/// Query Ollama at http://localhost:11434/api/tags to list active local models.
///
/// Returns `Offline` when the daemon is unreachable or the request fails.
pub async fn get_ollama_status() -> OllamaStatus {
    let url = "http://localhost:11434/api/tags";
    let client = match reqwest::Client::new() {
        Ok(c) => c,
        Err(e) => {
            return OllamaStatus {
                status: ServiceStatus::Offline,
                models: Vec::new(),
                model_count: 0,
                error: Some(format!("failed to create http client: {e}")),
            };
        }
    };
    match client.get(url).timeout(Duration::from_secs(3)).send().await {
        Ok(response) if response.status().is_success() => {
            match response.json::<serde_json::Value>().await {
                Ok(json) => {
                    let models = json
                        .get("models")
                        .and_then(|m| m.as_array())
                        .map(|arr| {
                            arr.iter()
                                .filter_map(|m| m.get("name").and_then(|n| n.as_str()).map(|s| s.to_string()))
                                .collect::<Vec<_>>()
                        })
                        .unwrap_or_default();
                    OllamaStatus {
                        status: ServiceStatus::Online,
                        model_count: models.len(),
                        models,
                        error: None,
                    }
                }
                Err(e) => OllamaStatus {
                    status: ServiceStatus::Offline,
                    models: Vec::new(),
                    model_count: 0,
                    error: Some(format!("failed to parse ollama response: {e}")),
                },
            }
        }
        Ok(response) => OllamaStatus {
            status: ServiceStatus::Offline,
            models: Vec::new(),
            model_count: 0,
            error: Some(format!("ollama returned status {}", response.status())),
        },
        Err(e) => OllamaStatus {
            status: ServiceStatus::Offline,
            models: Vec::new(),
            model_count: 0,
            error: Some(format!("ollama unreachable: {e}")),
        },
    }
}

/// Query running Docker containers via `docker ps`.
///
/// Returns `Offline` when `docker` is not installed or the daemon is not running.
pub fn get_docker_status() -> DockerStatus {
    let output = match Command::new("docker")
        .args(["ps", "--format", "{{.Names}}"])
        .output()
    {
        Ok(o) => o,
        Err(e) => {
            return DockerStatus {
                status: ServiceStatus::Offline,
                container_count: 0,
                containers: Vec::new(),
                error: Some(format!("docker command unavailable: {e}")),
            };
        }
    };

    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        return DockerStatus {
            status: ServiceStatus::Offline,
            container_count: 0,
            containers: Vec::new(),
            error: Some(format!("docker daemon not running: {stderr}")),
        };
    }

    let stdout = String::from_utf8_lossy(&output.stdout);
    let containers: Vec<String> = stdout
        .lines()
        .map(|l| l.trim().to_string())
        .filter(|l| !l.is_empty())
        .collect();

    DockerStatus {
        status: ServiceStatus::Online,
        container_count: containers.len(),
        containers,
        error: None,
    }
}

/// Query local git repository status and, when a `gh` CLI token is available,
/// recent GitHub workflow run count.
///
/// Falls back gracefully when not inside a git repository.
pub fn get_github_summary() -> GitHubStatus {
    // Detect the repository root from the current working directory.
    let _git_dir = match Command::new("git").args(["rev-parse", "--show-toplevel"]).output() {
        Ok(o) if o.status.success() => {
            String::from_utf8_lossy(&o.stdout).trim().to_string()
        }
        _ => {
            return GitHubStatus {
                status: ServiceStatus::Offline,
                current_branch: None,
                is_dirty: None,
                recent_commit_count: 0,
                workflow_run_count: None,
                error: Some("not inside a git repository".to_string()),
            };
        }
    };

    // Current branch.
    let current_branch = Command::new("git")
        .args(["branch", "--show-current"])
        .output()
        .ok()
        .and_then(|o| o.status.success().then_some(()))
        .and_then(|_| {
            Command::new("git")
                .args(["branch", "--show-current"])
                .output()
                .ok()
        })
        .and_then(|o| {
            let s = String::from_utf8_lossy(&o.stdout).trim().to_string();
            if s.is_empty() {
                None
            } else {
                Some(s)
            }
        });

    // Working-tree dirty check.
    let is_dirty = Command::new("git")
        .args(["status", "--porcelain"])
        .output()
        .ok()
        .map(|o| o.status.success() && !String::from_utf8_lossy(&o.stdout).trim().is_empty());

    // Recent commit count (last 50 on current branch).
    let recent_commit_count = Command::new("git")
        .args(["rev-list", "--count", "--max-count=50", "HEAD"])
        .output()
        .ok()
        .and_then(|o| o.status.success().then_some(()))
        .and_then(|_| {
            String::from_utf8_lossy(
                &Command::new("git")
                    .args(["rev-list", "--count", "--max-count=50", "HEAD"])
                    .output()
                    .ok()?
                    .stdout,
            )
            .trim()
            .parse::<usize>()
            .ok()
        })
        .unwrap_or(0);

    // Recent GitHub workflow run count via `gh` CLI if authenticated.
    let workflow_run_count = Command::new("gh")
        .args(["auth", "status"])
        .output()
        .ok()
        .and_then(|o| o.status.success().then_some(()))
        .and_then(|_| {
            Command::new("gh")
                .args(["run", "list", "--limit", "1", "--json", "databaseId"])
                .output()
                .ok()
        })
        .and_then(|o| o.status.success().then_some(()))
        .and_then(|_| {
            String::from_utf8_lossy(
                &Command::new("gh")
                    .args(["run", "list", "--limit", "100", "--json", "databaseId"])
                    .output()
                    .ok()?
                    .stdout,
            )
            .parse::<serde_json::Value>()
            .ok()
        })
        .and_then(|json| json.as_array().map(|arr| arr.len()));

    GitHubStatus {
        status: ServiceStatus::Online,
        current_branch,
        is_dirty,
        recent_commit_count,
        workflow_run_count,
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
                Command::new("cmd").args(["/c", "notepad"]).spawn().map_err(|e| format!("failed to open editor: {e}"))?;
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
///
/// Safe actions are auto-executed; risky actions emit an
/// `action-confirmation-required` event and await user confirmation.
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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn classifies_risky_actions() {
        assert!(matches!(
            classify_action("stop docker"),
            ActionClass::Risky
        ));
        assert!(matches!(
            classify_action("delete file"),
            ActionClass::Risky
        ));
        assert!(matches!(
            classify_action("launch steam"),
            ActionClass::Safe
        ));
        assert!(matches!(
            classify_action("open terminal"),
            ActionClass::Safe
        ));
    }

    #[test]
    fn known_safe_actions_are_allowlisted() {
        assert!(is_known_safe("launch_steam"));
        assert!(is_known_safe("open_terminal"));
        assert!(!is_known_safe("rm_rf"));
    }
}
