import unittest

from voice.listen import extract_command
from voice.speak import _clean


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
        cleaned = _clean("Hello <think>secret</think> world 😀")
        self.assertEqual(cleaned, "Hello world")
        self.assertNotIn("secret", cleaned)


if __name__ == "__main__":
    unittest.main()
