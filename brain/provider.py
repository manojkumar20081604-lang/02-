from typing import Any, Protocol

from ollama import Client

from config import settings


class Provider(Protocol):
    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        ...

    def health(self) -> tuple[bool, list[str]]:
        ...


class OllamaProvider:
    def __init__(self, host: str | None = None, model: str | None = None) -> None:
        self.host = host or settings.ollama_host
        self.model = model or settings.model
        self._client: Client | None = None

    def client(self) -> Client:
        if self._client is None:
            try:
                self._client = Client(host=self.host, timeout=180.0)
            except TypeError:
                self._client = Client(host=self.host)
        return self._client

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        try:
            options = {"temperature": 0.3}
            if tools:
                return self.client().chat(
                    model=self.model,
                    messages=messages,
                    tools=tools,
                    options=options,
                )
            return self.client().chat(
                model=self.model,
                messages=messages,
                options=options,
            )
        except Exception as exc:
            raise RuntimeError(
                f"Could not reach Ollama or model '{self.model}'. "
                f"Make sure Ollama is running and the model is pulled. ({exc})"
            ) from exc

    def health(self) -> tuple[bool, list[str]]:
        try:
            response = self.client().list()
            models = [model.model for model in getattr(response, "models", []) or []]
            return True, models
        except Exception as exc:
            return False, [str(exc)]
