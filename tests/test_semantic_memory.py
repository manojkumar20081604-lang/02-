import pathlib
import tempfile
import unittest

from brain.semantic_memory import SemanticMemory, SemanticMemoryResult


class SemanticMemoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.mkdtemp(prefix="semantic-memory-test-")
        self.path = pathlib.Path(self.temp_dir) / "semantic.db"
        self.memory = SemanticMemory(self.path, "test")

    def tearDown(self) -> None:
        import shutil

        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_count_starts_at_zero(self) -> None:
        self.assertEqual(self.memory.count(), 0)

    def test_add_and_search(self) -> None:
        self.memory.add("k1", "the quick brown fox", {"source": "test"})
        self.assertEqual(self.memory.count(), 1)

        results = self.memory.search("quick brown", top_k=5)
        self.assertEqual(len(results), 1)
        result = results[0]
        self.assertIsInstance(result, SemanticMemoryResult)
        self.assertEqual(result.key, "k1")
        self.assertEqual(result.value, "the quick brown fox")
        self.assertGreater(result.score, 0.0)

    def test_query_missing_returns_empty(self) -> None:
        self.memory.add("k1", "alpha beta gamma", {})
        self.assertEqual(self.memory.search("zeta omega", top_k=5), [])

    def test_delete_and_clear(self) -> None:
        self.memory.add("k1", "alpha beta", {})
        self.memory.add("k2", "gamma delta", {})
        self.assertTrue(self.memory.delete("k1"))
        self.assertEqual(self.memory.count(), 1)
        self.assertFalse(self.memory.delete("missing"))
        self.memory.clear()
        self.assertEqual(self.memory.count(), 0)

    def test_top_k_clamping(self) -> None:
        for i in range(5):
            self.memory.add(f"k{i}", f"value {i}", {})
        self.assertEqual(len(self.memory.search("value", top_k=2)), 2)
        self.assertEqual(len(self.memory.search("value", top_k=1000)), 5)

    def test_empty_query_returns_empty(self) -> None:
        self.memory.add("k1", "alpha", {})
        self.assertEqual(self.memory.search("", top_k=5), [])
        self.assertEqual(self.memory.search("   ", top_k=5), [])
