import sys
import unittest
from unittest.mock import patch

from voice.listen import extract_command
from voice.speak import _clean, _load_omnivoice, _load_pyttsx3, speak


class WakeWordTests(unittest.TestCase):
    def test_command_after_02(self):
        self.assertEqual(extract_command("02 what time is it"), "what time is it")

    def test_zero_two_with_punctuation(self):
        self.assertEqual(extract_command("zero two, open notepad"), "open notepad")

    def test_misheard_variant(self):
        self.assertEqual(extract_command("zero do play music"), "play music")

    def test_wake_word_only(self):
        self.assertEqual(extract_command("02"), "")
        self.assertEqual(extract_command("hey zero two"), "")

    def test_no_wake_word(self):
        self.assertIsNone(extract_command("hello there"))

    def test_custom_wake_word(self):
        self.assertEqual(
            extract_command("hey jarvis open the pod bay doors", "jarvis"),
            "open the pod bay doors",
        )

    def test_speech_cleanup(self):
        # _clean strips think tags and non-word/non-punctuation characters.
        # "secret" is a normal word and is NOT removed.
        cleaned = _clean("Hello  secret 😀 world")
        self.assertEqual(cleaned, "Hello secret world")
        self.assertNotIn("😀", cleaned)


class SpeakTests(unittest.TestCase):
    def test_clean_text(self):
        self.assertEqual(_clean("Hello   world"), "Hello world")
        self.assertEqual(_clean(""), "")
        self.assertEqual(_clean("   "), "")
        self.assertEqual(_clean("Hello, world!"), "Hello, world!")

    def test_load_omnivoice_not_installed(self):
        with patch("voice.speak._omnivoice_model", None):
            result = _load_omnivoice()
            # May return None if omnivoice not installed, or a model if it is
            self.assertTrue(result is None or hasattr(result, "generate"))

    def test_load_pyttsx3_not_installed(self):
        # Patch the import itself so pyttsx3 cannot be imported
        with patch.dict(sys.modules, {"pyttsx3": None}):
            # Clear cached module
            voice_speak = sys.modules.get("voice.speak")
            if voice_speak:
                voice_speak._pyttsx3_engine = None
            result = _load_pyttsx3()
            self.assertIsNone(result)

    def test_speak_raises_when_no_engine(self):
        with patch("voice.speak._load_omnivoice", return_value=None):
            with patch.dict(sys.modules, {"pyttsx3": None}):
                voice_speak = sys.modules.get("voice.speak")
                if voice_speak:
                    voice_speak._pyttsx3_engine = None
                with self.assertRaises(RuntimeError):
                    speak("Hello world")

    def test_speak_empty_text(self):
        # Should not raise even with no engines
        with patch("voice.speak._load_omnivoice", return_value=None):
            with patch.dict(sys.modules, {"pyttsx3": None}):
                voice_speak = sys.modules.get("voice.speak")
                if voice_speak:
                    voice_speak._pyttsx3_engine = None
                speak("")
                speak("   ")


if __name__ == "__main__":
    unittest.main()
