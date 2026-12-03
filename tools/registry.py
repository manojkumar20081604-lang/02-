from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

logger = logging.getLogger(__name__)


class Permission(str, Enum):
    SAFE = "safe"
    CONFIRM = "confirm"
    BLOCKED = "blocked"


class ResultStatus(str, Enum):
    DONE = "done"
    UNVERIFIED = "unverified"
    FAILED = "failed"
    ASK = "ask"
    STARTED = "started"


@dataclass
class ToolResult:
    status: ResultStatus
    message: str

    def __str__(self) -> str:
        return f"{self.status.value}: {self.message}"


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    permission: Permission
    func: Callable[..., str | ToolResult]
    short_description: str = ""
    timeout: float = 30.0
    confirmation: Callable[[dict[str, Any]], str] | None = None
    redact_arguments: tuple[str, ...] = ()

    def definition(self, short: bool = False) -> dict[str, Any]:
        description = self.description
        if short:
            description = self.short_description or self.description.split(".")[0][:100]
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": description,
                "parameters": self.parameters,
            },
        }


Confirmer = Callable[[str], bool]
ActionLogger = Callable[..., None]

_TYPE_CHECKS: dict[str, Callable[[Any], bool]] = {
    "string": lambda value: isinstance(value, str),
    "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
    "number": lambda value: isinstance(value, (int, float)) and not isinstance(value, bool),
    "boolean": lambda value: isinstance(value, bool),
    "array": lambda value: isinstance(value, list),
    "object": lambda value: isinstance(value, dict),
}

_CORE_TOOLS = {"recall_memory", "remember_fact", "get_current_time"}
_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "can",
    "do",
    "for",
    "from",
    "i",
    "in",
    "is",
    "it",
    "me",
    "my",
    "of",
    "on",
    "please",
    "the",
    "to",
    "with",
    "you",
}


def validate_arguments(tool: Tool, arguments: Any) -> str | None:
    if not isinstance(arguments, dict):
        return "arguments must be an object"

    schema = tool.parameters or {}
    properties = schema.get("properties", {})
    required = schema.get("required", [])

    for key in required:
        if key not in arguments:
            return f"missing required argument: {key}"

    for key, value in arguments.items():
        spec = properties.get(key)
        if spec is None:
            return f"unknown argument: {key}"

        expected = spec.get("type")
        checker = _TYPE_CHECKS.get(expected or "")
        if checker is not None and not checker(value):
            return f"argument '{key}' must be {expected}"

        choices = spec.get("enum")
        if choices is not None and value not in choices:
            return f"argument '{key}' must be one of {choices}"

    return None


@dataclass
class ToolRegistry:
    tools: list[Tool] = field(default_factory=list)
    confirmer: Confirmer | None = None
    log_action: ActionLogger | None = None

    def __post_init__(self) -> None:
        self._by_name: dict[str, Tool] = {}
        for tool in self.tools:
            self._by_name[tool.name] = tool

    def register(self, tool: Tool) -> None:
        if tool.name in self._by_name:
            self.tools = [existing for existing in self.tools if existing.name != tool.name]
        self.tools.append(tool)
        self._by_name[tool.name] = tool

    def safe_arguments(self, name: str, arguments: Any) -> Any:
        if not isinstance(arguments, dict):
            return {}
        tool = self._by_name.get(name)
        if tool is None or not tool.redact_arguments:
            return arguments
        safe = dict(arguments)
        for key in tool.redact_arguments:
            if key in safe:
                safe[key] = "[redacted]"
        return safe

    def definitions(
        self,
        short: bool = False,
        query: str | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        tools = self._select_tools(query, limit)
        return [tool.definition(short=short) for tool in tools]

    def _select_tools(self, query: str | None, limit: int | None) -> list[Tool]:
        if not limit or len(self.tools) <= limit:
            return list(self.tools)

        words = set(re.findall(r"[a-z0-9_]+", (query or "").lower())) - _STOPWORDS
        scored: list[tuple[int, int, Tool]] = []
        for index, tool in enumerate(self.tools):
            text = f"{tool.name} {tool.description} {tool.short_description}".lower()
            score = sum(1 for word in words if word in text)
            if tool.name in _CORE_TOOLS:
                score += 3
            scored.append((score, index, tool))

        scored.sort(key=lambda item: (item[0], -item[1]), reverse=True)
        return [tool for _, _, tool in scored[:limit]]

    def execute(self, name: str, arguments: Any, session: str = "default") -> str:
        return str(self.execute_result(name, arguments, session=session))

    def execute_result(
        self, name: str, arguments: Any, session: str = "default"
    ) -> ToolResult:
        tool = self._by_name.get(name)
        if tool is None:
            result = ToolResult(ResultStatus.FAILED, f"Unknown tool: {name}")
            self._log(session, name, arguments, str(result), result.status.value)
            return result

        if tool.permission == Permission.BLOCKED:
            result = ToolResult(ResultStatus.FAILED, f"Blocked tool: {name}")
            self._log(session, name, arguments, str(result), result.status.value, tool)
            return result

        error = validate_arguments(tool, arguments)
        if error is not None:
            result = ToolResult(ResultStatus.FAILED, f"Invalid arguments for {name}: {error}")
            self._log(session, name, arguments, str(result), result.status.value, tool)
            return result

        if tool.permission == Permission.CONFIRM:
            if tool.confirmation is not None:
                try:
                    prompt = tool.confirmation(arguments)
                except Exception as exc:
                    result = ToolResult(
                        ResultStatus.FAILED,
                        f"Could not prepare confirmation for {name}: {exc}",
                    )
                    self._log(
                        session,
                        name,
                        arguments,
                        str(result),
                        result.status.value,
                        tool,
                    )
                    return result
            else:
                preview = str(arguments)
                if len(preview) > 300:
                    preview = f"{preview[:300]}..."
                prompt = f"Run {name} with {preview}?"
            approved = bool(self.confirmer and self.confirmer(prompt))
            if not approved:
                result = ToolResult(
                    ResultStatus.FAILED,
                    "Cancelled by user. Do not retry unless the user asks.",
                )
                self._log(session, name, arguments, str(result), result.status.value, tool)
                return result

        raw = self._run(tool, arguments)
        if isinstance(raw, ToolResult):
            result = raw
        else:
            result = ToolResult(ResultStatus.DONE, str(raw))

        self._log(session, name, arguments, str(result), result.status.value, tool)
        logger.info("tool=%s status=%s", name, result.status.value)
        return result

    def _run(self, tool: Tool, arguments: dict[str, Any]) -> str | ToolResult:
        executor = ThreadPoolExecutor(max_workers=1)
        try:
            future = executor.submit(tool.func, **arguments)
            try:
                return future.result(timeout=tool.timeout)
            except FuturesTimeoutError:
                return ToolResult(
                    ResultStatus.FAILED,
                    f"Tool {tool.name} timed out after {tool.timeout:g}s.",
                )
            except TypeError as exc:
                return ToolResult(
                    ResultStatus.FAILED,
                    f"Invalid arguments for {tool.name}: {exc}",
                )
            except Exception as exc:
                return ToolResult(ResultStatus.FAILED, f"Tool {tool.name} failed: {exc}")
        finally:
            executor.shutdown(wait=False, cancel_futures=True)

    def _log(
        self,
        session: str,
        name: str,
        arguments: Any,
        result: str,
        status: str,
        tool: Tool | None = None,
    ) -> None:
        if self.log_action is not None:
            self.log_action(
                session=session,
                tool=name,
                arguments=(
                    self.safe_arguments(tool.name, arguments)
                    if tool is not None
                    else (arguments if isinstance(arguments, dict) else {})
                ),
                result=result,
                status=status,
            )
