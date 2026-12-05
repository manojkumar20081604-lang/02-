use tauri::{AppHandle, State};

use super::engine::EngineHandle;
use super::services;
use super::state::{AssistantState, StateTransition};

/// Read the authoritative state from the engine actor.
#[tauri::command]
pub async fn get_assistant_state(
    engine: State<'_, EngineHandle>,
) -> Result<AssistantState, String> {
    engine.current().await.map_err(|error| error.to_string())
}

/// Request a state transition.
///
/// The frontend passes `{ nextState: "listening", reason: "ui-button" }`.
/// Tauri maps the camelCase argument to the Rust `next_state` parameter.
#[tauri::command]
pub async fn set_assistant_state(
    engine: State<'_, EngineHandle>,
    next_state: AssistantState,
    reason: Option<String>,
) -> Result<Option<StateTransition>, String> {
    engine
        .transition(
            next_state,
            reason.unwrap_or_else(|| "frontend".to_string()),
        )
        .await
        .map_err(|error| error.to_string())
}

/// Query the local Ollama service for active models.
#[tauri::command]
pub async fn get_ollama_status() -> services::OllamaStatus {
    services::get_ollama_status().await
}

/// Query running Docker containers via `docker ps`.
#[tauri::command]
pub fn get_docker_status() -> services::DockerStatus {
    services::get_docker_status()
}

/// Query local git / GitHub repository status.
#[tauri::command]
pub fn get_github_summary() -> services::GitHubStatus {
    services::get_github_summary()
}

/// Request an assistant action.
///
/// Safe actions are auto-executed; risky actions emit an
/// `action-confirmation-required` event.
#[tauri::command]
pub async fn request_assistant_action(
    app: AppHandle,
    action: String,
) -> Result<services::ActionResult, String> {
    services::request_assistant_action(app, action).await
}
