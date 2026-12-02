from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QSpinBox,
    QVBoxLayout,
)

from config import ENV_PATH, settings, update_env_file


def _path_label(value: str) -> QLabel:
    label = QLabel(value)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    label.setWordWrap(True)
    return label


class SettingsDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{settings.assistant_name} settings")
        self.resize(560, 520)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        form.addRow("Assistant name", _path_label(settings.assistant_name))
        self.model = QLineEdit(settings.model)
        form.addRow("Ollama model", self.model)
        self.ollama_host = QLineEdit(settings.ollama_host)
        form.addRow("Ollama host", self.ollama_host)
        self.owner = QLineEdit(settings.owner_name)
        form.addRow("Owner name", self.owner)
        self.timezone = QLineEdit(settings.timezone)
        form.addRow("Timezone", self.timezone)
        self.max_steps = QSpinBox()
        self.max_steps.setRange(1, 20)
        self.max_steps.setValue(settings.max_steps)
        form.addRow("Max agent steps", self.max_steps)
        self.planner_enabled = QCheckBox("Use the planner for multi-step requests")
        self.planner_enabled.setChecked(settings.planner_enabled)
        form.addRow("Planner", self.planner_enabled)
        self.max_plan_steps = QSpinBox()
        self.max_plan_steps.setRange(1, 10)
        self.max_plan_steps.setValue(settings.max_plan_steps)
        form.addRow("Max plan steps", self.max_plan_steps)
        self.max_step_attempts = QSpinBox()
        self.max_step_attempts.setRange(1, 5)
        self.max_step_attempts.setValue(settings.max_step_attempts)
        form.addRow("Step attempts", self.max_step_attempts)
        self.task_budget_minutes = QSpinBox()
        self.task_budget_minutes.setRange(1, 120)
        self.task_budget_minutes.setValue(settings.task_budget_minutes)
        form.addRow("Background task budget (min)", self.task_budget_minutes)
        self.wake_word = QLineEdit(settings.wake_word)
        form.addRow("Wake word", self.wake_word)
        self.wake_required = QCheckBox("Require the wake word")
        self.wake_required.setChecked(settings.wake_required)
        form.addRow("Wake behavior", self.wake_required)
        self.obs_host = QLineEdit(settings.obs_host)
        form.addRow("OBS host", self.obs_host)
        self.obs_port = QSpinBox()
        self.obs_port.setRange(1, 65535)
        self.obs_port.setValue(settings.obs_port)
        form.addRow("OBS port", self.obs_port)

        form.addRow("Data folder", _path_label(str(settings.data_dir)))
        form.addRow("Workspace folder", _path_label(str(settings.workspace_dir)))
        form.addRow("Voice model", _path_label(str(settings.vosk_model_dir)))

        layout.addLayout(form)

        note = QLabel(
            "Changes are written to .env and apply after restart. "
            "OBS password is not shown or changed here; edit .env directly for secrets."
        )
        note.setWordWrap(True)
        layout.addWidget(note)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def save(self) -> None:
        model = self.model.text().strip()
        host = self.ollama_host.text().strip()
        owner = self.owner.text().strip()
        timezone = self.timezone.text().strip()
        wake_word = self.wake_word.text().strip()
        obs_host = self.obs_host.text().strip()

        if not all((model, host, owner, timezone, wake_word, obs_host)):
            QMessageBox.warning(
                self,
                "Settings",
                "Model, host, owner, timezone, wake word, and OBS host cannot be empty.",
            )
            return

        update_env_file(
            ENV_PATH,
            {
                "OLLAMA_MODEL": model,
                "OLLAMA_URL": host,
                "OWNER_NAME": owner,
                "TIMEZONE": timezone,
                "MAX_STEPS": str(self.max_steps.value()),
                "PLANNER_ENABLED": "true" if self.planner_enabled.isChecked() else "false",
                "MAX_PLAN_STEPS": str(self.max_plan_steps.value()),
                "MAX_STEP_ATTEMPTS": str(self.max_step_attempts.value()),
                "TASK_BUDGET_MINUTES": str(self.task_budget_minutes.value()),
                "WAKE_WORD": wake_word,
                "WAKE_REQUIRED": "true" if self.wake_required.isChecked() else "false",
                "OBS_HOST": obs_host,
                "OBS_PORT": str(self.obs_port.value()),
            },
        )
        QMessageBox.information(
            self,
            "Settings",
            "Saved. Restart 02 to apply the changes.",
        )
        self.accept()
