from __future__ import annotations

import threading


class EmergencyStopManager:
    def __init__(self) -> None:
        self._event: threading.Event | None = None
        self._lock = threading.Lock()

    def register(self, event: threading.Event) -> None:
        with self._lock:
            self._event = event

    def clear(self) -> None:
        with self._lock:
            self._event = None

    def is_registered(self) -> bool:
        with self._lock:
            return self._event is not None

    def trigger(self) -> bool:
        with self._lock:
            event = self._event
        if event is None:
            return False
        event.set()
        return True
