pub mod bus;
pub mod commands;
pub mod engine;
pub mod services;
pub mod state;
pub mod telemetry;

pub use bus::EventBus;
pub use commands::{
    get_assistant_state, get_ollama_status, get_docker_status, get_github_summary,
    request_assistant_action, set_assistant_state,
};
pub use engine::{spawn, spawn_with_emitter, EngineError, EngineHandle, StateEmitter};
pub use services::{
    ACTION_COMPLETED, ACTION_CONFIRMATION_REQUIRED, ActionClass, ActionResult,
    DockerStatus, GitHubStatus, OllamaStatus, ServiceStatus,
};
pub use state::{AssistantState, StateTransition, TransitionError};
pub use telemetry::{spawn as spawn_telemetry, TELEMETRY_EVENT};

/// Event emitted to every webview when the assistant state changes.
pub const STATE_EVENT: &str = "assistant-state-changed";
