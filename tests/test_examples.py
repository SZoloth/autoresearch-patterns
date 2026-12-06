import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lib"))

from parse_config import parse_config  # noqa: E402


class LogAnalysisExampleTest(unittest.TestCase):
    def test_log_analysis_lab_parses_with_metric(self):
        path = ROOT / "examples" / "log-analysis-self-improve" / "lab.yaml"
        self.assertTrue(path.exists(), f"missing {path}")
        config = parse_config(str(path))
        self.assertEqual(config["name"], "log-analysis-self-improve")
        self.assertEqual(config["metric"]["name"], "friction_events")
        self.assertEqual(config["metric"]["direction"], "lower")
        self.assertTrue(config["mutable"])
        self.assertIn("analyze_logs.py", config["immutable"])
        self.assertIn("--since 24h", config["eval"])


if __name__ == "__main__":
    unittest.main()
