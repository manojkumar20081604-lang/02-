import math

from PySide6.QtCore import QPoint, QSettings, QTimer, Qt
from PySide6.QtGui import QAction, QColor, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from config import settings
from ui.window import ChatWindow


class PetWindow(QWidget):
    SIZE = 180

    def __init__(self, chat: ChatWindow) -> None:
        super().__init__()
        self.chat = chat
        self.phase = 0.0
        self.state = "idle"
        self.theme = QColor(settings.theme_color)
        self.reduce_motion = settings.reduce_motion
        self._drag_offset: QPoint | None = None
        self._dragged = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setAccessibleName(f"{settings.assistant_name} avatar")
        self.setToolTip(f"{settings.assistant_name} - click to chat, drag to move")

        self._restore_position()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        if not self.reduce_motion:
            self.timer.start(50)



    def _state_color(self) -> QColor:
        colors = {
            "idle": self.theme,
            "listening": QColor("#6fcf97"),
            "thinking": QColor("#f2c94c"),
            "speaking": QColor("#ff7bcb"),
        }
        return QColor(colors.get(self.state, self.theme))

    def set_state(self, state: str) -> None:
        if state not in {"idle", "listening", "thinking", "speaking"}:
            state = "idle"
        self.state = state
        self.setToolTip(
            f"{settings.assistant_name} - {state}; click to chat, drag to move"
        )
        self.update()

    def _restore_position(self) -> None:
        settings_store = QSettings(settings.assistant_name, settings.assistant_name)
        x = settings_store.value("pet/x")
        y = settings_store.value("pet/y")
        if x is not None and y is not None:
            try:
                self.move(int(x), int(y))
                return
            except (TypeError, ValueError):
                pass

        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.right() - self.SIZE - 40, screen.bottom() - self.SIZE - 80)

    def _tick(self) -> None:
        if self.reduce_motion:
            return
        self.phase = (self.phase + 0.08) % (math.pi * 2)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        accent = self._state_color()
        bob = 0 if self.reduce_motion else math.sin(self.phase) * 4
        painter.translate(0, bob)

        center = self.rect().center()
        radius = self.SIZE / 2 - 10

        glow_color = QColor(accent)
        glow_color.setAlpha(90)
        glow_inner = QColor(accent)
        glow_inner.setAlpha(40)
        glow_outer = QColor(accent)
        glow_outer.setAlpha(0)
        glow = QRadialGradient(center, radius)
        glow.setColorAt(0.0, glow_color)
        glow.setColorAt(0.7, glow_inner)
        glow.setColorAt(1.0, glow_outer)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(center, int(radius), int(radius))

        body_radius = radius - 22
        body = QRadialGradient(center, body_radius)
        body.setColorAt(0.0, QColor(24, 42, 66, 245))
        body.setColorAt(1.0, QColor(10, 18, 30, 245))
        painter.setBrush(body)
        painter.setPen(QPen(accent, 2))
        painter.drawEllipse(center, int(body_radius), int(body_radius))

        eye_dx = body_radius * 0.36
        eye_y = center.y() - body_radius * 0.12
        blinking = (
            not self.reduce_motion and math.sin(self.phase * 0.5) > 0.97
        )
        eye_height = 3 if blinking else (16 if self.state == "listening" else 13)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(210, 235, 255))
        for sign in (-1, 1):
            eye_center = QPoint(int(center.x() + sign * eye_dx), int(eye_y))
            painter.drawEllipse(eye_center, 9, eye_height)

        painter.setPen(QPen(QColor(120, 190, 255, 220), 3))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self.state == "speaking":
            painter.setBrush(accent)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(
                QPoint(int(center.x()), int(center.y() + 26)), 12, 7
            )
        elif self.state == "thinking":
            painter.setBrush(accent)
            painter.setPen(Qt.PenStyle.NoPen)
            for offset in (-12, 0, 12):
                painter.drawEllipse(
                    QPoint(int(center.x() + offset), int(center.y() + 26)),
                    3,
                    3,
                )
        else:
            painter.drawArc(
                int(center.x() - 22),
                int(center.y() + 8),
                44,
                30,
                200 * 16,
                140 * 16,
            )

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
            settings_store = QSettings(settings.assistant_name, settings.assistant_name)
            settings_store.setValue("pet/x", self.x())
            settings_store.setValue("pet/y", self.y())
        else:
            self.toggle_chat()
        event.accept()

    def toggle_chat(self) -> None:
        if self.chat.isVisible():
            self.chat.hide()
        else:
            self.chat.show()
            self.chat.raise_()
            self.chat.activateWindow()

    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)

        toggle = QAction("Hide chat" if self.chat.isVisible() else "Open chat", self)
        toggle.triggered.connect(self.toggle_chat)
        menu.addAction(toggle)

        center = QAction("Command center", self)
        center.triggered.connect(self.chat.open_hud)
        menu.addAction(center)

        clipboard = QAction("Clipboard helper", self)
        clipboard.triggered.connect(self.chat.open_clipboard)
        menu.addAction(clipboard)

        menu.addSeparator()

        quit_action = QAction(f"Quit {settings.assistant_name}", self)
        quit_action.triggered.connect(QApplication.instance().quit)
        menu.addAction(quit_action)

        menu.exec(event.globalPos())
