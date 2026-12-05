use std::fmt;

use tauri::{AppHandle, Emitter};
use tokio::sync::{broadcast, mpsc, oneshot};

use super::bus::EventBus;
use super::state::{AssistantState, StateTransition, TransitionError};
use super::STATE_EVENT;

/// Commands waiting to be processed by the engine actor.
pub const COMMAND_CAPACITY: usize = 64;

/// How far a slow backend subscriber may lag behind.
pub const BUS_CAPACITY: usize = 64;

#[derive(Debug)]
pub enum EngineError {
    /// The engine task is no longer running.
    Stopped,
    Transition(TransitionError),
}

impl fmt::Display for EngineError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Stopped => write!(f, "assistant engine has stopped"),
            Self::Transition(error) => write!(f, "{error}"),
        }
    }
}

impl std::error::Error for EngineError {}

enum EngineCommand {
    Transition {
        to: AssistantState,
        reason: String,
        reply: oneshot::Sender<Result<Option<StateTransition>, TransitionError>>,
    },
    Current {
        reply: oneshot::Sender<AssistantState>,
    },
}

/// Cloneable handle used by Tauri commands, voice loops, and background tasks.
#[derive(Clone)]
pub struct EngineHandle {
    commands: mpsc::Sender<EngineCommand>,
    bus: EventBus,
}

impl EngineHandle {
    /// Ask the actor to apply a transition.
    ///
    /// Returns `Ok(None)` when the assistant is already in `to`.
    pub async fn transition(
        &self,
        to: AssistantState,
        reason: impl Into<String>,
    ) -> Result<Option<StateTransition>, EngineError> {
        let (reply, response) = oneshot::channel();

        self.commands
            .send(EngineCommand::Transition {
                to,
                reason: reason.into(),
                reply,
            })
            .await
            .map_err(|_| EngineError::Stopped)?;

        match response.await {
            Ok(result) => result.map_err(EngineError::Transition),
            Err(_) => Err(EngineError::Stopped),
        }
    }

    pub async fn current(&self) -> Result<AssistantState, EngineError> {
        let (reply, response) = oneshot::channel();

        self.commands
            .send(EngineCommand::Current { reply })
            .await
            .map_err(|_| EngineError::Stopped)?;

        response.await.map_err(|_| EngineError::Stopped)
    }

    /// Subscribe to the backend broadcast bus.
    pub fn subscribe(&self) -> broadcast::Receiver<StateTransition> {
        self.bus.subscribe()
    }
}

/// Abstraction over the Tauri emitter so the engine loop can be tested
/// without constructing an `AppHandle`.
pub trait StateEmitter: Send + Sync + 'static {
    fn emit_state(&self, event: &StateTransition);
}

impl StateEmitter for AppHandle {
    fn emit_state(&self, event: &StateTransition) {
        let _ = self.emit(STATE_EVENT, event);
    }
}

/// Start the engine actor for a Tauri application.
pub fn spawn(app: AppHandle) -> EngineHandle {
    spawn_with_emitter(app)
}

/// Start the engine actor with any emitter implementation.
pub fn spawn_with_emitter<E>(emitter: E) -> EngineHandle
where
    E: StateEmitter,
{
    let (commands, receiver) = mpsc::channel(COMMAND_CAPACITY);
    let bus = EventBus::new(BUS_CAPACITY);
    let handle = EngineHandle {
        commands,
        bus: bus.clone(),
    };

    let _ = tauri::async_runtime::spawn(run_loop(receiver, bus, emitter));
    handle
}

/// The application loop: single writer, ordered transitions.
async fn run_loop<E>(mut commands: mpsc::Receiver<EngineCommand>, bus: EventBus, emitter: E)
where
    E: StateEmitter,
{
    let mut state = AssistantState::Idle;

    while let Some(command) = commands.recv().await {
        match command {
            EngineCommand::Current { reply } => {
                let _ = reply.send(state);
            }
            EngineCommand::Transition { to, reason, reply } => {
                let result = state.transition_to(to, reason);

                if let Ok(Some(event)) = &result {
                    state = event.to;
                    bus.publish(event.clone());
                    emitter.emit_state(event);
                }

                let _ = reply.send(result);
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use std::sync::{Arc, Mutex};

    use super::*;

    #[derive(Clone, Default)]
    struct RecordingEmitter {
        events: Arc<Mutex<Vec<StateTransition>>>,
    }

    impl StateEmitter for RecordingEmitter {
        fn emit_state(&self, event: &StateTransition) {
            self.events
                .lock()
                .expect("emitter lock poisoned")
                .push(event.clone());
        }
    }

    #[tokio::test]
    async fn engine_orders_transitions_and_emits_events() {
        let emitter = RecordingEmitter::default();
        let engine = spawn_with_emitter(emitter.clone());

        assert_eq!(
            engine.current().await.expect("current state"),
            AssistantState::Idle
        );

        engine
            .transition(AssistantState::Listening, "wake-word")
            .await
            .expect("listening");
        engine
            .transition(AssistantState::Thinking, "end-of-speech")
            .await
            .expect("thinking");

        assert_eq!(
            engine.current().await.expect("current state"),
            AssistantState::Thinking
        );

        let events = emitter.events.lock().expect("emitter lock poisoned");
        assert_eq!(events.len(), 2);
        assert_eq!(events[0].from, AssistantState::Idle);
        assert_eq!(events[0].to, AssistantState::Listening);
        assert_eq!(events[1].from, AssistantState::Listening);
        assert_eq!(events[1].to, AssistantState::Thinking);
    }

    #[tokio::test]
    async fn engine_rejects_invalid_transitions_without_changing_state() {
        let emitter = RecordingEmitter::default();
        let engine = spawn_with_emitter(emitter.clone());

        let error = engine
            .transition(AssistantState::Speaking, "skip-ahead")
            .await
            .expect_err("idle cannot jump to speaking");

        assert!(matches!(
            error,
            EngineError::Transition(TransitionError::InvalidTransition { .. })
        ));
        assert_eq!(
            engine.current().await.expect("current state"),
            AssistantState::Idle
        );
        assert!(emitter.events.lock().expect("emitter lock").is_empty());
    }
}
