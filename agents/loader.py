from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from config import settings

NAME_RE = re.compile(r"^[a-z][a-z0-9_-]*$")
BACKGROUND_ALLOWED_TOOLS = {"web_search", "read_web_page"}


def _parse_scalar(value: str):
    text = value.strip()
    if not text:
        return []
    if text.lower() in {"true", "yes", "on"}:
        return True
    if text.lower() in {"false", "no", "off"}:
        return False
    if text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        if not inner:
            return []
        return [item.strip().strip("'\"") for item in inner.split(",") if item.strip()]
    try:
        return int(text)
    except ValueError:
        return text.strip("'\"")


def _frontmatter(text: str) -> tuple[dict, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    try:
        end = next(
            index
            for index, line in enumerate(lines[1:], 1)
            if line.strip() == "---"
        )
    except StopIteration as exc:
        raise ValueError("Agent file frontmatter is not closed") from exc

    data: dict = {}
    current_key: str | None = None
    for line in lines[1:end]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if line[:1].isspace() and current_key is not None:
            if stripped.startswith("- "):
                existing = data.get(current_key)
                if not isinstance(existing, list):
                    existing = []
                existing.append(stripped[2:].strip().strip("'\""))
                data[current_key] = existing
            continue
        key, separator, value = line.partition(":")
        if not separator:
            continue
        current_key = key.strip().lower()
        data[current_key] = _parse_scalar(value)

    instructions = "\n".join(lines[end + 1 :]).strip()
    return data, instructions


@dataclass(frozen=True)
class AgentSpec:
    name: str
    description: str
    allowed_tools: tuple[str, ...]
    max_minutes: int
    max_steps: int
    instructions: str
    background: bool = False
    path: Path = field(default=Path("."))

    def require_background_safe(self) -> None:
        if not self.background:
            raise ValueError(f"Agent '{self.name}' is not a background agent")
        unsafe = sorted(set(self.allowed_tools) - BACKGROUND_ALLOWED_TOOLS)
        if unsafe:
            raise ValueError(
                f"Background agent '{self.name}' requests acting tools: "
                + ", ".join(unsafe)
            )


def _parse_agent(path: Path) -> AgentSpec:
    text = path.read_text(encoding="utf-8")
    data, instructions = _frontmatter(text)
    name = str(data.get("name") or path.stem).strip().lower()
    if not NAME_RE.match(name):
        raise ValueError(f"Invalid agent name: {name}")

    raw_tools = data.get("allowed_tools") or []
    if isinstance(raw_tools, str):
        raw_tools = [raw_tools]
    if not isinstance(raw_tools, list):
        raise ValueError("allowed_tools must be a list")
    tools = tuple(
        str(item).strip() for item in raw_tools if str(item).strip()
    )

    try:
        max_minutes = int(data.get("max_minutes", 10))
        max_steps = int(data.get("max_steps", 6))
    except (TypeError, ValueError) as exc:
        raise ValueError("max_minutes and max_steps must be integers") from exc
    if not 1 <= max_minutes <= 120:
        raise ValueError("max_minutes must be between 1 and 120")
    if not 1 <= max_steps <= 30:
        raise ValueError("max_steps must be between 1 and 30")

    return AgentSpec(
        name=name,
        description=str(data.get("description") or "").strip(),
        allowed_tools=tools,
        max_minutes=max_minutes,
        max_steps=max_steps,
        instructions=instructions,
        background=bool(data.get("background", False)),
        path=path,
    )


def load_agent(
    name: str,
    directory: Path | None = None,
    require_background: bool = False,
) -> AgentSpec:
    cleaned = name.strip().lower()
    if not NAME_RE.match(cleaned):
        raise ValueError(f"Invalid agent name: {name}")
    root = (directory or settings.agents_dir).resolve()
    path = (root / f"{cleaned}.md").resolve()
    if root != path.parent and root not in path.parents:
        raise ValueError("Agent path escapes the agents folder")
    if not path.is_file():
        raise FileNotFoundError(f"Agent file not found: {path}")
    spec = _parse_agent(path)
    if spec.name != cleaned:
        raise ValueError(f"Agent name '{spec.name}' does not match {path.name}")
    if require_background:
        spec.require_background_safe()
    return spec


def list_agents(directory: Path | None = None) -> list[AgentSpec]:
    root = (directory or settings.agents_dir).resolve()
    if not root.is_dir():
        return []
    agents = []
    for path in sorted(root.glob("*.md")):
        try:
            agents.append(_parse_agent(path))
        except ValueError:
            continue
    return agents
