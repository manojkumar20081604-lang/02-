import logging
import threading
import time
from typing import Any, Callable

from agent.executor import Executor
from agent.observer import Observation, Observer
from agent.planner import Planner
from agent.verifier import verify
from brain import llm
from brain.memory import Memory
from brain.provider import ModelUnavailableError
from brain.text import strip_think
from config import settings
from tools.registry import ToolRegistry

logger = logging.getLogger(__name__)

EventCallback = Callable[[dict[str, Any]], None]


class Orchestrator:
    def __init__(
        self,
        memory: Memory,
        registry: ToolRegistry,
        planner: Planner | None = None,
        executor: Executor | None = None,
        max_attempts: int | None = None,
        max_seconds: float | None = None,
        provider=None,
    ) -> None:
        self.memory = memory
        self.registry = registry
        self.planner = planner or Planner()
        self.executor = executor or Executor(memory, registry, provider=provider)
        self.max_attempts = max(
            1,
            min(
                max_attempts if max_attempts is not None else settings.max_step_attempts,
                5,
            ),
        )
        self.max_seconds = max_seconds
        self.observer = Observer()
        self.provider = provider

    def run(
        self,
        user_text: str,
        session: str = "cli",
        event_callback: EventCallback | None = None,
        cancel_event: threading.Event | None = None,
        resume: dict[str, Any] | None = None,
        provider=None,
    ) -> str:
        cancel_event = cancel_event or threading.Event()
        self.observer = Observer()
        started = time.monotonic()

        def expired() -> bool:
            return (
                self.max_seconds is not None
                and time.monotonic() - started >= self.max_seconds
            )

        def emit(event: dict[str, Any]) -> None:
            if event_callback is None:
                return
            try:
                event_callback(event)
            except Exception:
                logger.exception("event callback failed")

        if cancel_event.is_set():
            return self._finish(
                session, user_text, "Stopped by user.", emit, "cancelled"
            )

        completed_by_index: dict[int, dict[str, Any]] = {}
        previous_outputs: list[str] = []
        if resume is not None:
            steps = [
                str(step).strip()
                for step in (resume.get("plan") or [])
                if str(step).strip()
            ]
            if not steps:
                steps = [user_text]
                fallback = True
            else:
                fallback = bool(resume.get("fallback", False))
            for item in resume.get("steps") or []:
                if not isinstance(item, dict):
                    continue
                try:
                    index = int(item.get("index"))
                except (TypeError, ValueError):
                    continue
                if index < 0 or index >= len(steps):
                    continue
                status = str(item.get("status", "done"))
                if status not in {"done", "unverified"}:
                    continue
                completed_by_index[index] = item
                self.observer.record(
                    index=index,
                    goal=str(item.get("goal") or steps[index]),
                    status=status,
                    attempts=int(item.get("attempts", 1) or 1),
                    output=str(item.get("observation", "")),
                    events=[],
                )
            previous_outputs = [
                str(completed_by_index[index].get("observation", ""))
                for index in sorted(completed_by_index)
            ]
        else:
            steps, fallback = self.planner.plan(user_text, cancel_event)
            if not steps:
                steps = [user_text]
                fallback = True
        if cancel_event.is_set():
            return self._finish(
                session, user_text, "Stopped by user.", emit, "cancelled"
            )

        emit(
            {
                "type": "plan",
                "steps": steps,
                "fallback": fallback,
                "resumed": resume is not None,
            }
        )

        budget_hit = False
        for index, goal in enumerate(steps):
            if cancel_event.is_set():
                return self._finish(
                    session, user_text, "Stopped by user.", emit, "cancelled"
                )
            if index in completed_by_index:
                continue
            if expired():
                budget_hit = True
                emit(
                    {
                        "type": "budget_exhausted",
                        "completed": len(self.observer.observations),
                    }
                )
                break

            emit(
                {
                    "type": "step_start",
                    "index": index,
                    "total": len(steps),
                    "goal": goal,
                }
            )

            attempts = 0
            status = "failed"
            output = ""
            step_events: list[dict[str, Any]] = []

            while attempts < self.max_attempts:
                attempts += 1
                step_events = []

                def on_event(
                    event: dict[str, Any],
                    events: list[dict[str, Any]] = step_events,
                    step_index: int = index,
                ) -> None:
                    enriched = dict(event)
                    enriched["step"] = step_index
                    events.append(enriched)
                    emit(enriched)

                feedback = ""
                if attempts > 1:
                    feedback = (
                        f"Previous attempt failed: {output}\n"
                        "Try a different approach or verify the result."
                    )

                try:
                    output = self.executor.run_step(
                        request=user_text,
                        plan=steps,
                        index=index,
                        previous=previous_outputs,
                        feedback=feedback,
                        session=session,
                        event_callback=on_event,
                        cancel_event=cancel_event,
                    )
                except ModelUnavailableError:
                    raise
                except Exception as exc:
                    logger.exception("step executor failed")
                    output = f"Step executor error: {exc}"
                    status = "failed"
                else:
                    output = str(output)
                    status = verify(output, step_events)

                if status in {"done", "unverified", "cancelled"}:
                    break
                if attempts < self.max_attempts:
                    emit(
                        {
                            "type": "step_retry",
                            "index": index,
                            "attempt": attempts + 1,
                            "reason": output[:300],
                        }
                    )

            self.observer.record(
                index=index,
                goal=goal,
                status=status,
                attempts=attempts,
                output=output,
                events=step_events,
            )
            emit(
                {
                    "type": "step_result",
                    "index": index,
                    "total": len(steps),
                    "goal": goal,
                    "status": status,
                    "attempts": attempts,
                    "observation": output,
                }
            )

            if status == "cancelled":
                return self._finish(
                    session, user_text, "Stopped by user.", emit, "cancelled"
                )

            if status == "failed":
                answer = (
                    f"Task failed after {attempts} attempt(s) at step "
                    f"{index + 1} of {len(steps)} ({goal}).\n"
                    f"Last result: {output}"
                )
                return self._finish(session, user_text, answer, emit, "failed")

            previous_outputs.append(output)
            if expired():
                budget_hit = True
                emit(
                    {
                        "type": "budget_exhausted",
                        "completed": len(self.observer.observations),
                    }
                )
                break

        self.observer.observations.sort(key=lambda item: item.index)
        answer = self._final_answer(user_text, self.observer.observations, cancel_event, provider)
        if cancel_event.is_set():
            return self._finish(
                session, user_text, "Stopped by user.", emit, "cancelled"
            )

        if budget_hit:
            if self.observer.observations:
                answer = (
                    f"{answer}\n\nNote: time budget reached; this is the work "
                    "completed so far."
                )
            else:
                answer = "Time budget reached before any step completed."

        if any(item.status == "unverified" for item in self.observer.observations):
            answer = f"{answer}\n\nNote: some steps could not be verified."

        status = "budget" if budget_hit else "done"
        return self._finish(session, user_text, answer, emit, status)

    def _final_answer(
        self,
        request: str,
        observations: list[Observation],
        cancel_event: threading.Event,
        provider=None,
    ) -> str:
        if not observations:
            return "I could not produce a result."

        if len(observations) == 1:
            return observations[0].output

        lines = [
            f"{item.index + 1}. {item.goal}: {item.output}"
            for item in observations
        ]
        messages = [
            {
                "role": "system",
                "content": (
                    "You are 02, a local desktop assistant. Write one concise final "
                    "answer using only the step results below. Do not invent results. "
                    "If a step is unverified, say so."
                ),
            },
            {
                "role": "user",
                "content": f"Request: {request}\n\nStep results:\n" + "\n".join(lines),
            },
        ]

        try:
            if provider is not None:
                response = provider.chat(messages, [])
            else:
                response = llm.chat(messages, [])
            answer = strip_think(getattr(response.message, "content", "") or "").strip()
        except ModelUnavailableError:
            raise
        except Exception as exc:
            logger.warning("final answer synthesis failed: %s", exc)
            answer = ""

        if cancel_event.is_set():
            return ""
        return answer or "\n".join(lines)

    def _finish(
        self,
        session: str,
        request: str,
        answer: str,
        emit: EventCallback,
        status: str,
    ) -> str:
        self.observer.task_status = status
        self.memory.add_message(session, "user", request)
        self.memory.add_message(session, "assistant", answer)
        if status == "cancelled":
            emit({"type": "cancelled"})
        elif status == "failed":
            emit({"type": "task_failed", "message": answer})
        return answer
