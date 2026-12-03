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

from routines import schedule


class RoutinesDialog(QDialog):
    def __init__(self, memory, parent=None) -> None:
        super().__init__(parent)
        self.memory = memory
        self.setWindowTitle("Routines")
        self.resize(860, 420)

        layout = QVBoxLayout(self)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["ID", "Status", "Name", "Action", "Schedule", "Next run"]
        )
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        header = self.table.horizontalHeader()
        for column in (0, 1, 3):
            header.setSectionResizeMode(
                column, QHeaderView.ResizeMode.ResizeToContents
            )
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        layout.addWidget(self.table, 1)

        note = QLabel(
            "Reminders, instructions, and background tasks can run on a "
            "schedule, including after a period of inactivity. During quiet "
            "hours they run silently; reminders still appear in the activity "
            "panel. Missed routines are skipped after their grace window."
        )
        note.setWordWrap(True)
        layout.addWidget(note)

        buttons = QHBoxLayout()
        refresh_button = QPushButton("Refresh")
        refresh_button.clicked.connect(self.refresh)
        delete_button = QPushButton("Delete selected")
        delete_button.clicked.connect(self.delete_selected)
        close_button = QPushButton("Close")
        close_button.clicked.connect(self.accept)
        buttons.addWidget(refresh_button)
        buttons.addWidget(delete_button)
        buttons.addStretch(1)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)

        self.refresh()

    def refresh(self) -> None:
        routines = self.memory.list_routines(include_disabled=True, limit=100)
        self.table.setRowCount(len(routines))
        for row, routine in enumerate(routines):
            enabled = bool(int(routine["enabled"]))
            values = (
                str(routine["id"]),
                "enabled" if enabled else "disabled",
                str(routine["name"]),
                str(routine["action"]),
                schedule.describe(routine["schedule"], routine["when_value"]),
                schedule.display_utc(routine.get("next_run")),
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setTextAlignment(
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
                )
                if column == 2:
                    item.setToolTip(str(routine["payload"]))
                self.table.setItem(row, column, item)

    def delete_selected(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Routines", "Select a routine first.")
            return
        item = self.table.item(row, 0)
        if item is None:
            return
        routine_id = int(item.text())
        answer = QMessageBox.question(
            self,
            "Routines",
            f"Delete routine #{routine_id}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.memory.delete_routine(routine_id)
        self.refresh()
