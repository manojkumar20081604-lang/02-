pub mod bus;
pub mod commands;
pub mod engine;
pub mod services;
pub mod state;

pub use bus::EventBus;
pub use commands::{get_assistant_state, set_assistant_state, get_ollama_status};
pub use engine::{spawn, spawn_with_emitter, EngineError, EngineHandle, StateEmitter};
pub use services::{
    ACTION_COMPLETED, ACTION_CONFIRMATION_REQUIRED, ActionClass, ActionResult,
    DockerStatus, GitHubStatus, OllamaStatus, ServiceStatus,
};
pub use state::{AssistantState, StateTransition, TransitionError};

/// Event emitted to every webview when the assistant state changes.
pub const STATE_EVENT: &str = "assistant-state-changed";
