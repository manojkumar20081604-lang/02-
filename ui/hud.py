from __future__ import annotations

import html
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from config import settings
from routines import schedule
from ui.metrics import sample_metrics


class HudWindow(QWidget):
    def __init__(self, chat) -> None:
        super().__init__()
        self.chat = chat
        self.theme = settings.theme_color
        self.setWindowTitle(f"{settings.assistant_name} command center")
        self.resize(1080, 680)
        self.setAccessibleName(f"{settings.assistant_name} command center")

        root = QVBoxLayout(self)
        header = QHBoxLayout()
        title = QLabel(f"{settings.assistant_name} / command center")
        title.setStyleSheet(
            f"font-size: 18pt; font-weight: 600; color: {self.theme};"
        )
        header.addWidget(title)
        self.state_label = QLabel("idle")
        self.state_label.setStyleSheet("color: #9aa7b8; font-weight: 600;")
        header.addWidget(self.state_label)
        header.addStretch(1)

        clipboard_button = QPushButton("Clipboard")
        clipboard_button.clicked.connect(self.chat.open_clipboard)
        tasks_button = QPushButton("Tasks")
        tasks_button.clicked.connect(self.chat.open_tasks)
        routines_button = QPushButton("Routines")
        routines_button.clicked.connect(self.chat.open_routines)
        hide_button = QPushButton("Hide")
        hide_button.clicked.connect(self.hide)
        for button in (
            clipboard_button,
            tasks_button,
            routines_button,
            hide_button,
        ):
            header.addWidget(button)
        root.addLayout(header)

        body = QHBoxLayout()
        metrics = QVBoxLayout()
        metrics.addWidget(QLabel("System"))
        self.cpu_bar = self._make_bar("CPU")
        self.memory_bar = self._make_bar("RAM")
        self.gpu_bar = self._make_bar("GPU")
        metrics.addWidget(self.cpu_bar)
        metrics.addWidget(self.memory_bar)
        metrics.addWidget(self.gpu_bar)
        self.memory_note = QLabel("Memory: -")
        self.gpu_note = QLabel("GPU memory: -")
        for note in (self.memory_note, self.gpu_note):
            note.setWordWrap(True)
            metrics.addWidget(note)
        self.metrics_note = QLabel("")
        self.metrics_note.setWordWrap(True)
        metrics.addWidget(self.metrics_note)
        metrics.addStretch(1)
        metrics_widget = QWidget()
        metrics_widget.setLayout(metrics)
        metrics_widget.setFixedWidth(240)
        body.addWidget(metrics_widget)

        transcript_panel = QVBoxLayout()
        transcript_panel.addWidget(QLabel("Transcript"))
        self.transcript = QTextEdit()
        self.transcript.setReadOnly(True)
        self.transcript.setPlaceholderText(
            "Conversation and tool activity appear here."
        )
        self.transcript.setStyleSheet(
            "font-family: Consolas, 'Courier New', monospace; font-size: 9pt;"
        )
        self.transcript.document().setMaximumBlockCount(1200)
        transcript_panel.addWidget(self.transcript, 1)
        body.addLayout(transcript_panel, 3)

        self.tabs = QTabWidget()
        self.tasks_table = self._make_table(
            ["ID", "Status", "Task", "Updated"], [0, 1]
        )
        self.routines_table = self._make_table(
            ["ID", "Name", "Action", "Schedule", "Next run"], [0, 1, 2, 3, 4]
        )
        self.tabs.addTab(self.tasks_table, "Tasks")
        self.tabs.addTab(self.routines_table, "Routines")
        self.tabs.setFixedWidth(370)
        body.addWidget(self.tabs)

        root.addLayout(body, 1)

        self._load_history()
        self.chat.transcript_event.connect(self.append_transcript)
        self.chat.assistant_state.connect(self.set_state)
        self.chat.events.event.connect(self.on_activity)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(2000)
        self.refresh()

    def _make_bar(self, label: str) -> QProgressBar:
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(0)
        bar.setFormat(f"{label}: -")
        bar.setFixedHeight(22)
        bar.setStyleSheet(
            "QProgressBar { border: 1px solid #34445a; border-radius: 4px; "
            "text-align: center; color: #dce6f2; background: #101a28; }"
            f"QProgressBar::chunk {{ background-color: {self.theme}; }}"
        )
        return bar

    def _make_table(self, headers: list[str], compact: list[int]) -> QTableWidget:
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        header = table.horizontalHeader()
        for column in compact:
            header.setSectionResizeMode(
                column, QHeaderView.ResizeMode.ResizeToContents
            )
        header.setStretchLastSection(True)
        table.verticalHeader().setVisible(False)
        return table

    def _load_history(self) -> None:
        for message in self.chat.agent.memory.get_history(self.chat.session, 20):
            label = (
                "You"
                if message["role"] == "user"
                else settings.assistant_name
            )
            self.append_transcript(label, message["content"])

    def append_transcript(self, label: str, text: str) -> None:
        safe_label = html.escape(label)
        safe_text = html.escape(text).replace("\n", "<br>")
        self.transcript.append(
            f'<span style="color:{self.theme}"><b>{safe_label}</b></span>'
            f"<br>{safe_text}<br>"
        )
        scrollbar = self.transcript.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def on_activity(self, event: Any) -> None:
        if not isinstance(event, dict):
            return
        kind = event.get("type")
        name = str(event.get("name", "tool"))
        if kind == "tool_start":
            self.append_transcript("tool", f"-> {name}")
        elif kind == "tool_result":
            self.append_transcript(
                "result",
                f"{name}: {event.get('status', 'done')} - "
                f"{str(event.get('result', ''))[:240]}",
            )
        elif kind == "cancelled":
            self.append_transcript("result", "Stopped by user.")

    def set_state(self, state: str) -> None:
        colors = {
            "idle": "#9aa7b8",
            "listening": "#6fcf97",
            "thinking": "#f2c94c",
            "speaking": self.theme,
        }
        self.state_label.setText(state)
        self.state_label.setStyleSheet(
            f"color: {colors.get(state, '#9aa7b8')}; font-weight: 600;"
        )

    def refresh(self) -> None:
        try:
            metrics = sample_metrics()
        except Exception as exc:
            self.metrics_note.setText(str(exc))
        else:
            self.metrics_note.setText("")
            self.cpu_bar.setValue(metrics.cpu)
            self.cpu_bar.setFormat(f"CPU: {metrics.cpu}%")
            self.memory_bar.setValue(metrics.memory)
            self.memory_bar.setFormat(f"RAM: {metrics.memory}%")
            self.memory_note.setText(
                f"Memory: {metrics.memory_used_gb:.1f} / "
                f"{metrics.memory_total_gb:.1f} GB"
            )
            gpu = metrics.gpu
            if gpu is None or gpu.utilization is None:
                self.gpu_bar.setRange(0, 1)
                self.gpu_bar.setValue(0)
                self.gpu_bar.setFormat("GPU: unavailable")
                self.gpu_note.setText("GPU memory: unavailable")
            else:
                self.gpu_bar.setRange(0, 100)
                self.gpu_bar.setValue(gpu.utilization)
                self.gpu_bar.setFormat(f"GPU: {gpu.utilization}%")
                self.gpu_note.setText(
                    f"{gpu.name}\nVRAM: {gpu.memory_used_mb} / "
                    f"{gpu.memory_total_mb} MB"
                )
        self.refresh_lists()

    def refresh_lists(self) -> None:
        tasks = self.chat.agent.memory.list_tasks(50)
        self.tasks_table.setRowCount(len(tasks))
        for row, task in enumerate(tasks):
            values = (
                str(task["id"]),
                str(task["status"]),
                str(task["name"]),
                str(task["updated_at"]),
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                self.tasks_table.setItem(row, column, item)

        routines = self.chat.agent.memory.list_routines(
            include_disabled=True, limit=100
        )
        self.routines_table.setRowCount(len(routines))
        for row, routine in enumerate(routines):
            values = (
                str(routine["id"]),
                str(routine["name"]),
                str(routine["action"]),
                schedule.describe(
                    routine["schedule"], routine["when_value"]
                ),
                schedule.display_utc(routine.get("next_run")),
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                self.routines_table.setItem(row, column, item)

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
