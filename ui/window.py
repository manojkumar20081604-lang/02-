import html
import threading
import time
from typing import Any

from PySide6.QtCore import QObject, QThread, QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from brain.avatar import AvatarController
from config import settings
from routines.engine import RoutineScheduler
from tasks.runner import TaskRunner
from tasks.tools import task_tools
from ui.avatar import AvatarWindow
from ui.emergency import EmergencyStopManager
from ui.routines import RoutinesDialog
from ui.settings import SettingsDialog
from ui.tasks import TasksDialog


class ConfirmationBridge(QObject):
    requested = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._event = threading.Event()
        self._answer = False

    def __call__(self, prompt: str) -> bool:
        self._answer = False
        self._event.clear()
        self.requested.emit(prompt)
        if not self._event.wait(timeout=120):
            return False
        return self._answer

    def respond(self, approved: bool) -> None:
        self._answer = approved
        self._event.set()


class ActivityBridge(QObject):
    event = Signal(object)


class AgentWorker(QThread):
    reply_ready = Signal(str)
    failed = Signal(str)

    def __init__(self, agent, text: str, session: str, events: ActivityBridge) -> None:
        super().__init__()
        self.agent = agent
        self.text = text
        self.session = session
        self.events = events
        self.cancel_event = threading.Event()

    def run(self) -> None:
        try:
            reply = self.agent.run(
                self.text,
                self.session,
                event_callback=self.events.event.emit,
                cancel_event=self.cancel_event,
            )
            self.reply_ready.emit(reply)
        except Exception as exc:
            self.failed.emit(str(exc))

    def stop(self) -> None:
        self.cancel_event.set()


class MemoryDialog(QDialog):
    def __init__(self, memory, parent=None) -> None:
        super().__init__(parent)
        self.memory = memory
        self.setWindowTitle(f"{settings.assistant_name} memory")
        self.resize(560, 460)

        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()

        facts_tab = QWidget()
        facts_layout = QVBoxLayout(facts_tab)
        self.fact_count = QLabel()
        facts_layout.addWidget(self.fact_count)
        self.facts = QListWidget()
        facts_layout.addWidget(self.facts, 1)
        self.tabs.addTab(facts_tab, "Facts")

        notes_tab = QWidget()
        notes_layout = QVBoxLayout(notes_tab)
        self.note_count = QLabel()
        notes_layout.addWidget(self.note_count)
        self.notes = QListWidget()
        notes_layout.addWidget(self.notes, 1)
        self.tabs.addTab(notes_tab, "Notes")

        layout.addWidget(self.tabs, 1)

        buttons = QHBoxLayout()
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.clicked.connect(self.refresh)
        self.forget_button = QPushButton("Forget selected fact")
        self.forget_button.clicked.connect(self.forget_selected)
        close_button = QPushButton("Close")
        close_button.clicked.connect(self.accept)
        buttons.addWidget(self.refresh_button)
        buttons.addWidget(self.forget_button)
        buttons.addStretch(1)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)

        self.refresh()

    def refresh(self) -> None:
        self.facts.clear()
        for fact in self.memory.list_facts(200):
            item = QListWidgetItem(f"{fact['key']}: {fact['value']}")
            item.setData(Qt.ItemDataRole.UserRole, fact["key"])
            item.setToolTip(f"updated {fact['updated_at']}")
            self.facts.addItem(item)
        self.fact_count.setText(f"{self.facts.count()} stored fact(s)")

        self.notes.clear()
        for note in self.memory.list_notes(50):
            item = QListWidgetItem(f"[{note['created_at']}] {note['content']}")
            item.setToolTip(note["content"])
            self.notes.addItem(item)
        self.note_count.setText(f"{self.notes.count()} note(s)")

    def forget_selected(self) -> None:
        item = self.facts.currentItem()
        if item is None:
            QMessageBox.information(self, "Memory", "Select a fact first.")
            return

        key = item.data(Qt.ItemDataRole.UserRole)
        answer = QMessageBox.question(
            self,
            "Forget fact",
            f"Forget '{key}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.memory.forget_fact(key)
            self.refresh()


class VoiceWorker(QThread):
    heard = Signal(str)
    failed = Signal(str)

    def run(self) -> None:
        try:
            from voice.listen import (
                _record_utterance,
                _transcribe,
                extract_command,
            )

            audio = _record_utterance(wait_timeout=8)
            if len(audio) == 0:
                self.failed.emit("No speech was heard.")
                return
            transcript = _transcribe(audio)
            if not transcript:
                self.failed.emit("Speech was not recognized.")
                return
            if settings.wake_required:
                command = extract_command(transcript)
                if command is None:
                    self.failed.emit("Wake word was not heard.")
                    return
                if not command:
                    self.failed.emit("Wake word heard; say the command.")
                    return
                transcript = command
            self.heard.emit(transcript)
        except Exception as exc:
            self.failed.emit(str(exc))


class ChatWindow(QWidget):
    transcript_event = Signal(str, str)
    assistant_state = Signal(str)

    def __init__(
        self, agent, session: str = "ui", auto_resume: bool = False
    ) -> None:
        super().__init__()
        self.agent = agent
        self.session = session
        self.auto_resume = auto_resume
        self.worker: AgentWorker | None = None
        self.voice_worker: VoiceWorker | None = None
        self.hud = None
        self._state = "idle"
        self.emergency = EmergencyStopManager()
        self.avatar = AvatarController()
        self.avatar_window: AvatarWindow | None = None
        self.setAccessibleName(f"{settings.assistant_name} chat")

        self.bridge = ConfirmationBridge()
        self.bridge.requested.connect(self.ask_permission)
        self.agent.registry.confirmer = self.bridge

        self.events = ActivityBridge()
        self.events.event.connect(self.on_activity)

        self.task_events = ActivityBridge()
        self.task_events.event.connect(self.on_task_event)
        self.tasks = TaskRunner(
            self.agent.memory,
            self.agent.registry,
            on_event=lambda task_id, event: self.task_events.event.emit((task_id, event)),
        )
        for tool in task_tools(self.tasks):
            self.agent.registry.register(tool)

        self.routine_events = ActivityBridge()
        self.routine_events.event.connect(self.on_routine_event)
        self.routines = RoutineScheduler(
            self.agent.memory,
            on_event=self._emit_routine_event,
        )

        self.setWindowTitle(f"{settings.assistant_name} - Chat")
        self.resize(900, 680)

        layout = QVBoxLayout(self)
        body = QHBoxLayout()

        left = QVBoxLayout()
        self.chat = QTextEdit()
        self.chat.setReadOnly(True)
        left.addWidget(self.chat, 1)

        row = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText(f"Ask {settings.assistant_name}...")
        self.input.returnPressed.connect(self.send)
        self.send_button = QPushButton("Send")
        self.send_button.clicked.connect(self.send)
        self.background_button = QPushButton("Background")
        self.background_button.clicked.connect(self.start_background)
        self.stop_button = QPushButton("Stop")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop)
        self.listen_button = QPushButton("Listen")
        self.listen_button.setToolTip("Listen for one spoken request")
        self.listen_button.clicked.connect(self.start_listening)
        self.clipboard_button = QPushButton("Clipboard")
        self.clipboard_button.clicked.connect(self.open_clipboard)
        self.memory_button = QPushButton("Memory")
        self.memory_button.clicked.connect(self.open_memory)
        self.settings_button = QPushButton("Settings")
        self.settings_button.clicked.connect(self.open_settings)
        row.addWidget(self.input, 1)
        row.addWidget(self.send_button)
        row.addWidget(self.background_button)
        row.addWidget(self.stop_button)
        row.addWidget(self.listen_button)
        row.addWidget(self.clipboard_button)
        row.addWidget(self.memory_button)
        row.addWidget(self.settings_button)
        left.addLayout(row)

        body.addLayout(left, 3)

        right = QVBoxLayout()
        right.addWidget(QLabel("Activity"))
        self.activity = QTextEdit()
        self.activity.setReadOnly(True)
        self.activity.setPlaceholderText("Tool calls and results appear here.")
        self.activity.setStyleSheet(
            "font-family: Consolas, 'Courier New', monospace; font-size: 9pt;"
        )
        self.activity.document().setMaximumBlockCount(500)
        right.addWidget(self.activity, 1)
        body.addLayout(right, 2)

        layout.addLayout(body, 1)

        self.status = QLabel("Ready")
        status_row = QHBoxLayout()
        status_row.addWidget(self.status)
        status_row.addStretch(1)
        self.hud_button = QPushButton("Command center")
        self.hud_button.clicked.connect(self.open_hud)
        status_row.addWidget(self.hud_button)
        self.tasks_button = QPushButton("Tasks")
        self.tasks_button.clicked.connect(self.open_tasks)
        status_row.addWidget(self.tasks_button)
        self.routines_button = QPushButton("Routines")
        self.routines_button.clicked.connect(self.open_routines)
        status_row.addWidget(self.routines_button)
        layout.addLayout(status_row)

        for message in self.agent.memory.get_history(self.session, 20):
            label = "You" if message["role"] == "user" else settings.assistant_name
            self.append(label, message["content"])

    def ask_permission(self, prompt: str) -> None:
        answer = QMessageBox.question(
            self,
            f"{settings.assistant_name} needs permission",
            prompt,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        self.bridge.respond(answer == QMessageBox.StandardButton.Yes)

    def append(self, label: str, text: str) -> None:
        safe = html.escape(text).replace("\n", "<br>")
        self.chat.append(f"<b>{html.escape(label)}</b><br>{safe}<br>")
        self.transcript_event.emit(label, text)
        scrollbar = self.chat.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def set_assistant_state(self, state: str) -> None:
        if state not in {"idle", "listening", "thinking", "speaking"}:
            state = "idle"
        self._state = state
        self.assistant_state.emit(state)

    def append_activity(self, text: str, color: str = "#9aa7b8") -> None:
        safe = html.escape(text).replace("\n", "<br>")
        self.activity.append(f'<span style="color:{color}">{safe}</span>')
        scrollbar = self.activity.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def on_activity(self, event: Any) -> None:
        if not isinstance(event, dict):
            return

        kind = event.get("type")
        name = str(event.get("name", "?"))
        stamp = time.strftime("%H:%M:%S")

        if kind == "plan":
            steps = event.get("steps", [])
            label = "fallback plan" if event.get("fallback") else "plan"
            self.append_activity(f"[{stamp}] {label}: {len(steps)} step(s)", "#c9d1d9")
            for number, step in enumerate(steps, 1):
                self.append_activity(f"  {number}. {step}", "#c9d1d9")
            self.avatar.set_thinking(detail="planning")
        elif kind == "step_start":
            index = int(event.get("index", 0)) + 1
            total = event.get("total", "?")
            goal = str(event.get("goal", ""))
            self.append_activity(f"[{stamp}] step {index}/{total}: {goal}", "#4da3ff")
            self.avatar.set_working(detail=goal[:60])
        elif kind == "step_retry":
            index = int(event.get("index", 0)) + 1
            attempt = event.get("attempt", "?")
            reason = str(event.get("reason", ""))
            if len(reason) > 240:
                reason = f"{reason[:240]}..."
            self.append_activity(
                f"   retry step {index} as attempt {attempt}: {reason}",
                "#f2c94c",
            )
            self.avatar.set_thinking(detail=f"retry {attempt}: {reason[:40]}")
        elif kind == "step_result":
            index = int(event.get("index", 0)) + 1
            status = str(event.get("status", "done"))
            observation = str(event.get("observation", ""))
            if len(observation) > 300:
                observation = f"{observation[:300]}..."
            colors = {
                "done": "#6fcf97",
                "unverified": "#f2c94c",
                "budget": "#f2c94c",
                "failed": "#eb5757",
                "cancelled": "#eb5757",
            }
            self.append_activity(
                f"   step {index} {status}: {observation}",
                colors.get(status, "#9aa7b8"),
            )
            if status == "done":
                self.avatar.set_working(detail=str(event.get("goal", ""))[:60])
            elif status in ("unverified", "failed"):
                self.avatar.set_error(detail=f"{name}: {observation[:40]}")
                QTimer.singleShot(1500, self._avatar_clear_error)
            elif status == "ask":
                self.avatar.set_confirming(detail=name)
            elif status == "cancelled":
                self.avatar.set_cancelled()
                QTimer.singleShot(1500, self._avatar_idle_if_cancelled)
        elif kind == "tool_start":
            arguments = str(event.get("arguments", {}))
            if len(arguments) > 240:
                arguments = f"{arguments[:240]}..."
            self.append_activity(f"[{stamp}] -> {name} {arguments}", "#4da3ff")
            self.avatar.set_working(detail=name)
        elif kind == "tool_result":
            status = str(event.get("status", "done"))
            result = str(event.get("result", ""))
            if len(result) > 300:
                result = f"{result[:300]}..."
            colors = {
                "done": "#6fcf97",
                "started": "#6fcf97",
                "unverified": "#f2c94c",
                "ask": "#f2c94c",
                "failed": "#eb5757",
            }
            self.append_activity(
                f"   {status}: {result}",
                colors.get(status, "#9aa7b8"),
            )
            if status == "done":
                self.avatar.set_working(detail=name)
            elif status in ("unverified", "failed"):
                self.avatar.set_error(detail=f"{name}: {result[:40]}")
                QTimer.singleShot(1500, self._avatar_clear_error)
            elif status == "ask":
                self.avatar.set_confirming(detail=name)
            elif status == "cancelled":
                self.avatar.set_cancelled()
                QTimer.singleShot(1500, self._avatar_idle_if_cancelled)
        elif kind == "tool_skip":
            self.append_activity(f"   repeat skipped: {name}", "#9aa7b8")
            self.avatar.set_working(detail=name)
        elif kind == "cancelled":
            self.append_activity("   stopped by user", "#eb5757")
            self.avatar.set_cancelled()
            QTimer.singleShot(1500, self._avatar_idle_if_cancelled)

    def _emit_routine_event(self, event: dict) -> None:
        self.routine_events.event.emit(event)

    def on_routine_event(self, event: Any) -> None:
        if not isinstance(event, dict):
            return
        kind = event.get("type")
        stamp = time.strftime("%H:%M:%S")
        name = str(event.get("name", "routine"))
        if kind == "routine_skipped":
            self.append_activity(
                f"[{stamp}] routine '{name}' skipped: {event.get('reason', '')}",
                "#f2c94c",
            )
            self.avatar.set_idle()
            return
        if kind == "routine_error":
            self.append_activity(
                f"[{stamp}] routine scheduler error: {event.get('message', '')}",
                "#eb5757",
            )
            self.avatar.set_error(detail=str(event.get("message", ""))[:60])
            QTimer.singleShot(1500, self._avatar_clear_error)
            return
        if kind != "routine":
            return

        action = str(event.get("action", "reminder"))
        payload = str(event.get("payload", ""))
        quiet = bool(event.get("quiet"))
        suffix = " (quiet hours)" if quiet else ""
        self.append_activity(
            f"[{stamp}] routine '{name}' fired: {action}{suffix}",
            "#6fcf97",
        )
        self.avatar.set_working(detail=f"routine: {action[:40]}")
        QTimer.singleShot(1000, self._avatar_idle_if_working)
        if action == "reminder":
            self.append(settings.assistant_name, f"Reminder: {payload}")
            return
        self._start_background_text(payload)

    def on_task_event(self, payload: Any) -> None:
        if not isinstance(payload, tuple) or len(payload) != 2:
            return
        task_id, event = payload
        if not isinstance(event, dict):
            return

        kind = event.get("type")
        stamp = time.strftime("%H:%M:%S")

        if kind == "task_finished":
            status = str(event.get("status", "done"))
            answer = str(event.get("answer", ""))
            if len(answer) > 600:
                answer = f"{answer[:600]}..."
            colors = {
                "done": "#6fcf97",
                "unverified": "#f2c94c",
                "budget": "#f2c94c",
                "failed": "#eb5757",
                "cancelled": "#eb5757",
            }
            self.append_activity(
                f"[{stamp}] bg#{task_id} {status}: {answer}",
                colors.get(status, "#9aa7b8"),
            )
            self.append(
                settings.assistant_name,
                f"Background task #{task_id} {status}:\n{answer}",
            )
            if status == "done":
                self.avatar.set_success(detail=f"task #{task_id}")
                QTimer.singleShot(1000, self._avatar_idle_if_success)
            elif status in ("failed", "budget", "cancelled"):
                self.avatar.set_error(detail=f"task #{task_id}: {status}")
                QTimer.singleShot(1500, self._avatar_clear_error)
            if self.worker is None:
                self.status.setText("Ready")
            if self.auto_resume:
                QTimer.singleShot(250, self._resume_next_interrupted)
        elif kind == "plan":
            steps = event.get("steps", [])
            self.append_activity(
                f"[{stamp}] bg#{task_id} plan: {len(steps)} step(s)",
                "#c9d1d9",
            )
        elif kind == "step_start":
            index = int(event.get("index", 0)) + 1
            total = event.get("total", "?")
            goal = str(event.get("goal", ""))
            self.append_activity(
                f"   bg#{task_id} step {index}/{total}: {goal}",
                "#4da3ff",
            )
        elif kind == "step_result":
            index = int(event.get("index", 0)) + 1
            status = str(event.get("status", "done"))
            observation = str(event.get("observation", ""))
            if len(observation) > 300:
                observation = f"{observation[:300]}..."
            self.append_activity(
                f"   bg#{task_id} step {index} {status}: {observation}",
                "#9aa7b8",
            )
        elif kind == "task_failed":
            self.append_activity(
                f"   bg#{task_id} task failed: {event.get('message', '')}",
                "#eb5757",
            )
            self.avatar.set_error(detail=str(event.get("message", ""))[:60])
            QTimer.singleShot(1500, self._avatar_clear_error)
        elif kind == "task_paused":
            retry_in = int(event.get("retry_in", 0))
            self.append_activity(
                f"[{stamp}] bg#{task_id} paused; retrying in {retry_in}s: "
                f"{event.get('message', '')}",
                "#f2c94c",
            )
            if self.worker is None:
                self.status.setText(f"Background task #{task_id} paused")
            self.avatar.set_idle()
        elif kind == "budget_exhausted":
            completed = event.get("completed", 0)
            self.append_activity(
                f"   bg#{task_id} time budget reached after {completed} step(s)",
                "#f2c94c",
            )
            self.avatar.set_idle()

    def start_background(self) -> None:
        text = self.input.text().strip()
        if not text:
            return
        if self._start_background_text(text):
            self.routines.mark_activity()
            self.input.clear()

    def _start_background_text(self, text: str) -> bool:
        try:
            task_id = self.tasks.start(text)
        except Exception as exc:
            QMessageBox.information(self, "Background task", str(exc))
            return False

        self.append_activity(
            f"[{time.strftime('%H:%M:%S')}] background task #{task_id} started: {text}",
            "#4da3ff",
        )
        if self.worker is None:
            self.status.setText(f"Background task #{task_id} running")
        return True

    def open_tasks(self) -> None:
        TasksDialog(self.tasks, self).exec()

    def open_routines(self) -> None:
        RoutinesDialog(self.agent.memory, self).exec()

    def open_hud(self) -> None:
        if self.hud is None:
            from ui.hud import HudWindow

            self.hud = HudWindow(self)
        self.hud.set_state(self._state)
        self.hud.show()
        self.hud.raise_()
        self.hud.activateWindow()

    def toggle_hud(self) -> None:
        if self.hud is None:
            self.open_hud()
            return
        self.hud.toggle()

    def open_avatar(self) -> None:
        if self.avatar_window is None:
            self.avatar_window = AvatarWindow(self.avatar)
        self.avatar_window.show()
        self.avatar_window.raise_()
        self.avatar_window.activateWindow()

    def toggle_avatar(self) -> None:
        if self.avatar_window is None:
            self.open_avatar()
            return
        self.avatar_window.toggle()

    def open_clipboard(self) -> None:
        from ui.clipboard import ClipboardDialog

        dialog = ClipboardDialog(self)
        dialog.requested.connect(self.submit_text)
        dialog.exec()

    def submit_text(self, text: str) -> None:
        if self.worker is not None:
            self.input.setText(text)
            return
        self.input.setText(text)
        self.send()

    def show_chat(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()

    def toggle_visibility(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.show_chat()

    def _resume_next_interrupted(self) -> None:
        if not self.auto_resume:
            return
        task_id = self.tasks.resume_next_interrupted()
        if task_id is None:
            return
        self.append_activity(
            f"[{time.strftime('%H:%M:%S')}] resumed interrupted task #{task_id}",
            "#f2c94c",
        )
        if self.worker is None:
            self.status.setText(f"Resumed task #{task_id}")

    def send(self) -> None:
        text = self.input.text().strip()
        if not text or self.worker is not None:
            return

        self.routines.mark_activity()
        self.input.clear()
        self.append("You", text)
        self.append_activity(
            f"[{time.strftime('%H:%M:%S')}] request: {text}", "#c9d1d9"
        )
        self.send_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.status.setText("Thinking...")
        self.set_assistant_state("thinking")
        self.avatar.set_thinking(detail=text[:60])

        self.worker = AgentWorker(self.agent, text, self.session, self.events)
        self.worker.reply_ready.connect(self.on_reply)
        self.worker.failed.connect(self.on_error)
        self.worker.finished.connect(self.on_done)
        self.worker.start()

    def stop(self) -> None:
        if self.worker is None:
            return
        self.worker.stop()
        self.stop_button.setEnabled(False)
        self.status.setText("Stopping...")
        self.avatar.set_cancelled()

    def emergency_stop(self) -> None:
        if self.worker is not None:
            self.emergency.register(self.worker.cancel_event)
            self.emergency.trigger()
            self.worker.stop()
            self.stop_button.setEnabled(False)
        self.voice_worker = None
        self.listen_button.setEnabled(True)
        self.send_button.setEnabled(self.worker is None)
        self.status.setText("Emergency stop")
        self.append_activity("[emergency stop]", "#eb5757")
        self.avatar.set_cancelled()
        QTimer.singleShot(1500, self._avatar_idle_if_cancelled)

    def start_listening(self) -> None:
        if self.voice_worker is not None or self.worker is not None:
            return
        if not settings.vosk_model_dir.is_dir():
            QMessageBox.information(
                self,
                "Voice input",
                "The voice model is missing. Run: "
                ".venv\\Scripts\\python.exe -m voice.setup",
            )
            return
        self.set_assistant_state("listening")
        self.avatar.set_listening()
        self.status.setText("Listening...")
        self.listen_button.setEnabled(False)
        self.send_button.setEnabled(False)
        self.voice_worker = VoiceWorker(self)
        self.voice_worker.heard.connect(self.on_voice_heard)
        self.voice_worker.failed.connect(self.on_voice_failed)
        self.voice_worker.finished.connect(self.on_voice_done)
        self.voice_worker.start()

    def on_voice_heard(self, text: str) -> None:
        self.append_activity(
            f"[{time.strftime('%H:%M:%S')}] voice: {text}", "#6fcf97"
        )
        self.submit_text(text)

    def on_voice_failed(self, text: str) -> None:
        self.status.setText("Ready")
        self.append_activity(
            f"[{time.strftime('%H:%M:%S')}] voice: {text}", "#f2c94c"
        )
        self.avatar.set_error(detail=text[:60])
        QTimer.singleShot(1500, self._avatar_clear_error)

    def on_voice_done(self) -> None:
        self.voice_worker = None
        self.listen_button.setEnabled(True)
        self.send_button.setEnabled(self.worker is None)
        if self._state == "listening":
            self.set_assistant_state("idle")
            self.avatar.set_idle()
            self.status.setText("Ready")

    def open_memory(self) -> None:
        MemoryDialog(self.agent.memory, self).exec()

    def open_settings(self) -> None:
        SettingsDialog(self).exec()

    def on_reply(self, text: str) -> None:
        self.append(settings.assistant_name, text)
        self.status.setText("Ready")
        self.set_assistant_state("speaking")
        self.avatar.set_success(detail=text[:60])
        QTimer.singleShot(700, lambda: self.avatar.set_speaking(detail=text[:60]))
        QTimer.singleShot(1600, self._avatar_idle_if_speaking)

    def _avatar_idle_if_speaking(self) -> None:
        if self.avatar.current_state == "speaking":
            self.avatar.set_idle()

    def _finish_speaking(self) -> None:
        if self._state == "speaking":
            self.set_assistant_state("idle")
            self.avatar.set_idle()

    def _avatar_clear_error(self) -> None:
        if self.avatar.current_state == "error":
            self.avatar.set_idle()

    def _avatar_idle_if_cancelled(self) -> None:
        if self.avatar.current_state == "cancelled":
            self.avatar.set_idle()

    def _avatar_idle_if_success(self) -> None:
        if self.avatar.current_state == "success":
            self.avatar.set_idle()

    def _avatar_idle_if_working(self) -> None:
        if self.avatar.current_state == "working":
            self.avatar.set_idle()

    def on_error(self, text: str) -> None:
        self.append(f"{settings.assistant_name} (error)", text)
        self.status.setText("Error")
        self.set_assistant_state("idle")
        lowered = text.lower()
        if "model" in lowered or "unavailable" in lowered or "ollama" in lowered:
            self.avatar.set_offline(detail=text[:60])
        else:
            self.avatar.set_error(detail=text[:60])
        QTimer.singleShot(1500, self._avatar_clear_error)

    def on_done(self) -> None:
        self.worker = None
        self.send_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        if self._state == "thinking":
            self.set_assistant_state("idle")
            self.avatar.set_idle()

    def closeEvent(self, event) -> None:
        if self.voice_worker is not None:
            self.status.setText("Waiting for voice input to stop...")
            if not self.voice_worker.wait(1000):
                event.ignore()
                return
        if self.worker is not None:
            self.worker.stop()
            if not self.worker.wait(2000):
                self.status.setText("Waiting for the current step to stop...")
                event.ignore()
                return
        super().closeEvent(event)


def run_ui(
    agent, pet: bool = False, hud: bool = False, avatar: bool = False, dashboard: Any = None
) -> int:
    app = QApplication.instance() or QApplication([])
    window = ChatWindow(agent, auto_resume=True)
    window.routines.start()
    app.aboutToQuit.connect(window.routines.stop)
    app.assistant_chat = window

    pet_window = None
    if pet:
        from ui.pet import PetWindow

        pet_window = PetWindow(window)
        app.assistant_pet = pet_window
        window.assistant_state.connect(pet_window.set_state)
        pet_window.set_state(window._state)
        pet_window.show()
    else:
        window.show()

    if hud:
        window.open_hud()

    if settings.avatar_enabled or avatar:
        window.open_avatar()

    from PySide6.QtWidgets import QSystemTrayIcon

    from ui.tray import AssistantTray

    if QSystemTrayIcon.isSystemTrayAvailable():
        tray = AssistantTray(window, pet_window, window.hud)
        tray.show()
        app.assistant_tray = tray
        app.setQuitOnLastWindowClosed(False)
        app.aboutToQuit.connect(tray.hide)
    else:
        app.setQuitOnLastWindowClosed(not pet)

        try:
            from ui.win_hotkey import GlobalHotkey

            hotkey = GlobalHotkey(settings.hud_hotkey, window)
            hotkey.activated.connect(window.toggle_visibility)
            app.assistant_hotkey = hotkey
            app.aboutToQuit.connect(hotkey.close)

            emergency = GlobalHotkey(settings.emergency_stop_hotkey, window.emergency_stop)
            emergency.activated.connect(window.emergency_stop)
            app.assistant_emergency_hotkey = emergency
            app.aboutToQuit.connect(emergency.close)

            avatar_hotkey = GlobalHotkey(settings.avatar_hotkey, window.toggle_avatar)
            avatar_hotkey.activated.connect(window.toggle_avatar)
            app.assistant_avatar_hotkey = avatar_hotkey
            app.aboutToQuit.connect(avatar_hotkey.close)
        except Exception as exc:
            window.status.setText(f"Hotkey unavailable: {exc}")

    if dashboard is not None:
        app.aboutToQuit.connect(dashboard.stop)

    QTimer.singleShot(500, window._resume_next_interrupted)
    return app.exec()
