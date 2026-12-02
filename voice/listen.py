import json
import re
import time
from collections import deque
from typing import Any

from config import settings

SAMPLE_RATE = 16000
CHUNK_MS = 30
CHUNK_SIZE = int(SAMPLE_RATE * CHUNK_MS / 1000)
PRE_ROLL_CHUNKS = 10
SILENCE_SECONDS = 1.0
MIN_SPEECH_SECONDS = 0.25
MAX_SECONDS = 15.0
DEFAULT_THRESHOLD = 0.015

_model: Any = None
_logging_ready = False


def _get_model() -> Any:
    global _model, _logging_ready
    if _model is None:
        try:
            from vosk import Model, SetLogLevel
        except ImportError as exc:
            raise RuntimeError(
                "vosk is not installed. Run: pip install -r requirements-voice.txt"
            ) from exc

        if not _logging_ready:
            SetLogLevel(-1)
            _logging_ready = True

        if not settings.vosk_model_dir.is_dir():
            raise RuntimeError(
                f"Vosk model not found at {settings.vosk_model_dir}. "
                "Run: python -m voice.setup"
            )

        _model = Model(str(settings.vosk_model_dir))
    return _model


def _record_utterance(
    threshold: float = DEFAULT_THRESHOLD,
    wait_timeout: float | None = None,
) -> Any:
    try:
        import numpy as np
        import sounddevice as sd
    except ImportError as exc:
        raise RuntimeError(
            "Voice input needs numpy and sounddevice. "
            "Run: pip install -r requirements-voice.txt"
        ) from exc

    frames: list[Any] = []
    pre_roll: deque[Any] = deque(maxlen=PRE_ROLL_CHUNKS)
    speaking = False
    silence_chunks = 0
    started_at = time.monotonic()
    speech_started_at: float | None = None

    try:
        with sd.RawInputStream(
            samplerate=SAMPLE_RATE,
            blocksize=CHUNK_SIZE,
            dtype="int16",
            channels=1,
            device=settings.mic_device,
        ) as stream:
            while True:
                data, _ = stream.read(CHUNK_SIZE)
                chunk = np.frombuffer(data, dtype=np.int16).copy()
                rms = float(np.sqrt(np.mean(chunk.astype(np.float32) ** 2))) / 32768.0
                now = time.monotonic()

                if not speaking:
                    pre_roll.append(chunk)
                    if rms >= threshold:
                        speaking = True
                        speech_started_at = now
                        frames.extend(pre_roll)
                        pre_roll.clear()
                        silence_chunks = 0
                    elif wait_timeout is not None and now - started_at >= wait_timeout:
                        return np.zeros(0, dtype=np.int16)
                else:
                    frames.append(chunk)
                    if rms >= threshold:
                        silence_chunks = 0
                    else:
                        silence_chunks += 1
                        if silence_chunks * CHUNK_MS / 1000 >= SILENCE_SECONDS:
                            break

                    if (
                        speech_started_at is not None
                        and now - speech_started_at >= MAX_SECONDS
                    ):
                        break
    except Exception as exc:
        raise RuntimeError(f"Microphone input failed: {exc}") from exc

    if not frames:
        return np.zeros(0, dtype=np.int16)

    audio = np.concatenate(frames)
    if len(audio) < SAMPLE_RATE * MIN_SPEECH_SECONDS:
        return np.zeros(0, dtype=np.int16)
    return audio


def _transcribe(audio: Any) -> str:
    if audio is None or len(audio) == 0:
        return ""

    from vosk import KaldiRecognizer

    recognizer = KaldiRecognizer(_get_model(), SAMPLE_RATE)
    recognizer.AcceptWaveform(audio.tobytes())
    result = json.loads(recognizer.FinalResult())
    return str(result.get("text", "")).strip()


def _normalize(text: str) -> str:
    cleaned = (text or "").lower()
    cleaned = re.sub(r"[^a-z0-9\s]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _wake_patterns(wake_word: str) -> list[str]:
    normalized = _normalize(wake_word)
    patterns = {normalized, f"hey {normalized}", f"okay {normalized}"}

    if normalized in {"02", "2", "zero two"}:
        patterns.update(
            {
                "02",
                "0 2",
                "zero two",
                "zero 2",
                "zero to",
                "zero too",
                "zero do",
                "zero due",
                "zero2",
                "oh two",
                "oh 2",
                "oh do",
                "o two",
                "o 2",
                "o do",
                "o2",
            }
        )

    return sorted((pattern for pattern in patterns if pattern), key=len, reverse=True)


def extract_command(transcript: str, wake_word: str | None = None) -> str | None:
    text = _normalize(transcript)
    if not text:
        return None

    patterns = _wake_patterns(wake_word or settings.wake_word)
    for pattern in patterns:
        if text == pattern:
            return ""
        if text.startswith(f"{pattern} "):
            return text[len(pattern) + 1 :].strip()
        if text.endswith(f" {pattern}"):
            return ""
        marker = f" {pattern} "
        index = text.find(marker)
        if index != -1:
            return text[index + len(marker) :].strip()

    return None


def listen(wake_word: str | None = None, require_wake: bool | None = None) -> str:
    wake = wake_word or settings.wake_word
    required = settings.wake_required if require_wake is None else require_wake

    while True:
        audio = _record_utterance()
        if len(audio) == 0:
            continue

        transcript = _transcribe(audio)
        if not required:
            return transcript

        command = extract_command(transcript, wake)
        if command is None:
            continue
        if command:
            return command

        follow_up = _record_utterance()
        return _transcribe(follow_up)
