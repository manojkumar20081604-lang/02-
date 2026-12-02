import platform
import subprocess
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from config import settings
from tools.registry import Permission, ResultStatus, Tool, ToolResult


def get_current_time() -> str:
    try:
        now = datetime.now(ZoneInfo(settings.timezone))
    except Exception:
        now = datetime.now()
    return now.strftime("%A, %d %B %Y, %I:%M:%S %p (%Z)")


def open_notepad() -> ToolResult:
    if platform.system() != "Windows":
        raise RuntimeError("open_notepad is only supported on Windows")
    subprocess.Popen(["notepad.exe"])
    time.sleep(0.6)
    output = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq notepad.exe"],
        capture_output=True,
        text=True,
    ).stdout.lower()
    if "notepad.exe" in output:
        return ToolResult(ResultStatus.DONE, "Notepad is running.")
    return ToolResult(ResultStatus.STARTED, "Asked Windows to open Notepad; not confirmed.")


def take_screenshot() -> ToolResult:
    try:
        import pyautogui
    except ImportError as exc:
        raise RuntimeError("pyautogui is not installed") from exc

    settings.screenshot_dir.mkdir(parents=True, exist_ok=True)
    filename = settings.screenshot_dir / f"screenshot-{datetime.now():%Y%m%d-%H%M%S}.png"
    image = pyautogui.screenshot()
    image.save(filename)
    if not filename.is_file():
        return ToolResult(ResultStatus.FAILED, "Screenshot file was not created.")
    return ToolResult(ResultStatus.DONE, f"Screenshot saved to {filename}.")


def system_tools() -> list[Tool]:
    return [
        Tool(
            name="get_current_time",
            description="Get the current local date and time.",
            parameters={"type": "object", "properties": {}},
            permission=Permission.SAFE,
            func=get_current_time,
        ),
        Tool(
            name="open_notepad",
            description="Open Notepad on Windows.",
            parameters={"type": "object", "properties": {}},
            permission=Permission.SAFE,
            func=open_notepad,
        ),
        Tool(
            name="take_screenshot",
            description="Take a screenshot of the screen and save it in the data folder.",
            parameters={"type": "object", "properties": {}},
            permission=Permission.CONFIRM,
            func=take_screenshot,
        ),
    ]
