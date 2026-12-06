use tauri::State;

use super::engine::EngineHandle;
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
