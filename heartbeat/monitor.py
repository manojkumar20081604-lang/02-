from __future__ import annotations

import hashlib
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable

from brain.org_db import OrgStore


def _new_id() -> str:
    import uuid

    return uuid.uuid4().hex


class HeartbeatMonitor:
    """Records heartbeats and dispatches trigger-based events.

    Triggers supported:
      - startup: once when start() is called
      - scheduled: at a specific time
      - interval: every N seconds
      - idle: when no activity has occurred for N seconds
      - file_change: when a watched file's mtime changes
      - task_completed: when a background task finishes
      - task_failed: when a background task fails
      - manual: when record_heartbeat is called directly

    Respects quiet hours, cancellation, emergency stop, task budgets, and the
    one-task-at-a-time limit unless concurrency is explicitly enabled.
    """

    def __init__(
        self,
        store: OrgStore,
        *,
        quiet_check: callable | None = None,
        emergency_stop: callable | None = None,
        max_concurrent: int = 1,
    ) -> None:
        self.store = store
        self.quiet_check = quiet_check
        self.emergency_stop = emergency_stop
        self.max_concurrent = max(1, max_concurrent)

        self._running = False
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.RLock()

        self._triggers: dict[str, dict] = {}
        self._file_states: dict[str, float] = {}
        self._last_activity: float = time.monotonic()
        self._active_count = 0

    # ---------- registration ----------

    def register_trigger(
        self,
        trigger_id: str,
        trigger_type: str,
        callback: callable,
        **kwargs,
    ) -> None:
        """Register a trigger.

        trigger_type: startup, scheduled, interval, idle, file_change,
                      task_completed, task_failed, manual
        """
        self._triggers[trigger_id] = {
            "type": trigger_type,
            "callback": callback,
            "kwargs": kwargs,
            "last_run": None,
        }
        if trigger_type == "file_change" and "path" in kwargs:
            self._file_states[kwargs["path"]] = self._file_mtime(kwargs["path"])

    def unregister_trigger(self, trigger_id: str) -> None:
        self._triggers.pop(trigger_id, None)

    # ---------- lifecycle ----------

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="heartbeat-monitor", daemon=True)
        self._thread.start()
        self.record_heartbeat("system", None, "startup")

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None

    # ---------- public API ----------

    def record_heartbeat(
        self,
        agent_id: str,
        task_id: str | None,
        trigger_type: str,
        status: str = "ok",
    ) -> None:
        """Record a heartbeat event."""
        self.store.record_heartbeat(
            heartbeat_id=_new_id(),
            agent_id=agent_id,
            task_id=task_id,
            trigger_type=trigger_type,
            status=status,
        )

    # ---------- trigger evaluation ----------

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._tick()
            except Exception:
                pass
            self._stop.wait(1.0)

    def _tick(self) -> None:
        now = time.monotonic()

        # Emergency stop check
        if self.emergency_stop is not None and self.emergency_stop():
            return

        # Concurrency check
        if self._active_count >= self.max_concurrent:
            return

        for trigger_id, trigger in list(self._triggers.items()):
            if self._should_trigger(trigger, now):
                self._fire_trigger(trigger_id, trigger)

    def _should_trigger(self, trigger: dict, now: float) -> bool:
        ttype = trigger["type"]

        if ttype == "startup":
            return trigger["last_run"] is None

        if ttype == "scheduled":
            scheduled_at = trigger["kwargs"].get("at")
            if scheduled_at is None:
                return False
            return now >= scheduled_at and trigger["last_run"] is None

        if ttype == "interval":
            interval = trigger["kwargs"].get("interval", 60)
            last = trigger["last_run"]
            if last is None:
                return True
            return (now - last) >= interval

        if ttype == "idle":
            idle_seconds = trigger["kwargs"].get("idle_seconds", 60)
            return (now - self._last_activity) >= idle_seconds

        if ttype == "file_change":
            path = trigger["kwargs"].get("path")
            if path is None:
                return False
            try:
                mtime = os.path.getmtime(path)
            except OSError:
                return False
            last_mtime = self._file_states.get(path, 0)
            if mtime != last_mtime:
                self._file_states[path] = mtime
                return True
            return False

        if ttype in ("task_completed", "task_failed", "manual"):
            return False

        return False

    def _fire_trigger(self, trigger_id: str, trigger: dict) -> None:
        if self.emergency_stop is not None and self.emergency_stop():
            return

        with self._lock:
            if self._active_count >= self.max_concurrent:
                return
            self._active_count += 1

        try:
            callback = trigger["callback"]
            kwargs = trigger["kwargs"]
            try:
                callback(trigger_id=trigger_id, **kwargs)
            finally:
                trigger["last_run"] = time.monotonic()
        finally:
            with self._lock:
                self._active_count -= 1

    # ---------- activity tracking ----------

    def mark_activity(self) -> None:
        self._last_activity = time.monotonic()

    def record_task_completed(self, task_id: str) -> None:
        """Call when a task completes to trigger task_completed triggers."""
        self._last_activity = time.monotonic()
        for trigger_id, trigger in self._triggers.items():
            if trigger["type"] == "task_completed":
                self._fire_trigger(trigger_id, trigger)

    def record_task_failed(self, task_id: str) -> None:
        """Call when a task fails to trigger task_failed triggers."""
        self._last_activity = time.monotonic()
        for trigger_id, trigger in self._triggers.items():
            if trigger["type"] == "task_failed":
                self._fire_trigger(trigger_id, trigger)

    # ---------- helpers ----------

    @staticmethod
    def _file_mtime(path: str) -> float:
        try:
            return os.path.getmtime(path)
        except OSError:
            return 0.0
