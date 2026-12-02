import json
import logging
import threading
from typing import Any, Callable

from agent.orchestrator import Orchestrator
from brain.memory import Memory
from config import settings
from tools.registry import ToolRegistry

logger = logging.getLogger(__name__)

TaskEventCallback = Callable[[int, dict[str, Any]], None]


class TaskRunner:
    def __init__(
        self,
        memory: Memory,
        registry: ToolRegistry,
        on_event: TaskEventCallback | None = None,
        budget_seconds: float | None = None,
    ) -> None:
        self.memory = memory
        self.registry = registry
        self.on_event = on_event
        self.budget_seconds = budget_seconds
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._cancel_event: threading.Event | None = None
        self._current_id: int | None = None

    @property
    def current_id(self) -> int | None:
        return self._current_id

    def is_running(self) -> bool:
        thread = self._thread
        return thread is not None and thread.is_alive()

    def start(self, prompt: str, session: str | None = None) -> int:
        prompt = prompt.strip()
        if not prompt:
            raise ValueError("task cannot be empty")

        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                raise RuntimeError("A background task is already running.")

            task_id = self.memory.create_task(prompt, "running", "{}")
            task_session = session or f"background-{task_id}"
            cancel_event = threading.Event()
            checkpoint = {
                "request": prompt,
                "session": task_session,
                "plan": [],
                "steps": [],
                "answer": "",
            }
            self._current_id = task_id
            self._cancel_event = cancel_event
            self._thread = threading.Thread(
                target=self._run,
                args=(task_id, prompt, task_session, cancel_event, checkpoint, None),
                daemon=True,
                name=f"02-task-{task_id}",
            )
            self._thread.start()
            return task_id

    def resume(self, task_id: int) -> int:
        task = self.memory.get_task(task_id)
        if task is None:
            raise ValueError("Task not found.")
        if task["status"] not in {"interrupted", "budget"}:
            raise ValueError("Only interrupted or budget tasks can be resumed.")
        try:
            checkpoint = json.loads(task["checkpoint"] or "{}")
        except json.JSONDecodeError as exc:
            raise ValueError("Task checkpoint is not valid.") from exc
        if not checkpoint.get("plan"):
            raise ValueError("Task has no saved plan yet.")
        prompt = str(checkpoint.get("request") or task["name"]).strip()
        if not prompt:
            raise ValueError("Task has no saved request.")

        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                raise RuntimeError("A background task is already running.")

            task_session = str(checkpoint.get("session") or f"background-{task_id}")
            cancel_event = threading.Event()
            self.memory.update_task(
                task_id,
                status="running",
                checkpoint=json.dumps(checkpoint, ensure_ascii=False, default=str),
            )
            self._current_id = task_id
            self._cancel_event = cancel_event
            self._thread = threading.Thread(
                target=self._run,
                args=(task_id, prompt, task_session, cancel_event, checkpoint, checkpoint),
                daemon=True,
                name=f"02-task-{task_id}",
            )
            self._thread.start()
            return task_id

    def resume_next_interrupted(self) -> int | None:
        if self.is_running():
            return None
        for task in reversed(self.memory.list_tasks(50)):
            if task["status"] != "interrupted":
                continue
            try:
                return self.resume(int(task["id"]))
            except (RuntimeError, ValueError) as exc:
                logger.warning("could not resume task %s: %s", task["id"], exc)
        return None

    def cancel(self) -> bool:
        with self._lock:
            if self._cancel_event is None or self._current_id is None:
                return False
            self._cancel_event.set()
            return True

    def wait(self, timeout: float | None = None) -> bool:
        thread = self._thread
        if thread is None:
            return True
        thread.join(timeout)
        return not thread.is_alive()

    def _run(
        self,
        task_id: int,
        prompt: str,
        session: str,
        cancel_event: threading.Event,
        checkpoint: dict[str, Any],
        resume: dict[str, Any] | None = None,
    ) -> None:
        def handle(event: dict[str, Any]) -> None:
            kind = event.get("type")
            changed = False
            if kind == "plan":
                checkpoint["plan"] = list(event.get("steps", []))
                changed = True
            elif kind == "step_result":
                checkpoint["steps"].append(
                    {
                        "index": event.get("index"),
                        "goal": event.get("goal"),
                        "status": event.get("status"),
                        "attempts": event.get("attempts"),
                        "observation": str(event.get("observation", ""))[:4000],
                    }
                )
                changed = True

            if changed:
                self.memory.update_task(
                    task_id,
                    checkpoint=json.dumps(checkpoint, ensure_ascii=False, default=str),
                )
            self._notify(task_id, event)

        try:
            budget = (
                self.budget_seconds
                if self.budget_seconds is not None
                else max(1, settings.task_budget_minutes) * 60
            )
            orchestrator = Orchestrator(
                self.memory,
                self.registry,
                max_seconds=budget,
            )
            answer = orchestrator.run(
                prompt,
                session=session,
                event_callback=handle,
                cancel_event=cancel_event,
                resume=resume,
            )
            status = orchestrator.observer.task_status
            if status == "done" and any(
                item.status == "unverified"
                for item in orchestrator.observer.observations
            ):
                status = "unverified"
            if status not in {"done", "unverified", "failed", "cancelled", "budget"}:
                status = "done"

            checkpoint["answer"] = answer
            self.memory.update_task(
                task_id,
                status=status,
                checkpoint=json.dumps(checkpoint, ensure_ascii=False, default=str),
            )
            self._notify(
                task_id,
                {"type": "task_finished", "status": status, "answer": answer},
            )
        except Exception as exc:
            logger.exception("background task %s failed", task_id)
            answer = f"Task error: {exc}"
            checkpoint["answer"] = answer
            self.memory.update_task(
                task_id,
                status="failed",
                checkpoint=json.dumps(checkpoint, ensure_ascii=False, default=str),
            )
            self._notify(
                task_id,
                {"type": "task_finished", "status": "failed", "answer": answer},
            )
        finally:
            with self._lock:
                if self._current_id == task_id:
                    self._thread = None
                    self._cancel_event = None
                    self._current_id = None

    def _notify(self, task_id: int, event: dict[str, Any]) -> None:
        if self.on_event is None:
            return
        try:
            self.on_event(task_id, event)
        except Exception:
            logger.exception("task event callback failed")
