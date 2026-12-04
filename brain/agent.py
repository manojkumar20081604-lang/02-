from __future__ import annotations

import json
import logging
import threading
from typing import Any, Callable

from brain import llm
from brain.memory import Memory
from brain.prompts import system_prompt
from brain.text import strip_think
from config import settings
from tools.registry import ToolRegistry

logger = logging.getLogger(__name__)

EventCallback = Callable[[dict[str, Any]], None]


class Agent:
    def __init__(self, memory: Memory, registry: ToolRegistry, provider=None):
        self.memory = memory
        self.registry = registry
        self.provider = provider

    def _chat(self, messages, tools):
        if self.provider is not None:
            return self.provider.chat(messages, tools)
        return llm.chat(messages, tools)

    def run(
        self,
        user_text: str,
        session: str = "cli",
        event_callback: EventCallback | None = None,
        cancel_event: threading.Event | None = None,
        tool_query: str | None = None,
        save_history: bool = True,
        load_history: bool = True,
        provider=None,
    ) -> str:
        cancel_event = cancel_event or threading.Event()

        def emit(event: dict[str, Any]) -> None:
            if event_callback is None:
                return
            try:
                event_callback(event)
            except Exception:
                logger.exception("event callback failed")

        if cancel_event.is_set():
            return self._stopped(session, user_text, emit, save_history)

        history = self.memory.get_history(session, 24) if load_history else []
        messages: list = [
            {
                "role": "system",
                "content": system_prompt(
                    core_facts=self.memory.core_facts_text(),
                    memory_index=self.memory.memory_index_text(),
                ),
            },
            *history,
            {"role": "user", "content": user_text},
        ]

        last_signature: tuple[str, str] | None = None
        last_result: str | None = None
        last_status: str | None = None

        for _ in range(settings.max_steps):
            if cancel_event.is_set():
                return self._stopped(session, user_text, emit, save_history)

            definitions = self.registry.definitions(
                short=True, query=tool_query or user_text, limit=12
            )
            provider = provider or self.provider
            if provider is not None:
                response = provider.chat(messages, definitions)
            else:
                response = llm.chat(messages, definitions)
            if cancel_event.is_set():
                return self._stopped(session, user_text, emit, save_history)

            message = response.message
            messages.append(message)

            tool_calls = getattr(message, "tool_calls", None) or []
            if not tool_calls:
                answer = strip_think(message.content or "").strip() or "(no response)"
                if save_history:
                    self.memory.add_message(session, "user", user_text)
                    self.memory.add_message(session, "assistant", answer)
                return answer

            for call in tool_calls:
                if cancel_event.is_set():
                    return self._stopped(session, user_text, emit, save_history)

                name = call.function.name
                arguments = call.function.arguments or {}
                if isinstance(arguments, str):
                    try:
                        arguments = json.loads(arguments)
                    except json.JSONDecodeError:
                        arguments = {}

                signature = (name, json.dumps(arguments, sort_keys=True, default=str))
                emit(
                    {
                        "type": "tool_start",
                        "name": name,
                        "arguments": self.registry.safe_arguments(name, arguments),
                    }
                )
                if signature == last_signature and last_result is not None:
                    result = last_result
                    status = last_status or "done"
                    emit(
                        {
                            "type": "tool_skip",
                            "name": name,
                            "status": status,
                            "result": result,
                        }
                    )
                    logger.info("repeat call skipped: %s", name)
                else:
                    result_obj = self.registry.execute_result(
                        name, arguments, session=session
                    )
                    result = str(result_obj)
                    status = result_obj.status.value
                    last_signature = signature
                    last_result = result
                    last_status = status
                    emit(
                        {
                            "type": "tool_result",
                            "name": name,
                            "status": status,
                            "result": result_obj.message,
                        }
                    )

                messages.append({"role": "tool", "tool_name": name, "content": str(result)})
                logger.debug("tool=%s result=%s", name, result)

                if cancel_event.is_set():
                    return self._stopped(session, user_text, emit, save_history)

        fallback = "I stopped after too many tool steps. Try a smaller request."
        if save_history:
            self.memory.add_message(session, "user", user_text)
            self.memory.add_message(session, "assistant", fallback)
        return fallback

    def _stopped(
        self,
        session: str,
        user_text: str,
        emit: EventCallback,
        save_history: bool = True,
    ) -> str:
        answer = "Stopped by user."
        if save_history:
            self.memory.add_message(session, "user", user_text)
            self.memory.add_message(session, "assistant", answer)
        emit({"type": "cancelled"})
        return answer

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
