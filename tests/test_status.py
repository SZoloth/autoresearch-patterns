import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
from status import summarize_log


class SummarizeLogTest(unittest.TestCase):
    def _write(self, text):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "run.log"
        path.write_text(text, encoding="utf-8")
        return path

    def test_short_log_unchanged(self):
        path = self._write("a\nb\n")
        self.assertEqual(summarize_log(path, max_bytes=100), "a\nb\n")

    def test_long_log_capped_with_tail_and_summary(self):
        text = "".join(f"line {i}\n" for i in range(5000))
        path = self._write(text)
        out = summarize_log(path, max_bytes=500)
        self.assertLessEqual(len(out.encode("utf-8")), 500)
        self.assertIn("truncated", out)
        self.assertIn("5000 lines", out)
        self.assertIn(str(path), out)
        self.assertTrue(out.endswith("line 4999\n"))
        # Full text is left on disk untouched.
        self.assertEqual(path.read_text(encoding="utf-8"), text)

    def test_multibyte_stays_within_cap(self):
        path = self._write("é" * 3000)
        out = summarize_log(path, max_bytes=300)
        self.assertLessEqual(len(out.encode("utf-8")), 300)

    def test_tiny_cap(self):
        path = self._write("x" * 1000)
        out = summarize_log(path, max_bytes=10)
        self.assertLessEqual(len(out.encode("utf-8")), 10)


if __name__ == "__main__":
    unittest.main()
