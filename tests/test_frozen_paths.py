"""Tests for frozen-mode path resolution and configuration."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from config import app_root, is_frozen, user_data_dir, _resource_path, ROOT


class FrozenPathTests(unittest.TestCase):
    """Tests for frozen-mode path resolution."""

    def test_is_frozen_returns_bool(self):
        """is_frozen() should return a bool."""
        result = is_frozen()
        self.assertIsInstance(result, bool)

    def test_app_root_returns_path(self):
        """app_root() should return a Path object."""
        result = app_root()
        self.assertIsInstance(result, Path)

    def test_user_data_dir_dev_mode(self):
        """In dev mode, user_data_dir should be <root>/data."""
        with patch("config.is_frozen", return_value=False):
            dir_path = user_data_dir()
            self.assertIsInstance(dir_path, Path)
            self.assertEqual(dir_path.name, "data")

    def test_resource_path_dev_mode(self):
        """_resource_path should use ROOT in dev mode."""
        path = _resource_path("brain", "agent.py")
        self.assertEqual(path, ROOT / "brain" / "agent.py")
        self.assertEqual(path.name, "agent.py")

    def test_config_settings_data_dir(self):
        """config.settings.data_dir should be a Path."""
        from config import settings

        self.assertIsInstance(settings.data_dir, Path)


if __name__ == "__main__":
    unittest.main()
