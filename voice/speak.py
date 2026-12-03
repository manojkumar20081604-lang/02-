from __future__ import annotations

import re
from typing import Any

from brain.text import strip_think
from config import settings

_omnivoice_model: Any = None
_pyttsx3_engine: Any = None


def _clean(text: str) -> str:
    cleaned = strip_think(text)
    cleaned = re.sub(r"[^\w\s.,!?;:'\"()\-]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _load_omnivoice() -> Any:
    global _omnivoice_model
    if _omnivoice_model is not None:
        return _omnivoice_model
    if not settings.omnivoice_enabled:
        return None
    try:
        from omnivoice import OmniVoice

        dtype = (
            "float16"
            if settings.omnivoice_dtype == "float16"
            else "bfloat16"
            if settings.omnivoice_dtype == "bfloat16"
            else "float32"
        )
        _omnivoice_model = OmniVoice.from_pretrained(
            "k2-fsa/OmniVoice",
            device_map=settings.omnivoice_device,
            dtype=dtype,
        )
    except Exception:
        _omnivoice_model = None
    return _omnivoice_model


def _load_pyttsx3() -> Any:
    global _pyttsx3_engine
    if _pyttsx3_engine is not None:
        return _pyttsx3_engine
    try:
        import pyttsx3

        _pyttsx3_engine = pyttsx3.init()
        _pyttsx3_engine.setProperty("rate", 175)
    except Exception:
        _pyttsx3_engine = None
    return _pyttsx3_engine


def _play_omnivoice_audio(audio: list) -> None:
    try:
        import sounddevice as sd

        for segment in audio:
            sd.play(segment, 24000)
            sd.wait()
    except Exception as exc:
        raise RuntimeError(
            "sounddevice is required to play OmniVoice audio. "
            "Install it with: pip install sounddevice"
        ) from exc


def speak(text: str) -> None:
    cleaned = _clean(text)
    if not cleaned:
        return

    model = _load_omnivoice()
    if model is not None:
        try:
            kwargs: dict[str, Any] = {"text": cleaned}
            if settings.omnivoice_ref_audio:
                kwargs["ref_audio"] = settings.omnivoice_ref_audio
            if settings.omnivoice_ref_text:
                kwargs["ref_text"] = settings.omnivoice_ref_text
            audio = model.generate(**kwargs)
            _play_omnivoice_audio(audio)
            return
        except Exception:
            pass

    engine = _load_pyttsx3()
    if engine is not None:
        try:
            engine.say(cleaned)
            engine.runAndWait()
            return
        except Exception:
            pass

    raise RuntimeError(
        "No TTS engine available. Install omnivoice or pyttsx3: "
        "pip install -r requirements-voice.txt"
    )
