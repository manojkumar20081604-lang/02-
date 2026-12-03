from __future__ import annotations

import subprocess
from contextlib import contextmanager
from typing import Any, Iterator

from tools.registry import Permission, ResultStatus, Tool, ToolResult


def _percent(value: float) -> int:
    return max(0, min(100, round(value * 100)))


def _target(level: int | None, change: int | None, current: int) -> int:
    if level is not None and change is not None:
        raise ValueError("give either a level or a change, not both")
    if level is None and change is None:
        raise ValueError("missing level or change")
    if level is not None:
        if not 0 <= level <= 100:
            raise ValueError("level must be between 0 and 100")
        return level
    if not -100 <= int(change) <= 100:
        raise ValueError("change must be between -100 and 100")
    return max(0, min(100, current + int(change)))


@contextmanager
def _com_apartment() -> Iterator[None]:
    try:
        import comtypes
    except ImportError:
        yield
        return
    comtypes.CoInitialize()
    try:
        yield
    finally:
        comtypes.CoUninitialize()


def _volume_endpoint():
    try:
        from pycaw.pycaw import AudioUtilities
    except ImportError as exc:
        raise RuntimeError("pycaw is not installed; volume control is unavailable") from exc
    return AudioUtilities.GetSpeakers().EndpointVolume


def _brightness_state() -> tuple[int, Any]:
    try:
        import win32com.client
    except ImportError as exc:
        raise RuntimeError(
            "pywin32 is not installed; brightness control is unavailable"
        ) from exc
    client = win32com.client.GetObject("winmgmts:root/wmi")
    current_items = list(
        client.ExecQuery("SELECT CurrentBrightness FROM WmiMonitorBrightness")
    )
    method_items = list(
        client.ExecQuery(
            "SELECT * FROM WmiMonitorBrightnessMethods"
        )
    )
    if not current_items or not method_items:
        raise RuntimeError(
            "This display does not expose brightness control through Windows."
        )
    return int(current_items[0].CurrentBrightness), method_items[0]


def get_volume() -> str:
    with _com_apartment():
        endpoint = _volume_endpoint()
        level = _percent(endpoint.GetMasterVolumeLevelScalar())
        muted = bool(endpoint.GetMute())
    return f"Volume: {level}%" + (" (muted)" if muted else "")


def set_volume(level: int | None = None, change: int | None = None) -> ToolResult:
    if level is None and change is None:
        return ToolResult(
            ResultStatus.ASK,
            "What volume level do you want? Give a percentage, or an amount to change it.",
        )
    with _com_apartment():
        endpoint = _volume_endpoint()
        current = _percent(endpoint.GetMasterVolumeLevelScalar())
        target = _target(level, change, current)
        endpoint.SetMasterVolumeLevelScalar(target / 100.0, None)
        actual = _percent(endpoint.GetMasterVolumeLevelScalar())
    if change is not None:
        return ToolResult(
            ResultStatus.DONE,
            f"Volume changed by {int(change):+d} to {actual}%.",
        )
    return ToolResult(ResultStatus.DONE, f"Volume set to {actual}%.")


def get_brightness() -> str:
    with _com_apartment():
        current, _methods = _brightness_state()
    return f"Brightness: {current}%"


def _set_brightness(methods: Any, target: int) -> None:
    try:
        methods.WmiSetBrightness(0, target)
        return
    except Exception as native_error:
        native_detail = str(native_error)
    script = (
        "$m = Get-CimInstance -Namespace root/WMI "
        "-ClassName WmiMonitorBrightnessMethods; "
        "Invoke-CimMethod -InputObject $m -MethodName WmiSetBrightness "
        f"-Arguments @{{Timeout=0; Brightness={target}}} | Out-Null"
    )
    try:
        completed = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                script,
            ],
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(
            f"Windows refused the brightness change: {exc}"
        ) from exc
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout).strip()
        raise RuntimeError(
            "Windows refused the brightness change: "
            + (detail or native_detail or f"exit {completed.returncode}")
        )


def set_brightness(level: int | None = None, change: int | None = None) -> ToolResult:
    if level is None and change is None:
        return ToolResult(
            ResultStatus.ASK,
            "What brightness level do you want? Give a percentage, or an amount to change it.",
        )
    with _com_apartment():
        current, methods = _brightness_state()
        target = _target(level, change, current)
        _set_brightness(methods, target)
        actual, _ = _brightness_state()
    if change is not None:
        return ToolResult(
            ResultStatus.DONE,
            f"Brightness changed by {int(change):+d} to {actual}%.",
        )
    return ToolResult(ResultStatus.DONE, f"Brightness set to {actual}%.")


def media_tools() -> list[Tool]:
    return [
        Tool(
            name="get_volume",
            description="Read the current Windows master volume and mute state.",
            parameters={"type": "object", "properties": {}},
            permission=Permission.SAFE,
            func=get_volume,
        ),
        Tool(
            name="set_volume",
            description=(
                "Set the Windows master volume to a stated level, or change it by an "
                "amount. If neither is given, ask the user instead of guessing."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "level": {
                        "type": "integer",
                        "description": "Exact level from 0 to 100.",
                    },
                    "change": {
                        "type": "integer",
                        "description": "Amount to add or subtract, from -100 to 100.",
                    },
                },
            },
            permission=Permission.SAFE,
            func=set_volume,
        ),
        Tool(
            name="get_brightness",
            description="Read the current display brightness.",
            parameters={"type": "object", "properties": {}},
            permission=Permission.SAFE,
            func=get_brightness,
        ),
        Tool(
            name="set_brightness",
            description=(
                "Set display brightness to a stated level, or change it by an amount. "
                "If neither is given, ask the user instead of guessing."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "level": {
                        "type": "integer",
                        "description": "Exact level from 0 to 100.",
                    },
                    "change": {
                        "type": "integer",
                        "description": "Amount to add or subtract, from -100 to 100.",
                    },
                },
            },
            permission=Permission.SAFE,
            func=set_brightness,
        ),
    ]
