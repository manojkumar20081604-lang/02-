import json
import logging
import threading
import time
from typing import Any, Callable

from agent.orchestrator import Orchestrator
from agents.loader import load_agent
from brain.memory import Memory
from brain.provider import ModelUnavailableError
from config import settings
from research.agent import ResearchAgent
from research.store import PageStore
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
        retry_delay_seconds: float = 300.0,
        research_factory: Callable[..., Any] | None = None,
    ) -> None:
        self.memory = memory
        self.registry = registry
        self.on_event = on_event
        self.budget_seconds = budget_seconds
        self.retry_delay_seconds = max(0.0, retry_delay_seconds)
        self.research_factory = research_factory
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._cancel_event: threading.Event | None = None
        self._current_id: int | None = None
        self._amendments: list[str] = []
        self._writeup_requested = threading.Event()

    @property
    def current_id(self) -> int | None:
        return self._current_id

    def is_running(self) -> bool:
        thread = self._thread
        return thread is not None and thread.is_alive()

    def start(self, prompt: str, session: str | None = None, agent: str | None = None) -> int:
        prompt = prompt.strip()
        if not prompt:
            raise ValueError("task cannot be empty")

        spec = None
        if agent:
            spec = load_agent(agent, require_background=True)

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
            if spec is not None:
                checkpoint["agent"] = spec.name
            self._current_id = task_id
            self._cancel_event = cancel_event
            self._amendments = []
            self._writeup_requested.clear()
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
        if task["status"] not in {"interrupted", "budget", "paused"}:
            raise ValueError("Only interrupted, paused, or budget tasks can be resumed.")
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
            self._amendments = []
            self._writeup_requested.clear()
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
            if task["status"] not in {"interrupted", "paused"}:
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

    def request_writeup(self) -> bool:
        with self._lock:
            if self._cancel_event is None or self._current_id is None:
                return False
            self._writeup_requested.set()
            self._cancel_event.set()
            return True

    def amend(self, instruction: str) -> bool:
        instruction = instruction.strip()
        if not instruction:
            raise ValueError("instruction cannot be empty")
        with self._lock:
            if self._cancel_event is None or self._current_id is None:
                return False
            self._amendments.append(instruction)
            self._cancel_event.set()
            return True

    def status_text(self) -> str:
        task_id = self.current_id
        if task_id is None:
            tasks = self.memory.list_tasks(5)
            if not tasks:
                return "No background tasks yet."
            return "Recent tasks:\n" + "\n".join(
                f"#{task['id']} [{task['status']}] {task['name']}" for task in tasks
            )

        task = self.memory.get_task(task_id)
        if task is None:
            return f"Task #{task_id} is no longer available."
        try:
            checkpoint = json.loads(task.get("checkpoint") or "{}")
        except json.JSONDecodeError:
            checkpoint = {}
        steps = checkpoint.get("steps") or []
        lines = [f"Task #{task_id} is {task['status']}."]
        if steps:
            last = steps[-1]
            lines.append(
                f"Last step {int(last.get('index', 0)) + 1}: "
                f"{last.get('goal', '')} -> {last.get('status', '')}"
            )
            lines.append(f"Result: {str(last.get('observation', ''))[:600]}")
        else:
            lines.append("No steps have completed yet.")
        if checkpoint.get("answer"):
            lines.append(f"Current answer: {checkpoint['answer']}")
        return "\n".join(lines)

    def _take_amendments(self) -> list[str]:
        with self._lock:
            items = list(self._amendments)
            self._amendments = []
            return items

    def _apply_amendments(
        self,
        task_id: int,
        prompt: str,
        checkpoint: dict[str, Any],
    ) -> bool:
        amendments = self._take_amendments()
        if not amendments:
            return False
        plan = [str(step) for step in (checkpoint.get("plan") or [prompt])]
        plan.extend(amendments)
        checkpoint["plan"] = plan
        checkpoint["answer"] = ""
        self.memory.update_task(
            task_id,
            status="running",
            checkpoint=json.dumps(checkpoint, ensure_ascii=False, default=str),
        )
        self._notify(
            task_id,
            {"type": "task_amended", "instructions": amendments},
        )
        return True

    def _writeup_answer(self, checkpoint: dict[str, Any]) -> str:
        steps = checkpoint.get("steps") or []
        if not steps:
            return "Stopped before any step completed."
        lines = [
            f"{int(step.get('index', 0)) + 1}. {step.get('goal', '')}: "
            f"{str(step.get('observation', ''))[:1000]}"
            for step in steps
        ]
        return "Stopped early. Work completed so far:\n" + "\n".join(lines)

    def _complete_writeup(self, task_id: int, checkpoint: dict[str, Any]) -> None:
        answer = self._writeup_answer(checkpoint)
        self._writeup_requested.clear()
        checkpoint["answer"] = answer
        self.memory.update_task(
            task_id,
            status="done",
            checkpoint=json.dumps(checkpoint, ensure_ascii=False, default=str),
        )
        self._notify(
            task_id,
            {"type": "task_finished", "status": "done", "answer": answer},
        )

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
            agent_spec = None
            agent_name = str(checkpoint.get("agent") or "").strip()
            if agent_name:
                agent_spec = load_agent(agent_name, require_background=True)
            budget_minutes = max(1, settings.task_budget_minutes)
            if agent_spec is not None:
                budget_minutes = min(budget_minutes, agent_spec.max_minutes)
            budget = (
                self.budget_seconds
                if self.budget_seconds is not None
                else budget_minutes * 60
            )
            deadline = time.monotonic() + budget
            resume_state = resume
            while True:
                remaining = max(0.0, deadline - time.monotonic())
                try:
                    if agent_spec is not None:
                        if self.research_factory is not None:
                            worker = self.research_factory(agent_spec, remaining)
                        else:
                            worker = ResearchAgent(
                                agent_spec,
                                store=PageStore(settings.research_dir),
                                max_seconds=remaining,
                            )
                    else:
                        worker = Orchestrator(
                            self.memory,
                            self.registry,
                            max_seconds=remaining,
                        )
                    answer = worker.run(
                        prompt,
                        session=session,
                        event_callback=handle,
                        cancel_event=cancel_event,
                        resume=resume_state,
                    )
                    if self._writeup_requested.is_set():
                        self._complete_writeup(task_id, checkpoint)
                        return
                    status = worker.observer.task_status
                    if status == "done" and any(
                        item.status == "unverified"
                        for item in worker.observer.observations
                    ):
                        status = "unverified"
                    if status not in {
                        "done",
                        "unverified",
                        "failed",
                        "cancelled",
                        "budget",
                    }:
                        status = "done"
                    if self._apply_amendments(task_id, prompt, checkpoint):
                        cancel_event.clear()
                        resume_state = checkpoint
                        continue

                    checkpoint["answer"] = answer
                    self.memory.update_task(
                        task_id,
                        status=status,
                        checkpoint=json.dumps(
                            checkpoint, ensure_ascii=False, default=str
                        ),
                    )
                    self._notify(
                        task_id,
                        {
                            "type": "task_finished",
                            "status": status,
                            "answer": answer,
                        },
                    )
                    return
                except ModelUnavailableError as exc:
                    if self._writeup_requested.is_set():
                        self._complete_writeup(task_id, checkpoint)
                        return
                    amended = self._apply_amendments(task_id, prompt, checkpoint)
                    if amended:
                        cancel_event.clear()
                    checkpoint["answer"] = ""
                    self.memory.update_task(
                        task_id,
                        status="paused",
                        checkpoint=json.dumps(
                            checkpoint, ensure_ascii=False, default=str
                        ),
                    )
                    self._notify(
                        task_id,
                        {
                            "type": "task_paused",
                            "message": str(exc),
                            "retry_in": int(self.retry_delay_seconds),
                        },
                    )
                    if cancel_event.wait(self.retry_delay_seconds):
                        if self._writeup_requested.is_set():
                            self._complete_writeup(task_id, checkpoint)
                            return
                        answer = "Stopped by user."
                        checkpoint["answer"] = answer
                        self.memory.update_task(
                            task_id,
                            status="cancelled",
                            checkpoint=json.dumps(
                                checkpoint, ensure_ascii=False, default=str
                            ),
                        )
                        self._notify(
                            task_id,
                            {
                                "type": "task_finished",
                                "status": "cancelled",
                                "answer": answer,
                            },
                        )
                        return
                    resume_state = checkpoint
                except Exception as exc:
                    logger.exception("background task %s failed", task_id)
                    answer = f"Task error: {exc}"
                    checkpoint["answer"] = answer
                    self.memory.update_task(
                        task_id,
                        status="failed",
                        checkpoint=json.dumps(
                            checkpoint, ensure_ascii=False, default=str
                        ),
                    )
                    self._notify(
                        task_id,
                        {
                            "type": "task_finished",
                            "status": "failed",
                            "answer": answer,
                        },
                    )
                    return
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
