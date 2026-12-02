from brain.provider import OllamaProvider

_provider: OllamaProvider | None = None


def provider() -> OllamaProvider:
    global _provider
    if _provider is None:
        _provider = OllamaProvider()
    return _provider


def chat(messages: list, tools: list[dict]):
    return provider().chat(messages, tools)


def health() -> tuple[bool, list[str]]:
    return provider().health()
