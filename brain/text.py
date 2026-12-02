import re

_THINK_BLOCK = re.compile(
    r"<(think|thinking|thought)>.*?</\1>",
    re.DOTALL | re.IGNORECASE,
)
_UNCLOSED_THINK = re.compile(
    r"<(think|thinking|thought)>.*\Z",
    re.DOTALL | re.IGNORECASE,
)


def strip_think(text: str) -> str:
    cleaned = _THINK_BLOCK.sub("", text or "")
    cleaned = _UNCLOSED_THINK.sub("", cleaned)
    return cleaned.strip()
