import threading
from typing import Any, Callable

from brain.agent import Agent
from brain.memory import Memory
from tools.registry import ToolRegistry

EventCallback = Callable[[dict[str, Any]], None]


class Executor:
    def __init__(
        self,
        memory: Memory,
        registry: ToolRegistry,
        provider=None,
    ) -> None:
        self.agent = Agent(memory=memory, registry=registry, provider=provider)
        self.provider = provider

    def run_step(
        self,
        request: str,
        plan: list[str],
        index: int,
        previous: list[str],
        feedback: str,
        session: str,
        event_callback: EventCallback,
        cancel_event: threading.Event,
    ) -> str:
        plan_text = "\n".join(f"{number}. {step}" for number, step in enumerate(plan, 1))
        previous_text = "\n".join(f"- {result}" for result in previous) or "(none)"
        lines = [
            f"Overall request: {request}",
            "",
            "Plan:",
            plan_text,
            "",
            "Previous results:",
            previous_text,
            "",
            f"Current step {index + 1} of {len(plan)}: {plan[index]}",
        ]
        if feedback:
            lines.extend(["", feedback])
        lines.extend(
            [
                "",
                "Work only on the current step. Use tools when they help. "
                "Report what actually happened with the correct result word. "
                "Do not repeat earlier steps.",
            ]
        )

        return self.agent.run(
            "\n".join(lines),
            session=session,
            event_callback=event_callback,
            cancel_event=cancel_event,
            tool_query=plan[index],
            save_history=False,
            load_history=False,
            provider=self.provider,
        )
