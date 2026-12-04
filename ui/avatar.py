from __future__ import annotations

import html
import math
import os
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, QPoint, QSettings, QSize, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPaintEvent, QPixmap, QRadialGradient
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget

from brain.avatar import AvatarController
from config import settings

ASSET_DIR = Path(__file__).resolve().parent.parent / "assets" / "avatar"

SIZE = 220
BOB_AMPLITUDE = 4


class _AvatarSignal(QObject):
    """Marshals avatar state changes onto the GUI thread."""

    state_changed = Signal(str, str)

    def __init__(self) -> None:
        super().__init__()


class AvatarWindow(QWidget):
    """Frameless, always-on-top anime-style companion window.

    Loads transparent PNG assets from ``assets/avatar/<state>.png``. When an
    asset is missing it falls back to a clearly labeled placeholder panel so
    the window and tests still work without image files.
    """

    def __init__(self, controller: AvatarController, parent=None) -> None:
        super().__init__(parent)
        self.controller = controller
        self.theme = QColor(settings.theme_color)
        self.reduce_motion = settings.reduce_motion
        self._size = SIZE
        self._drag_offset: QPoint | None = None
        self._dragged = False
        self._bob = 0.0

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedSize(self._size, self._size)
        self.setAccessibleName(f"{settings.assistant_name} avatar")
        self.setToolTip(f"{settings.assistant_name} - avatar")

        self.image_label = QLabel(self)
        self.image_label.setFixedSize(self._size - 24, self._size - 24)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.move(12, 12)

        self.activity_label = QLabel(self)
        self.activity_label.setFixedSize(self._size - 20, 26)
        self.activity_label.move(10, self._size - 30)
        self.activity_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.activity_label.setStyleSheet(
            "color: #e8d4e4; font-size: 10pt; font-weight: 600; "
            "background: rgba(10, 18, 30, 170); border-radius: 8px; "
            "padding: 2px 6px;"
        )
        self.activity_label.hide()

        self.close_button = QPushButton("×", self)
        self.close_button.setFixedSize(22, 22)
        self.close_button.move(self._size - 30, 8)
        self.close_button.setStyleSheet(
            "QPushButton { color: #ffe4e4; background: rgba(120, 10, 20, 150); "
            "border: 1px solid #ffe4e4; border-radius: 11px; font-weight: bold; }"
            "QPushButton:hover { background: rgba(200, 20, 40, 190); }"
        )
        self.close_button.setToolTip("Close avatar")
        self.close_button.clicked.connect(self.hide)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addStretch(1)

        self._signal = _AvatarSignal()
        self._signal.state_changed.connect(self._on_state_changed)
        controller.add_listener(self._signal.state_changed.emit)

        self._restore_position()
        self._apply_state(self.controller.current_state, self.controller.current_detail)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        if not self.reduce_motion:
            self.timer.start(50)

    # ------------------------------------------------------------------
    # asset loading
    # ------------------------------------------------------------------
    def _asset_path(self, state: str) -> Path:
        return ASSET_DIR / f"{state}.png"

    def _load_pixmap(self, state: str):
        path = self._asset_path(state)
        if not path.exists():
            return None
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            return None
        return pixmap

    def _placeholder_pixmap(self, state: str) -> QPixmap:
        size = self._size - 24
        pixmap = QPixmap(size, size)
        pixmap.fill(QColor(0, 0, 0, 0))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        accent = QColor(self.theme)
        accent.setAlpha(230)
        body = QRadialGradient(pixmap.rect().center(), size // 2)
        body.setColorAt(0.0, QColor(255, 20, 110, 220))
        body.setColorAt(1.0, QColor(120, 10, 20, 220))
        painter.setPen(QPen(QColor(255, 20, 110, 200), 3))
        painter.setBrush(body)
        painter.drawRoundedRect(4, 4, size - 8, size - 8, 14, 14)
        painter.setPen(QPen(QColor(255, 240, 245), 2))
        painter.drawText(
            pixmap.rect().adjusted(8, 8, -8, -8),
            Qt.AlignmentFlag.AlignCenter,
            f"AVATAR\n{html.escape(state)}\n(no asset)",
        )
        painter.end()
        return pixmap

    # ------------------------------------------------------------------
    # state handling
    # ------------------------------------------------------------------
    def _on_state_changed(self, state: str, detail: str) -> None:
        # Runs on the GUI thread via the queued signal connection.
        self._apply_state(state, detail)

    def _apply_state(self, state: str, detail: str) -> None:
        animation = self.controller.animation_for(state)
        pixmap = self._load_pixmap(state)
        if pixmap is None:
            pixmap = self._placeholder_pixmap(state)
        pixmap = pixmap.scaled(
            self._size - 24,
            self._size - 24,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.image_label.setPixmap(pixmap)
        self.image_label.setToolTip(
            f"{settings.assistant_name} — {state}: {animation.get('description', '')}"
        )
        self.setToolTip(
            f"{settings.assistant_name} — {state}: {detail or animation.get('description', '')}"
        )
        if detail:
            self.activity_label.setText(f"{state}: {detail}")
            self.activity_label.show()
        else:
            self.activity_label.setText(state)
            self.activity_label.show()
        self.update()

    # ------------------------------------------------------------------
    # animation tick (subtle bob)
    # ------------------------------------------------------------------
    def _tick(self) -> None:
        if self.reduce_motion:
            return
        self._bob = (self._bob + 0.08) % (math.pi * 2)
        self.move(self.x(), int(self.y() + math.sin(self._bob) * 0))  # no vertical shift by default
        # Bob is expressed in paint via translate instead of moving the window
        # (moving the window every frame is jarring on some DPI settings).
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.reduce_motion:
            bob = math.sin(self._bob) * BOB_AMPLITUDE
        else:
            bob = 0.0
        painter.translate(0, bob)

        center = self.rect().center()
        radius = self._size / 2 - 10
        glow_color = QColor(self.theme)
        glow_color.setAlpha(70)
        glow = QRadialGradient(center, radius)
        glow.setColorAt(0.0, glow_color)
        glow_inner = QColor(glow_color)
        glow_inner.setAlpha(30)
        glow.setColorAt(0.7, glow_inner)
        glow_outer = QColor(glow_color)
        glow_outer.setAlpha(0)
        glow.setColorAt(1.0, glow_outer)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(center, int(radius), int(radius))

        # Soft body ring
        body_radius = radius - 16
        body = QRadialGradient(center, body_radius)
        body.setColorAt(0.0, QColor(255, 20, 110, 40))
        body.setColorAt(1.0, QColor(120, 10, 20, 40))
        painter.setBrush(body)
        painter.setPen(QPen(QColor(self.theme), 2))
        painter.drawEllipse(center, int(body_radius), int(body_radius))

    # ------------------------------------------------------------------
    # window dragging + saved position
    # ------------------------------------------------------------------
    def _restore_position(self) -> None:
        store = QSettings(settings.assistant_name, f"{settings.assistant_name}/avatar")
        x = store.value("avatar/x")
        y = store.value("avatar/y")
        if x is not None and y is not None:
            try:
                self.move(int(x), int(y))
                return
            except (TypeError, ValueError):
                pass
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.right() - self._size - 40, screen.bottom() - self._size - 80)

    def _save_position(self) -> None:
        store = QSettings(settings.assistant_name, f"{settings.assistant_name}/avatar")
        store.setValue("avatar/x", self.x())
        store.setValue("avatar/y", self.y())

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._dragged = False
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is None:
            return
        if event.buttons() & Qt.MouseButton.LeftButton:
            new_pos = event.globalPosition().toPoint() - self._drag_offset
            if (new_pos - self.pos()).manhattanLength() > 3:
                self._dragged = True
            self.move(new_pos)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self._drag_offset is None:
            return
        self._drag_offset = None
        if self._dragged:
            self._save_position()
        else:
            self.toggle_chat()
        event.accept()

    def toggle_chat(self) -> None:
        parent = self.parentWidget()
        if parent is not None and hasattr(parent, "toggle_visibility"):
            parent.toggle_visibility()
        else:
            self.hide()

    def toggle(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()

    def closeEvent(self, event) -> None:
        event.ignore()
        self.hide()

    def set_state(self, state: str, detail: str = "") -> None:
        """Public entry point used by the chat window on the UI thread."""
        self.controller.set_state(state, detail)
