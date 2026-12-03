import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)


class TasksDialog(QDialog):
    def __init__(self, runner, parent=None) -> None:
        super().__init__(parent)
        self.runner = runner
        self.setWindowTitle("Background tasks")
        self.resize(720, 420)

        layout = QVBoxLayout(self)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["ID", "Status", "Task", "Updated"])
        self.table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents
        )
        self.table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.ResizeToContents
        )
        self.table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.Stretch
        )
        self.table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.ResizeMode.ResizeToContents
        )
        self.table.verticalHeader().setVisible(False)
        layout.addWidget(self.table, 1)

        note = QLabel(
            "One background task runs at a time. Tasks left running after a "
            "crash are marked interrupted on the next start; interrupted, "
            "paused, or budget-stopped tasks can be resumed. A task fails "
            "after 3 interruptions. If the model is unavailable, the task "
            "pauses and retries every 5 minutes."
        )
        note.setWordWrap(True)
        layout.addWidget(note)

        buttons = QHBoxLayout()
        refresh_button = QPushButton("Refresh")
        refresh_button.clicked.connect(self.refresh)
        self.cancel_button = QPushButton("Cancel selected")
        self.cancel_button.clicked.connect(self.cancel_selected)
        self.result_button = QPushButton("Show result")
        self.result_button.clicked.connect(self.show_result)
        self.resume_button = QPushButton("Resume selected")
        self.resume_button.clicked.connect(self.resume_selected)
        close_button = QPushButton("Close")
        close_button.clicked.connect(self.accept)
        buttons.addWidget(refresh_button)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.result_button)
        buttons.addWidget(self.resume_button)
        buttons.addStretch(1)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)

        self.refresh()

    def refresh(self) -> None:
        tasks = self.runner.memory.list_tasks(50)
        self.table.setRowCount(len(tasks))
        for row, task in enumerate(tasks):
            id_item = QTableWidgetItem(str(task["id"]))
            status_item = QTableWidgetItem(str(task["status"]))
            name_item = QTableWidgetItem(str(task["name"]))
            name_item.setToolTip(str(task["name"]))
            updated_item = QTableWidgetItem(str(task["updated_at"]))
            for column, item in enumerate(
                (id_item, status_item, name_item, updated_item)
            ):
                item.setTextAlignment(
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
                )
                self.table.setItem(row, column, item)

    def _selected_task(self) -> dict | None:
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Tasks", "Select a task first.")
            return None
        item = self.table.item(row, 0)
        if item is None:
            return None
        task = self.runner.memory.get_task(int(item.text()))
        if task is None:
            QMessageBox.information(self, "Tasks", "That task no longer exists.")
        return task

    def cancel_selected(self) -> None:
        task = self._selected_task()
        if task is None:
            return
        if task["status"] != "running" or self.runner.current_id != int(task["id"]):
            QMessageBox.information(
                self, "Tasks", "Only the currently running task can be cancelled."
            )
            return
        if self.runner.cancel():
            QMessageBox.information(self, "Tasks", "Cancellation requested.")
        self.refresh()

    def show_result(self) -> None:
        task = self._selected_task()
        if task is None:
            return
        try:
            checkpoint = json.loads(task.get("checkpoint") or "{}")
        except json.JSONDecodeError:
            checkpoint = {}
        answer = str(checkpoint.get("answer") or "No result yet.")
        QMessageBox.information(self, f"Task #{task['id']}", answer)

    def resume_selected(self) -> None:
        task = self._selected_task()
        if task is None:
            return
        if task["status"] not in {"interrupted", "budget", "paused"}:
            QMessageBox.information(
                self,
                "Tasks",
                "Only interrupted, paused, or budget-stopped tasks can be resumed.",
            )
            return
        try:
            self.runner.resume(int(task["id"]))
        except (RuntimeError, ValueError) as exc:
            QMessageBox.warning(self, "Tasks", str(exc))
        self.refresh()
