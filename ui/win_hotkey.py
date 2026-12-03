from __future__ import annotations

import ctypes
import ctypes.wintypes
import os

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal
from PySide6.QtWidgets import QApplication

from ui.hotkey import MOD_NOREPEAT, parse_hotkey

WM_HOTKEY = 0x0312


class _HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, hotkey_id: int, callback) -> None:
        super().__init__()
        self.hotkey_id = hotkey_id
        self.callback = callback

    def nativeEventFilter(self, event_type, message):
        if event_type not in (b"windows_generic_MSG", "windows_generic_MSG"):
            return False
        try:
            msg = ctypes.wintypes.MSG.from_address(int(message))
        except (TypeError, ValueError):
            return False
        if msg.message == WM_HOTKEY and int(msg.wParam) == self.hotkey_id:
            self.callback()
            return True
        return False


class GlobalHotkey(QObject):
    activated = Signal()

    def __init__(self, sequence: str, parent=None) -> None:
        super().__init__(parent)
        if os.name != "nt":
            raise RuntimeError("Global hotkeys are only supported on Windows")
        app = QApplication.instance()
        if app is None:
            raise RuntimeError("A QApplication must exist before registering a hotkey")
        parsed = parse_hotkey(sequence)
        self.sequence = sequence
        self.hotkey_id = (id(self) >> 4) & 0xFFFF
        self._registered = bool(
            ctypes.windll.user32.RegisterHotKey(
                None,
                self.hotkey_id,
                parsed.modifiers | MOD_NOREPEAT,
                parsed.virtual_key,
            )
        )
        if not self._registered:
            raise RuntimeError(
                f"Windows refused the global hotkey {sequence!r}; it may be in use"
            )
        self._filter = _HotkeyFilter(self.hotkey_id, self.activated.emit)
        app.installNativeEventFilter(self._filter)

    def close(self) -> None:
        if not self._registered:
            return
        self._registered = False
        ctypes.windll.user32.UnregisterHotKey(None, self.hotkey_id)
        app = QApplication.instance()
        if app is not None:
            app.removeNativeEventFilter(self._filter)
