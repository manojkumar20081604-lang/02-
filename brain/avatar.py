from __future__ import annotations

import logging
import threading
from typing import Callable, Dict

logger = logging.getLogger(__name__)


class AvatarController:
    """Brain-side avatar state machine.

    Owns the current avatar animation state and a short human-readable detail
    string. It is intentionally free of Qt so it can be unit-tested without a
    display and so the avatar renderer stays separated from the agent engine.

    Listeners are callables of the form ``listener(state: str, detail: str)``
    and are invoked from the thread that calls :meth:`set_state`. UI renderers
    must marshal those calls onto the GUI thread themselves (Qt queued signal
    connections do this automatically).
    """

    VALID_STATES: tuple[str, ...] = (
        "idle",
        "listening",
        "thinking",
        "speaking",
        "working",
        "confirming",
        "success",
        "error",
        "cancelled",
        "sleeping",
        "offline",
    )

    # Static animation mapping. Each entry describes how the renderer should
    # draw the avatar for that state. Renderers may fall back to a text label
    # when image assets are unavailable.
    ANIMATION_MAP: Dict[str, Dict[str, str]] = {
        "idle": {
            "loop": "breathe",
            "eyes": "blink",
            "mouth": "closed",
            "description": "gentle breathing with slow blinks",
        },
        "listening": {
            "loop": "attentive",
            "eyes": "wide",
            "mouth": "closed",
            "description": "attentive, eyes open and still",
        },
        "thinking": {
            "loop": "look_aside",
            "eyes": "thoughtful",
            "mouth": "closed",
            "description": "looking aside while planning",
        },
        "speaking": {
            "loop": "mouth_sync",
            "eyes": "focused",
            "mouth": "open_close",
            "description": "mouth moving while speaking",
        },
        "working": {
            "loop": "energetic",
            "eyes": "focused",
            "mouth": "small_smile",
            "description": "energetic while a tool or step runs",
        },
        "researching": {
            "loop": "searching",
            "eyes": "scanning",
            "mouth": "small_open",
            "description": "researching and gathering sources",
        },
        "coding": {
            "loop": "typing",
            "eyes": "focused",
            "mouth": "neutral",
            "description": "writing code",
        },
        "reviewing": {
            "loop": "examining",
            "eyes": "narrowed",
            "mouth": "neutral",
            "description": "reviewing code or results",
        },
        "confirming": {
            "loop": "questioning",
            "eyes": "tilted",
            "mouth": "small_open",
            "description": "questioning expression awaiting approval",
        },
        "success": {
            "loop": "celebrate",
            "eyes": "happy",
            "mouth": "big_smile",
            "description": "happy smile after a verified result",
        },
        "error": {
            "loop": "worried",
            "eyes": "narrowed",
            "mouth": "frown",
            "description": "worried or annoyed after a failure",
        },
        "cancelled": {
            "loop": "relieved",
            "eyes": "soft",
            "mouth": "small_smile",
            "description": "relieved after cancellation",
        },
        "sleeping": {
            "loop": "slow_breathe",
            "eyes": "closed",
            "mouth": "closed",
            "description": "eyes closed with slow breathing",
        },
        "offline": {
            "loop": "dim",
            "eyes": "half_closed",
            "mouth": "closed",
            "description": "dimmed when the model is unavailable",
        },
    }

    def __init__(self) -> None:
        self._state: str = "idle"
        self._detail: str = ""
        self._lock = threading.RLock()
        self._listeners: list[Callable[[str, str], None]] = []

    @property
    def current_state(self) -> str:
        with self._lock:
            return self._state

    @property
    def current_detail(self) -> str:
        with self._lock:
            return self._detail

    def add_listener(self, listener: Callable[[str, str], None]) -> None:
        with self._lock:
            self._listeners.append(listener)

    def remove_listener(self, listener: Callable[[str, str], None]) -> None:
        with self._lock:
            self._listeners = [l for l in self._listeners if l is not listener]

    def set_state(self, state: str, detail: str = "") -> None:
        """Set the avatar state and notify all listeners.

        Unknown states are safely coerced to ``idle`` so callers can never
        put the renderer into an invalid state.
        """
        with self._lock:
            if state not in self.VALID_STATES:
                state = "idle"
            self._state = state
            self._detail = detail.strip()
            listeners = list(self._listeners)
            state_out = self._state
            detail_out = self._detail
        for listener in listeners:
            try:
                listener(state_out, detail_out)
            except Exception:
                # A listener must never break the avatar state machine.
                logger.exception("avatar state listener failed")

    # ------------------------------------------------------------------
    # Convenience helpers
    # ------------------------------------------------------------------
    def set_idle(self, detail: str = "") -> None:
        self.set_state("idle", detail)

    def set_listening(self, detail: str = "") -> None:
        self.set_state("listening", detail)

    def set_thinking(self, detail: str = "") -> None:
        self.set_state("thinking", detail)

    def set_speaking(self, detail: str = "") -> None:
        self.set_state("speaking", detail)

    def set_working(self, detail: str = "") -> None:
        self.set_state("working", detail)

    def set_confirming(self, detail: str = "") -> None:
        self.set_state("confirming", detail)

    def set_success(self, detail: str = "") -> None:
        self.set_state("success", detail)

    def set_error(self, detail: str = "") -> None:
        self.set_state("error", detail)

    def set_cancelled(self, detail: str = "") -> None:
        self.set_state("cancelled", detail)

    def set_sleeping(self, detail: str = "") -> None:
        self.set_state("sleeping", detail)

    def set_offline(self, detail: str = "") -> None:
        self.set_state("offline", detail)

    def animation_for(self, state: str | None = None) -> Dict[str, str]:
        """Return the animation description for a state (default: current)."""
        if state is None:
            with self._lock:
                state = self._state
        return dict(self.ANIMATION_MAP.get(state, self.ANIMATION_MAP["idle"]))
