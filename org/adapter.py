from __future__ import annotations

from typing import Any

from brain import llm
from brain.provider import OllamaProvider


class AgentAdapter:
    """Abstract adapter for running an agent turn.

    Implementations wrap a model provider (Ollama or an external runtime) and
    expose a single ``run(request, context) -> str`` method. This keeps agent
    execution decoupled from any specific model provider.
    """

    def run(self, request: str, context: dict[str, Any] | None = None) -> str:
        raise NotImplementedError


class OllamaAdapter(AgentAdapter):
    """Runs an agent turn through the local Ollama provider.

    Uses the agent's configured model (from agent.model_settings) so each
    agent can target a different Ollama model.
    """

    def __init__(
        self,
        model: str | None = None,
        host: str | None = None,
    ) -> None:
        self.provider = OllamaProvider(host=host, model=model)

    def run(self, request: str, context: dict[str, Any] | None = None) -> str:
        context = context or {}
        messages = [
            {
                "role": "system",
                "content": context.get(
                    "system_prompt",
                    "You are a helpful assistant. Answer concisely and accurately.",
                ),
            },
            {"role": "user", "content": request},
        ]
        tools = context.get("tools", [])
        response = self.provider.chat(messages, tools)
        message = getattr(response, "message", None)
        content = getattr(message, "content", "") if message is not None else ""
        return str(content or "")


class ExternalAdapter(AgentAdapter):
    """Placeholder adapter for external model runtimes.

    Not implemented by default; configure an external runtime here when
    available.
    """

    def __init__(self, endpoint: str | None = None, api_key: str | None = None) -> None:
        self.endpoint = endpoint
        self.api_key = api_key

    def run(self, request: str, context: dict[str, Any] | None = None) -> str:
        raise NotImplementedError("External adapter not implemented")
