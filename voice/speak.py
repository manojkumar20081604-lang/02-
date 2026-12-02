import re

from brain.text import strip_think

_engine = None


def _clean(text: str) -> str:
    cleaned = strip_think(text)
    cleaned = re.sub(r"[^\w\s.,!?;:'\"()\-]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def speak(text: str) -> None:
    cleaned = _clean(text)
    if not cleaned:
        return

    global _engine
    try:
        import pyttsx3
    except ImportError as exc:
        raise RuntimeError(
            "pyttsx3 is not installed. Run: pip install -r requirements-voice.txt"
        ) from exc

    if _engine is None:
        _engine = pyttsx3.init()
        _engine.setProperty("rate", 175)

    _engine.say(cleaned)
    _engine.runAndWait()
