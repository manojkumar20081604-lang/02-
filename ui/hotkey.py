from __future__ import annotations

from dataclasses import dataclass

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

MODIFIERS = {
    "alt": MOD_ALT,
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
    "windows": MOD_WIN,
    "meta": MOD_WIN,
}

KEYS = {
    "backspace": 0x08,
    "tab": 0x09,
    "enter": 0x0D,
    "return": 0x0D,
    "escape": 0x1B,
    "esc": 0x1B,
    "space": 0x20,
    "pageup": 0x21,
    "pagedown": 0x22,
    "end": 0x23,
    "home": 0x24,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "insert": 0x2D,
    "delete": 0x2E,
}


@dataclass(frozen=True)
class Hotkey:
    modifiers: int
    virtual_key: int


def _key_code(name: str) -> int:
    if name in KEYS:
        return KEYS[name]
    if len(name) == 1 and (name.isalpha() or name.isdigit()):
        return ord(name.upper())
    if name.startswith("f") and name[1:].isdigit():
        number = int(name[1:])
        if 1 <= number <= 24:
            return 0x70 + number - 1
    raise ValueError(f"Unsupported hotkey key: {name}")


def parse_hotkey(sequence: str) -> Hotkey:
    parts = [part.lower() for part in sequence.replace("+", " ").split() if part]
    if not parts:
        raise ValueError("Hotkey cannot be empty")
    modifiers = 0
    key: int | None = None
    for part in parts:
        if part in MODIFIERS:
            modifiers |= MODIFIERS[part]
            continue
        if key is not None:
            raise ValueError("Use one key plus optional modifiers")
        key = _key_code(part)
    if key is None:
        raise ValueError("Hotkey needs a key")
    if modifiers == 0:
        raise ValueError("Hotkey needs at least one modifier")
    return Hotkey(modifiers=modifiers, virtual_key=key)
