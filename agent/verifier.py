from typing import Any


def verify(output: str, events: list[dict[str, Any]]) -> str:
    text = output.strip()
    if not text:
        return "failed"
    if text.startswith("Stopped by user."):
        return "cancelled"
    if text.startswith("I stopped after too many tool steps"):
        return "failed"

    statuses = [
        event.get("status")
        for event in events
        if event.get("type") == "tool_result"
    ]
    if not statuses:
        return "done"

    last = statuses[-1]
    if last == "failed":
        return "failed"
    if last in {"unverified", "started", "ask"}:
        return "unverified"
    return "done"
