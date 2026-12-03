from __future__ import annotations

import re
from typing import Any

from brain.text import strip_think
from config import settings

_omnivoice_model: Any = None
_kokoro_pipeline: Any = None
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


def _load_kokoro() -> Any:
    global _kokoro_pipeline
    if _kokoro_pipeline is not None:
        return _kokoro_pipeline
    if not settings.kokoro_enabled:
        return None
    try:
        from kokoro import KPipeline

        _kokoro_pipeline = KPipeline(lang_code=settings.kokoro_lang_code)
    except Exception:
        _kokoro_pipeline = None
    return _kokoro_pipeline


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


def _play_audio(audio: list | Any, sample_rate: int = 24000) -> None:
    try:
        import sounddevice as sd

        if isinstance(audio, list):
            for segment in audio:
                sd.play(segment, sample_rate)
                sd.wait()
        else:
            sd.play(audio, sample_rate)
            sd.wait()
    except Exception as exc:
        raise RuntimeError(
            "sounddevice is required to play TTS audio. "
            "Install it with: pip install sounddevice"
        ) from exc


def speak(text: str) -> None:
    cleaned = _clean(text)
    if not cleaned:
        return

    # Try OmniVoice first (voice cloning, best quality)
    model = _load_omnivoice()
    if model is not None:
        try:
            kwargs: dict[str, Any] = {"text": cleaned}
            if settings.omnivoice_ref_audio:
                kwargs["ref_audio"] = settings.omnivoice_ref_audio
            if settings.omnivoice_ref_text:
                kwargs["ref_text"] = settings.omnivoice_ref_text
            audio = model.generate(**kwargs)
            _play_audio(audio, 24000)
            return
        except Exception:
            pass

    # Try Kokoro next (small, fast, good quality, no cloning needed)
    pipeline = _load_kokoro()
    if pipeline is not None:
        try:
            generator = pipeline(
                cleaned,
                voice=settings.kokoro_voice,
                speed=settings.kokoro_speed,
            )
            for _gs, _ps, audio in generator:
                _play_audio(audio, 24000)
            return
        except Exception:
            pass

    # Fall back to pyttsx3
    engine = _load_pyttsx3()
    if engine is not None:
        try:
            engine.say(cleaned)
            engine.runAndWait()
            return
        except Exception:
            pass

    raise RuntimeError(
        "No TTS engine available. Install omnivoice, kokoro, or pyttsx3: "
        "pip install -r requirements-voice.txt"
    )
