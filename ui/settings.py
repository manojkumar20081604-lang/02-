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

from config import ENV_PATH, settings, update_env_file, valid_hex_color
from routines.quiet_hours import parse_hhmm
from ui.autostart import disable_auto_start, enable_auto_start, is_auto_start_enabled
from ui.hotkey import parse_hotkey
from undo.journal import UndoJournal


def _path_label(value: str) -> QLabel:
    label = QLabel(value)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    label.setWordWrap(True)
    return label


class SettingsDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{settings.assistant_name} settings")
        self.resize(620, 720)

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
        self.quiet_hours_enabled = QCheckBox("Enable quiet hours")
        self.quiet_hours_enabled.setChecked(settings.quiet_hours_enabled)
        form.addRow("Quiet hours", self.quiet_hours_enabled)
        self.quiet_hours_start = QLineEdit(settings.quiet_hours_start)
        form.addRow("Quiet hours start (HH:MM)", self.quiet_hours_start)
        self.quiet_hours_end = QLineEdit(settings.quiet_hours_end)
        form.addRow("Quiet hours end (HH:MM)", self.quiet_hours_end)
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
        self.browser_allowed_sites = QLineEdit(
            ", ".join(settings.browser_allowed_sites)
        )
        form.addRow("Approved browser sites", self.browser_allowed_sites)
        self.browser_headless = QCheckBox("Run approved-site browser headless")
        self.browser_headless.setChecked(settings.browser_headless)
        form.addRow("Browser mode", self.browser_headless)
        self.browser_path = QLineEdit(settings.browser_path)
        form.addRow("Browser path (optional)", self.browser_path)
        self.auto_start = QCheckBox("Start 02 with Windows")
        self.auto_start.setChecked(settings.auto_start)
        form.addRow("Auto-start", self.auto_start)
        self.semantic_memory_enabled = QCheckBox("Enable semantic memory")
        self.semantic_memory_enabled.setChecked(settings.semantic_memory_enabled)
        form.addRow("Semantic memory", self.semantic_memory_enabled)
        self.phone_dashboard_enabled = QCheckBox("Enable phone dashboard")
        self.phone_dashboard_enabled.setChecked(settings.phone_dashboard_enabled)
        form.addRow("Phone dashboard", self.phone_dashboard_enabled)
        self.phone_dashboard_host = QLineEdit(settings.phone_dashboard_host)
        form.addRow("Phone dashboard host", self.phone_dashboard_host)
        self.phone_dashboard_port = QSpinBox()
        self.phone_dashboard_port.setRange(1, 65535)
        self.phone_dashboard_port.setValue(settings.phone_dashboard_port)
        form.addRow("Phone dashboard port", self.phone_dashboard_port)
        self.theme_color = QLineEdit(settings.theme_color)
        form.addRow("Accent color (hex)", self.theme_color)
        self.reduce_motion = QCheckBox("Reduce motion")
        self.reduce_motion.setChecked(settings.reduce_motion)
        form.addRow("Accessibility", self.reduce_motion)
        self.hud_hotkey = QLineEdit(settings.hud_hotkey)
        form.addRow("Show/hide hotkey", self.hud_hotkey)
        self.avatar_enabled = QCheckBox("Show avatar window")
        self.avatar_enabled.setChecked(settings.avatar_enabled)
        form.addRow("Avatar", self.avatar_enabled)
        self.avatar_hotkey = QLineEdit(settings.avatar_hotkey)
        form.addRow("Avatar hotkey", self.avatar_hotkey)

        form.addRow("Data folder", _path_label(str(settings.data_dir)))
        form.addRow("Workspace folder", _path_label(str(settings.workspace_dir)))
        form.addRow("Voice model", _path_label(str(settings.vosk_model_dir)))
        self.kokoro_enabled = QCheckBox("Enable Kokoro TTS")
        self.kokoro_enabled.setChecked(settings.kokoro_enabled)
        form.addRow("Kokoro TTS", self.kokoro_enabled)
        self.kokoro_voice = QLineEdit(settings.kokoro_voice)
        form.addRow("Kokoro voice", self.kokoro_voice)
        self.kokoro_lang = QLineEdit(settings.kokoro_lang_code)
        form.addRow("Kokoro language code", self.kokoro_lang)
        self.kokoro_speed = QLineEdit(settings.kokoro_speed)
        form.addRow("Kokoro speed", self.kokoro_speed)
        self.omnivoice_enabled = QCheckBox("Enable OmniVoice TTS")
        self.omnivoice_enabled.setChecked(settings.omnivoice_enabled)
        form.addRow("OmniVoice TTS", self.omnivoice_enabled)

        layout.addLayout(form)

        note = QLabel(
            "Changes are written to .env and apply after restart. "
            "Approved browser sites accept comma-separated domains and their "
            "subdomains. OBS password is not shown or changed here; edit .env "
            "directly for secrets."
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
        quiet_start = self.quiet_hours_start.text().strip()
        quiet_end = self.quiet_hours_end.text().strip()
        browser_allowed_sites = self.browser_allowed_sites.text().strip()
        browser_path = self.browser_path.text().strip()
        auto_start = self.auto_start.isChecked()
        semantic_memory_enabled = self.semantic_memory_enabled.isChecked()
        phone_dashboard_enabled = self.phone_dashboard_enabled.isChecked()
        phone_dashboard_host = self.phone_dashboard_host.text().strip()
        phone_dashboard_port = self.phone_dashboard_port.value()
        theme_color = self.theme_color.text().strip()
        hud_hotkey = self.hud_hotkey.text().strip()
        avatar_enabled = self.avatar_enabled.isChecked()
        avatar_hotkey = self.avatar_hotkey.text().strip()
        kokoro_enabled = self.kokoro_enabled.isChecked()
        kokoro_voice = self.kokoro_voice.text().strip()
        kokoro_lang = self.kokoro_lang.text().strip()
        kokoro_speed = self.kokoro_speed.text().strip()
        omnivoice_enabled = self.omnivoice_enabled.isChecked()

        if not all((model, host, owner, timezone, wake_word, obs_host)):
            QMessageBox.warning(
                self,
                "Settings",
                "Model, host, owner, timezone, wake word, and OBS host cannot be empty.",
            )
            return
        if not valid_hex_color(theme_color):
            QMessageBox.warning(
                self,
                "Settings",
                "Accent color must be a hex value such as #4da3ff.",
            )
            return
        try:
            parse_hotkey(hud_hotkey)
        except ValueError as exc:
            QMessageBox.warning(self, "Settings", f"Hotkey: {exc}")
            return
        try:
            parse_hotkey(avatar_hotkey)
        except ValueError as exc:
            QMessageBox.warning(self, "Settings", f"Avatar hotkey: {exc}")
            return
        try:
            parse_hhmm(quiet_start)
            parse_hhmm(quiet_end)
        except ValueError:
            QMessageBox.warning(
                self,
                "Settings",
                "Quiet hours must use HH:MM in 24-hour time.",
            )
            return

        before = ENV_PATH.read_bytes() if ENV_PATH.exists() else None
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
                "QUIET_HOURS_ENABLED": (
                    "true" if self.quiet_hours_enabled.isChecked() else "false"
                ),
                "QUIET_HOURS_START": quiet_start,
                "QUIET_HOURS_END": quiet_end,
                "WAKE_WORD": wake_word,
                "WAKE_REQUIRED": "true" if self.wake_required.isChecked() else "false",
                "OBS_HOST": obs_host,
                "OBS_PORT": str(self.obs_port.value()),
                "BROWSER_ALLOWED_SITES": browser_allowed_sites,
                "BROWSER_HEADLESS": (
                    "true" if self.browser_headless.isChecked() else "false"
                ),
                "BROWSER_PATH": browser_path,
                "AUTO_START": "true" if auto_start else "false",
                "SEMANTIC_MEMORY_ENABLED": "true" if semantic_memory_enabled else "false",
                "PHONE_DASHBOARD_ENABLED": "true" if phone_dashboard_enabled else "false",
                "PHONE_DASHBOARD_HOST": phone_dashboard_host,
                "PHONE_DASHBOARD_PORT": str(phone_dashboard_port),
                "THEME_COLOR": theme_color,
                "REDUCE_MOTION": (
                    "true" if self.reduce_motion.isChecked() else "false"
                ),
                "HUD_HOTKEY": hud_hotkey,
                "AVATAR_ENABLED": "true" if avatar_enabled else "false",
                "AVATAR_HOTKEY": avatar_hotkey,
                "KOKORO_ENABLED": "true" if kokoro_enabled else "false",
                "KOKORO_VOICE": kokoro_voice,
                "KOKORO_LANG_CODE": kokoro_lang,
                "KOKORO_SPEED": kokoro_speed,
                "OMNIVOICE_ENABLED": "true" if omnivoice_enabled else "false",
            },
        )
        try:
            if auto_start:
                enable_auto_start()
            else:
                disable_auto_start()
        except OSError as exc:
            QMessageBox.warning(
                self,
                "Auto-start",
                f"Could not update Windows auto-start: {exc}",
            )
        after = ENV_PATH.read_bytes()
        if after != before:
            journal = UndoJournal(settings.db_path)
            journal.init()
            journal.record(
                "settings",
                str(ENV_PATH),
                before=before if before is not None else b"",
            )
        QMessageBox.information(
            self,
            "Settings",
            "Saved. Restart 02 to apply the changes.",
        )
        self.accept()
