use std::fmt;
use std::time::{SystemTime, UNIX_EPOCH};

use serde::{Deserialize, Serialize};

/// Authoritative assistant state.
///
/// The values are serialized in camelCase, so a variant such as `Listening`
/// crosses the Tauri boundary as `"listening"`.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub enum AssistantState {
    Idle,
    Listening,
    Thinking,
    Speaking,
    Interrupted,
    Working,
}

impl AssistantState {
    /// Explicit transition policy.
    ///
    /// Same-state transitions are handled by `transition_to` as a no-op and
    /// are deliberately not listed here.
    pub fn can_transition_to(self, next: Self) -> bool {
        use AssistantState::*;

        match (self, next) {
            (Idle, Listening | Thinking | Working) => true,
            (Listening, Thinking | Interrupted | Idle) => true,
            (Thinking, Speaking | Working | Interrupted | Listening | Idle) => true,
            (Speaking, Listening | Interrupted | Idle) => true,
            (Interrupted, Listening | Thinking | Idle) => true,
            (Working, Thinking | Speaking | Interrupted | Listening | Idle) => true,
            _ => false,
        }
    }

    /// Produce a transition event, or `Ok(None)` when already in `to`.
    ///
    /// This function is pure: it does not mutate anything. The engine actor
    /// commits the new state after this validation succeeds.
    pub fn transition_to(
        self,
        to: Self,
        reason: impl Into<String>,
    ) -> Result<Option<StateTransition>, TransitionError> {
        if self == to {
            return Ok(None);
        }

        if !self.can_transition_to(to) {
            return Err(TransitionError::InvalidTransition { from: self, to });
        }

        Ok(Some(StateTransition::new(self, to, reason.into())))
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct StateTransition {
    pub from: AssistantState,
    pub to: AssistantState,
    pub reason: String,
    /// Unix epoch milliseconds.
    pub at_ms: u64,
}

impl StateTransition {
    fn new(from: AssistantState, to: AssistantState, reason: String) -> Self {
        let at_ms = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|duration| duration.as_millis() as u64)
            .unwrap_or(0);

        Self {
            from,
            to,
            reason,
            at_ms,
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum TransitionError {
    InvalidTransition {
        from: AssistantState,
        to: AssistantState,
    },
}

impl fmt::Display for TransitionError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::InvalidTransition { from, to } => {
                write!(f, "invalid assistant transition: {from:?} -> {to:?}")
            }
        }
    }
}

impl std::error::Error for TransitionError {}

#[cfg(test)]
mod tests {
    use super::*;
    use AssistantState::*;

    #[test]
    fn valid_transition_produces_an_event() {
        let event = Idle
            .transition_to(Listening, "wake-word")
            .expect("valid transition")
            .expect("state changed");

        assert_eq!(event.from, Idle);
        assert_eq!(event.to, Listening);
        assert_eq!(event.reason, "wake-word");
        assert!(event.at_ms > 0);
    }

    #[test]
    fn same_state_is_a_noop() {
        let result = Listening
            .transition_to(Listening, "duplicate")
            .expect("no-op is not an error");

        assert!(result.is_none());
    }

    #[test]
    fn invalid_transition_is_rejected() {
        let error = Idle
            .transition_to(Speaking, "skip-ahead")
            .expect_err("idle cannot jump straight to speaking");

        assert_eq!(
            error,
            TransitionError::InvalidTransition {
                from: Idle,
                to: Speaking,
            }
        );
    }

    #[test]
    fn barge_in_transitions_are_allowed() {
        assert!(Speaking.can_transition_to(Listening));
        assert!(Thinking.can_transition_to(Listening));
        assert!(Working.can_transition_to(Interrupted));
    }
}
