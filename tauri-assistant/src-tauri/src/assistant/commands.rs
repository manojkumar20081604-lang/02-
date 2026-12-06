use tauri::State;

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

/// Query the local Ollama service.
#[tauri::command]
pub async fn get_ollama_status() -> services::OllamaStatus {
    services::get_ollama_status()
}

/// Query running Docker containers via `docker ps`.
#[tauri::command]
pub async fn get_docker_status() -> services::DockerStatus {
    services::get_docker_status()
}

/// Query local GitHub repository status.
#[tauri::command]
pub async fn get_github_summary() -> services::GitHubStatus {
    services::get_github_summary()
}

/// Request an assistant action.
#[tauri::command]
pub async fn request_assistant_action(
    app: tauri::AppHandle,
    action: String,
) -> Result<services::ActionResult, String> {
    services::request_assistant_action(app, action).await
}
