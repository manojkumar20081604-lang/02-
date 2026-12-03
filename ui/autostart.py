from __future__ import annotations

import os
import sys
from pathlib import Path

from config import is_frozen

try:
    import winreg
except ImportError:  # pragma: no cover - non-Windows platforms
    winreg = None

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "02"


def _command() -> str:
    exe = sys.executable
    if is_frozen():
        return f'"{exe}" --ui'
    main = str(Path(__file__).resolve().parent.parent / "main.py")
    return f'"{exe}" "{main}" --ui'


def is_auto_start_enabled() -> bool:
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            value, _ = winreg.QueryValueEx(key, VALUE_NAME)
            return bool(value)
    except FileNotFoundError:
        return False
    except OSError:
        return False


def enable_auto_start() -> None:
    if winreg is None:
        raise RuntimeError("winreg is unavailable; Windows auto-start requires Windows")
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, _command())
    except OSError as exc:
        raise RuntimeError(f"Could not register 02 for Windows auto-start: {exc}") from exc


def disable_auto_start() -> None:
    if winreg is None:
        raise RuntimeError("winreg is unavailable; Windows auto-start requires Windows")
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, VALUE_NAME)
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise RuntimeError(f"Could not remove 02 from Windows auto-start: {exc}") from exc
