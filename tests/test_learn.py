import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))

from learn import register_memory, search_memory  # noqa: E402


class MemoryLedgerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "sub" / "memory.jsonl"

    def test_register_appends_and_creates_parent(self):
        register_memory(self.path, "batch size 64 helped", tags=["perf"])
        register_memory(self.path, "lr warmup crashed")
        lines = self.path.read_text().splitlines()
        self.assertEqual(len(lines), 2)

    def test_register_rejects_empty(self):
        with self.assertRaises(ValueError):
            register_memory(self.path, "   ")

    def test_search_ranks_by_hits_then_recency(self):
        register_memory(self.path, "caching speeds up loading")
        register_memory(self.path, "caching and batching speeds up loading")
        register_memory(self.path, "caching only")
        res = search_memory(self.path, "Caching batching")
        self.assertEqual(res[0]["note"], "caching and batching speeds up loading")
        self.assertEqual(res[1]["note"], "caching only")
        self.assertEqual(len(res), 3)

    def test_search_matches_tags_and_limit(self):
        register_memory(self.path, "unrelated", tags=["Memory-Leak"])
        register_memory(self.path, "leak fixed")
        self.assertEqual(len(search_memory(self.path, "leak", limit=1)), 1)
        self.assertEqual(len(search_memory(self.path, "leak")), 2)

    def test_search_missing_file_or_no_match(self):
        self.assertEqual(search_memory(self.path, "anything"), [])
        register_memory(self.path, "alpha")
        self.assertEqual(search_memory(self.path, "beta"), [])
        self.assertEqual(search_memory(self.path, "  "), [])

    def test_search_skips_corrupt_lines(self):
        register_memory(self.path, "alpha works")
        with open(self.path, "a") as f:
            f.write("not json\n")
        self.assertEqual(len(search_memory(self.path, "alpha")), 1)


if __name__ == "__main__":
    unittest.main()
