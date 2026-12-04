from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from config import settings


def make_icon(color: str | None = None) -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    accent = QColor(color or settings.theme_color)
    painter.setBrush(QColor(10, 18, 30, 245))
    painter.setPen(QPen(accent, 4))
    painter.drawEllipse(6, 6, 52, 52)
    painter.setBrush(QColor(225, 240, 255))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(20, 26, 8, 8)
    painter.drawEllipse(36, 26, 8, 8)
    painter.end()
    return QIcon(pixmap)


class AssistantTray(QSystemTrayIcon):
    def __init__(self, chat, pet=None, hud=None, parent=None) -> None:
        super().__init__(make_icon(), parent)
        self.chat = chat
        self.pet = pet
        self.hud = hud
        self.setToolTip(settings.assistant_name)
        self.setContextMenu(self._build_menu())
        self.activated.connect(self._activated)

    def _build_menu(self) -> QMenu:
        menu = QMenu()
        chat_action = QAction("Show / hide chat", self)
        chat_action.triggered.connect(self.chat.toggle_visibility)
        menu.addAction(chat_action)

        hud_action = QAction("Command center", self)
        hud_action.triggered.connect(self.chat.toggle_hud)
        menu.addAction(hud_action)

        clipboard_action = QAction("Clipboard helper", self)
        clipboard_action.triggered.connect(self.chat.open_clipboard)
        menu.addAction(clipboard_action)

        avatar_action = QAction("Show / hide avatar", self)
        avatar_action.triggered.connect(self.chat.toggle_avatar)
        menu.addAction(avatar_action)

        pet_action = QAction("Show / hide pet", self)
        pet_action.triggered.connect(self._toggle_pet)
        menu.addAction(pet_action)

        menu.addSeparator()
        hide_action = QAction("Hide all", self)
        hide_action.triggered.connect(self._hide_all)
        menu.addAction(hide_action)

        quit_action = QAction(f"Quit {settings.assistant_name}", self)
        quit_action.triggered.connect(QApplication.instance().quit)
        menu.addAction(quit_action)
        return menu

    def _toggle_pet(self) -> None:
        if self.pet is None:
            return
        if self.pet.isVisible():
            self.pet.hide()
        else:
            self.pet.show()
            self.pet.raise_()

    def _hide_all(self) -> None:
        self.chat.hide()
        if self.pet is not None:
            self.pet.hide()
        if self.chat.hud is not None:
            self.chat.hud.hide()
        if self.chat.avatar_window is not None:
            self.chat.avatar_window.hide()

    def _activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.chat.show_chat()
