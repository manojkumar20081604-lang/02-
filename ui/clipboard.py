from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from ui.text_actions import CLIPBOARD_ACTIONS, clipboard_prompt


class ClipboardDialog(QDialog):
    requested = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Clipboard helper")
        self.resize(620, 420)
        self.text = QApplication.clipboard().text().strip()

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Clipboard text"))
        self.preview = QTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setPlainText(self.text or "The clipboard is empty.")
        layout.addWidget(self.preview, 1)

        buttons = QHBoxLayout()
        for action in CLIPBOARD_ACTIONS:
            button = QPushButton(action)
            button.setEnabled(bool(self.text))
            button.setToolTip(f"{action} the copied text")
            button.clicked.connect(
                lambda _checked=False, name=action: self.choose(name)
            )
            buttons.addWidget(button)
        close_button = QPushButton("Close")
        close_button.clicked.connect(self.reject)
        buttons.addStretch(1)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)

    def choose(self, action: str) -> None:
        prompt = clipboard_prompt(action, self.text)
        self.requested.emit(prompt)
        self.accept()
