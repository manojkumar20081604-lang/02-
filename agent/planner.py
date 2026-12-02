import json
import logging
import re

from brain import llm
from brain.text import strip_think
from config import settings

logger = logging.getLogger(__name__)

_SEQUENCE_WORDS = re.compile(
    r"\b(then|after that|afterwards|before|also|first|second|third|finally|next|steps?)\b",
    re.IGNORECASE,
)


class Planner:
    def __init__(self, max_steps: int | None = None, enabled: bool | None = None) -> None:
        limit = max_steps if max_steps is not None else settings.max_plan_steps
        self.max_steps = max(1, min(limit, 10))
        self.enabled = settings.planner_enabled if enabled is None else enabled

    def plan(self, request: str, cancel_event=None) -> tuple[list[str], bool]:
        if not self.enabled or self._simple(request):
            return [request], False

        messages = [
            {
                "role": "system",
                "content": (
                    "You are the planner for 02, a local Windows assistant. "
                    f"Break the request into at most {self.max_steps} concrete steps. "
                    "Each step is a short imperative goal. Use one step for simple "
                    "requests. Do not name tools, do not invent results, and do not "
                    "add commentary. Return only JSON in the form "
                    '{"steps": ["step one", "step two"]}.'
                ),
            },
            {"role": "user", "content": request},
        ]

        try:
            response = llm.chat(messages, [])
        except Exception as exc:
            logger.warning("planner failed, using one step: %s", exc)
            return [request], True

        if cancel_event is not None and cancel_event.is_set():
            return [request], True

        content = strip_think(getattr(response.message, "content", "") or "")
        steps = self._parse(content)
        if not steps:
            logger.warning("planner returned no usable steps")
            return [request], True
        return steps[: self.max_steps], False

    def _simple(self, request: str) -> bool:
        words = re.findall(r"[a-z0-9']+", request.lower())
        return len(words) <= 14 and not _SEQUENCE_WORDS.search(request)

    def _parse(self, content: str) -> list[str]:
        text = content.strip()
        if text.startswith("```"):
            text = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", text)
            text = re.sub(r"\s*```$", "", text)

        data = self._load_json(text)
        if data is None:
            return []

        if isinstance(data, dict):
            raw = data.get("steps") or data.get("plan") or []
        elif isinstance(data, list):
            raw = data
        else:
            return []

        steps: list[str] = []
        for item in raw:
            if isinstance(item, str):
                step = item
            elif isinstance(item, dict):
                step = (
                    item.get("goal")
                    or item.get("step")
                    or item.get("description")
                    or ""
                )
            else:
                continue

            step = " ".join(str(step).split()).strip()
            if step:
                steps.append(step)
        return steps

    def _load_json(self, text: str):
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        for opener, closer in (("{", "}"), ("[", "]")):
            start = text.find(opener)
            end = text.rfind(closer)
            if start == -1 or end <= start:
                continue
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                continue
        return None
