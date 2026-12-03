from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from tools.registry import Permission, ResultStatus, Tool, ToolResult

try:
    import psutil
except ImportError:  # pragma: no cover - dependency check is covered by startup
    psutil = None

SELF_ROOT = Path(__file__).resolve().parent.parent
WM_CLOSE = 0x0010
SW_RESTORE = 9

APP_ALIASES = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "paint": "mspaint.exe",
    "mspaint": "mspaint.exe",
    "explorer": "explorer.exe",
    "file explorer": "explorer.exe",
    "edge": "msedge.exe",
    "chrome": "chrome.exe",
}
COMMON_EXECUTABLES = {
    "msedge.exe": (
        Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"),
        Path("C:/Program Files/Microsoft/Edge/Application/msedge.exe"),
    ),
    "chrome.exe": (
        Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
        Path("C:/Program Files (x86)/Google/Chrome/Application/chrome.exe"),
    ),
}


@dataclass(frozen=True)
class ProcessInfo:
    pid: int
    name: str
    exe: str = ""
    cmdline: tuple[str, ...] = ()


@dataclass(frozen=True)
class WindowInfo:
    hwnd: int
    pid: int
    title: str


def list_processes() -> list[ProcessInfo]:
    if psutil is None:
        raise RuntimeError("psutil is not installed")
    result: list[ProcessInfo] = []
    for process in psutil.process_iter(["pid", "name", "exe", "cmdline"]):
        try:
            info = process.info
            pid = int(info.get("pid") or 0)
            if pid <= 0:
                continue
            result.append(
                ProcessInfo(
                    pid=pid,
                    name=str(info.get("name") or ""),
                    exe=str(info.get("exe") or ""),
                    cmdline=tuple(str(item) for item in (info.get("cmdline") or [])),
                )
            )
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return result


def list_windows() -> list[WindowInfo]:
    if os.name != "nt":
        return []
    user32 = ctypes.windll.user32
    windows: list[WindowInfo] = []
    callback_type = ctypes.WINFUNCTYPE(
        ctypes.c_bool,
        ctypes.c_void_p,
        ctypes.c_void_p,
    )

    def visit(hwnd, _lparam) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        title = buffer.value.strip()
        if not title:
            return True
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        windows.append(WindowInfo(int(hwnd), int(pid.value), title))
        return True

    user32.EnumWindows(callback_type(visit), 0)
    return windows


def focus_window(hwnd: int) -> bool:
    if os.name != "nt":
        return False
    user32 = ctypes.windll.user32
    user32.ShowWindow(hwnd, SW_RESTORE)
    user32.BringWindowToTop(hwnd)
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.15)
    return int(user32.GetForegroundWindow() or 0) == int(hwnd)


def close_window(hwnd: int) -> None:
    if os.name != "nt":
        raise RuntimeError("window control is only supported on Windows")
    ctypes.windll.user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)


def self_check_reasons(
    info: ProcessInfo,
    own_pid: int,
    own_exe: str,
    ancestor_pids: set[int],
) -> list[str]:
    reasons: list[str] = []
    if info.pid == own_pid or info.pid in ancestor_pids:
        reasons.append("same process tree")

    own_root = str(SELF_ROOT).lower()
    joined = " ".join(info.cmdline).lower()
    if "main.py" in joined and own_root in joined:
        reasons.append("02 entrypoint")

    if info.exe and own_exe:
        try:
            target = os.path.normcase(os.path.realpath(info.exe))
            own = os.path.normcase(os.path.realpath(own_exe))
        except OSError:
            target, own = info.exe.lower(), own_exe.lower()
        if target == own:
            reasons.append("own executable file")
    return reasons


def _ancestor_pids() -> set[int]:
    if psutil is None:
        return set()
    result: set[int] = set()
    try:
        process = psutil.Process(os.getpid())
        while True:
            parent = process.parent()
            if parent is None or parent.pid in result:
                break
            result.add(parent.pid)
            process = parent
    except (psutil.Error, OSError):
        pass
    return result


def _normalize_name(value: str) -> str:
    cleaned = value.strip().lower()
    return cleaned[:-4] if cleaned.endswith(".exe") else cleaned


def _resolve_executable(name: str) -> str:
    cleaned = name.strip()
    if not cleaned or any(char in cleaned for char in '\\/:*?"<>|'):
        raise ValueError("app name must be a plain executable name")
    candidate = APP_ALIASES.get(cleaned.lower(), cleaned)
    if "." not in candidate:
        candidate += ".exe"
    found = shutil.which(candidate)
    if found:
        return str(Path(found).resolve())
    for path in COMMON_EXECUTABLES.get(candidate.lower(), ()):
        if path.is_file():
            return str(path.resolve())
    raise FileNotFoundError(f"Could not find an installed app named {name!r}")


class DesktopController:
    def __init__(
        self,
        processes: Callable[[], list[ProcessInfo]] = list_processes,
        windows: Callable[[], list[WindowInfo]] = list_windows,
        focus: Callable[[int], bool] = focus_window,
        close: Callable[[int], None] = close_window,
        launcher: Callable[[list[str]], object] = subprocess.Popen,
        sleeper: Callable[[float], None] = time.sleep,
        wait_seconds: float = 2.0,
    ) -> None:
        self.processes = processes
        self.windows = windows
        self.focus = focus
        self.close = close
        self.launcher = launcher
        self.sleeper = sleeper
        self.wait_seconds = wait_seconds

    def _target_processes(self, name: str) -> list[ProcessInfo]:
        cleaned = name.strip().lower()
        target = _normalize_name(APP_ALIASES.get(cleaned, cleaned))
        processes = self.processes()
        matches = {
            info.pid: info
            for info in processes
            if _normalize_name(info.name) == target
        }
        if len(target) >= 3:
            for window in self.windows():
                if target not in window.title.lower():
                    continue
                for info in processes:
                    if info.pid == window.pid:
                        matches[info.pid] = info
                        break
        return list(matches.values())

    def _self_reasons(self, targets: list[ProcessInfo]) -> list[str]:
        own_pid = os.getpid()
        own_exe = str(Path(sys.executable).resolve())
        ancestors = _ancestor_pids()
        reasons: list[str] = []
        for target in targets:
            reasons.extend(
                self_check_reasons(target, own_pid, own_exe, ancestors)
            )
        return sorted(set(reasons))

    def _windows_for(self, targets: list[ProcessInfo]) -> list[WindowInfo]:
        pids = {target.pid for target in targets}
        return [window for window in self.windows() if window.pid in pids]

    def open_app(self, name: str) -> ToolResult:
        if os.name != "nt":
            raise RuntimeError("app control is only supported on Windows")
        running = self._target_processes(name)
        if running:
            windows = self._windows_for(running)
            if not windows:
                return ToolResult(
                    ResultStatus.UNVERIFIED,
                    f"{name} is already running, but it has no visible window to focus.",
                )
            if self.focus(windows[0].hwnd):
                return ToolResult(
                    ResultStatus.DONE,
                    f"{windows[0].title} is in front.",
                )
            return ToolResult(
                ResultStatus.UNVERIFIED,
                f"{name} is running, but Windows refused to bring it to the front.",
            )

        executable = _resolve_executable(name)
        own_exe = str(Path(sys.executable).resolve())
        if os.path.normcase(os.path.realpath(executable)) == os.path.normcase(
            os.path.realpath(own_exe)
        ):
            raise ValueError("Refusing to start another copy of 02 itself.")
        self.launcher([executable])
        self.sleeper(0.8)
        started = self._target_processes(name)
        windows = self._windows_for(started)
        if windows and self.focus(windows[0].hwnd):
            return ToolResult(
                ResultStatus.DONE,
                f"Opened {name} and brought {windows[0].title} to the front.",
            )
        if started:
            return ToolResult(
                ResultStatus.STARTED,
                f"Windows started {name}; no visible window was confirmed yet.",
            )
        return ToolResult(
            ResultStatus.UNVERIFIED,
            f"Asked Windows to start {name}; the running app was not confirmed.",
        )

    def close_app(self, name: str) -> ToolResult:
        if os.name != "nt":
            raise RuntimeError("app control is only supported on Windows")
        targets = self._target_processes(name)
        if not targets:
            return ToolResult(ResultStatus.FAILED, f"{name} is not running.")
        reasons = self._self_reasons(targets)
        if reasons:
            raise ValueError(
                f"Refusing to close {name}; it is 02 itself ({', '.join(reasons)})."
            )
        windows = self._windows_for(targets)
        if not windows:
            return ToolResult(
                ResultStatus.FAILED,
                f"{name} is running but has no visible window; refusing to force-close it.",
            )
        for window in windows:
            self.close(window.hwnd)
        self.sleeper(self.wait_seconds)
        remaining = self._target_processes(name)
        if not remaining:
            return ToolResult(
                ResultStatus.DONE,
                f"Asked {name} to close normally, and it exited.",
            )
        return ToolResult(
            ResultStatus.UNVERIFIED,
            f"Asked {name} to close normally, but it is still running; it may be asking to save.",
        )

    def close_confirmation(self, name: str) -> str:
        targets = self._target_processes(name)
        if not targets:
            raise ValueError(f"{name} is not running.")
        reasons = self._self_reasons(targets)
        if reasons:
            raise ValueError(
                f"Refusing to close {name}; it is 02 itself ({', '.join(reasons)})."
            )
        windows = self._windows_for(targets)
        if not windows:
            raise ValueError(
                f"{name} is running but has no visible window to close politely."
            )
        titles = ", ".join(window.title for window in windows[:3])
        return (
            f"Ask {name} to close normally? It will receive a normal window-close "
            f"message, not a force-kill.\nWindows: {titles}"
        )

    def list_open_apps(self) -> str:
        processes = {info.pid: info for info in self.processes()}
        rows = []
        for window in self.windows()[:50]:
            info = processes.get(window.pid)
            process_name = info.name if info is not None else "unknown"
            rows.append(f"- {process_name}: {window.title}")
        if not rows:
            return "No titled windows are open."
        return "Open windows:\n" + "\n".join(rows)


def desktop_tools(controller: DesktopController | None = None) -> list[Tool]:
    controller = controller or DesktopController()

    def open_app(app_name: str) -> ToolResult:
        return controller.open_app(app_name)

    def close_app(app_name: str) -> ToolResult:
        return controller.close_app(app_name)

    def list_open_apps() -> str:
        return controller.list_open_apps()

    return [
        Tool(
            name="open_app",
            description=(
                "Open a Windows app by executable name. If it is already running, "
                "bring its window to the front instead of starting a second copy."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "app_name": {
                        "type": "string",
                        "description": "Plain app name, such as notepad or calculator.",
                    }
                },
                "required": ["app_name"],
            },
            permission=Permission.CONFIRM,
            func=open_app,
            confirmation=lambda arguments: (
                f"Open {arguments.get('app_name', 'the app')}? If it is already "
                "running, 02 will focus its window instead."
            ),
        ),
        Tool(
            name="close_app",
            description=(
                "Ask a running Windows app to close normally. It never force-kills, "
                "and it refuses to close 02 itself."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "app_name": {
                        "type": "string",
                        "description": "Plain app name, such as notepad.",
                    }
                },
                "required": ["app_name"],
            },
            permission=Permission.CONFIRM,
            func=close_app,
            timeout=15.0,
            confirmation=lambda arguments: controller.close_confirmation(
                str(arguments.get("app_name", ""))
            ),
        ),
        Tool(
            name="list_open_apps",
            description="List visible titled windows and their process names.",
            parameters={"type": "object", "properties": {}},
            permission=Permission.SAFE,
            func=list_open_apps,
        ),
    ]
