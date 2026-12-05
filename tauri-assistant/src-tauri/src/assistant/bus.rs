use tokio::sync::broadcast;

use super::state::StateTransition;

/// Fan-out bus for backend consumers.
///
/// The frontend is notified through Tauri events, not through this bus:
/// webviews cannot hold a Rust receiver. The bus is for in-process consumers
/// such as logging, persistence, tray integration, or a local WebSocket bridge.
#[derive(Clone)]
pub struct EventBus {
    sender: broadcast::Sender<StateTransition>,
}

impl EventBus {
    pub fn new(capacity: usize) -> Self {
        let (sender, _) = broadcast::channel(capacity.max(1));
        Self { sender }
    }

    /// Publish to every active subscriber.
    ///
    /// A send error only means there are currently no receivers; it is not a
    /// failure of the state machine.
    pub fn publish(&self, event: StateTransition) {
        let _ = self.sender.send(event);
    }

    pub fn subscribe(&self) -> broadcast::Receiver<StateTransition> {
        self.sender.subscribe()
    }

    #[cfg(test)]
    pub fn receiver_count(&self) -> usize {
        self.sender.receiver_count()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::assistant::state::AssistantState;

    #[tokio::test]
    async fn publishes_to_every_subscriber() {
        let bus = EventBus::new(8);
        let mut first = bus.subscribe();
        let mut second = bus.subscribe();

        let event = AssistantState::Idle
            .transition_to(AssistantState::Listening, "test")
            .expect("valid transition")
            .expect("state changed");

        bus.publish(event.clone());

        assert_eq!(first.recv().await.expect("first").to, AssistantState::Listening);
        assert_eq!(
            second.recv().await.expect("second").to,
            AssistantState::Listening
        );
        assert_eq!(bus.receiver_count(), 2);
    }

    #[tokio::test]
    async fn late_subscribers_only_see_new_events() {
        let bus = EventBus::new(8);

        let first = AssistantState::Idle
            .transition_to(AssistantState::Listening, "before")
            .expect("valid transition")
            .expect("state changed");
        bus.publish(first);

        let mut receiver = bus.subscribe();

        let second = AssistantState::Listening
            .transition_to(AssistantState::Thinking, "after")
            .expect("valid transition")
            .expect("state changed");
        bus.publish(second);

        let received = receiver.recv().await.expect("event");
        assert_eq!(received.to, AssistantState::Thinking);
    }
}
