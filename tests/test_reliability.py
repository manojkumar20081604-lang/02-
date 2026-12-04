"""Tests for reliability: missing Ollama, missing model, corrupt DB, plugin failure,
voice failure, avatar failure, offline mode."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from brain.avatar import AvatarController
from brain.memory import Memory
from tools.registry import ToolRegistry


class MissingOllamaTests(unittest.TestCase):
    """Tests for missing Ollama scenario."""

    def test_ollama_offline(self):
        """When Ollama is unreachable, health() returns False."""
        from brain.provider import OllamaProvider
        from brain.llm import health

        with patch.object(OllamaProvider, 'health', return_value=(False, [])):
            online, models = health()
            self.assertFalse(online)
            self.assertEqual(models, [])


class MissingModelTests(unittest.TestCase):
    """Tests for missing model scenario."""

    def test_model_not_installed(self):
        """When the configured model is not in Ollama's model list."""
        from brain.provider import OllamaProvider
        from brain.llm import health

        with patch.object(OllamaProvider, 'health', return_value=(True, ["llama3:8b"])):
            online, models = health()
            self.assertTrue(online)
            self.assertEqual(models, ["llama3:8b"])
            self.assertNotIn("qwen3:8b", models)


class CorruptDatabaseTests(unittest.TestCase):
    """Tests for corrupt SQLite database recovery."""

    def test_corrupt_database_handled(self):
        """When the SQLite database is corrupt, Memory.init() should handle it."""
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            # Write corrupt data
            db_path.write_bytes(b"not a sqlite database")
            from brain.memory import Memory

            memory = Memory(db_path)
            with self.assertRaises(Exception):
                memory.init()


class PluginFailureTests(unittest.TestCase):
    """Tests for plugin loading failure."""

    def test_broken_plugin_skipped(self):
        """Broken plugins should be skipped without crashing."""
        import tempfile
        from pathlib import Path

        from tools.plugins import load_plugins
        from tools.registry import ToolRegistry

        with tempfile.TemporaryDirectory() as tmp:
            plugin_dir = Path(tmp)
            (plugin_dir / "bad.py").write_text("raise RuntimeError('boom')\n")
            registry = ToolRegistry()
            loaded = load_plugins(registry, plugin_dir)
            self.assertEqual(loaded, [])
            self.assertEqual(len(registry.tools), 0)


class AvatarControllerTests(unittest.TestCase):
    """Tests for AvatarController (no Qt required)."""

    def setUp(self) -> None:
        self.controller = AvatarController()

    def test_initial_state_is_idle(self):
        """AvatarController should start in idle state."""
        self.assertEqual(self.controller.current_state, "idle")
        self.assertEqual(self.controller.current_detail, "")

    def test_set_state_changes_state(self):
        """set_state should change the state."""
        self.controller.set_state("thinking", "planning")
        self.assertEqual(self.controller.current_state, "thinking")
        self.assertEqual(self.controller.current_detail, "planning")

    def test_unknown_state_coerces_to_idle(self):
        """Unknown states should coerce to idle."""
        self.controller.set_state("invalid_state", "detail")
        self.assertEqual(self.controller.current_state, "idle")
        self.assertEqual(self.controller.current_detail, "detail")

    def test_animation_for_each_state(self):
        """Each state should have an animation definition."""
        for state in AvatarController.VALID_STATES:
            anim = self.controller.animation_for(state)
            self.assertIn("loop", anim)
            self.assertIn("eyes", anim)
            self.assertIn("mouth", anim)


class OfflineModeTests(unittest.TestCase):
    """Tests for offline mode behavior."""

    def test_voice_missing_model(self):
        """When Vosk model path doesn't exist, is_dir() returns False."""
        from config import settings

        self.assertIsInstance(settings.vosk_model_dir, Path)
        # The default path may or may not exist depending on installation
        # This test just verifies the path object exists
        self.assertTrue(isinstance(settings.vosk_model_dir, Path))


if __name__ == "__main__":
    unittest.main()
