import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAB = ROOT / "examples" / "prompt-optimization"

sys.path.insert(0, str(ROOT / "lib"))
from parse_config import parse_config, parse_yaml_simple  # noqa: E402

# Stand-in for a model CLI: always answers "billing".
ALWAYS_BILLING = shlex.join([sys.executable, "-c", "print('Billing.')"])


class LabConfigTest(unittest.TestCase):
    def test_config_defines_metric_heldout_set_and_mutable_files(self):
        config = parse_config(LAB / "lab.yaml")
        self.assertEqual(config["metric"]["name"], "accuracy")
        self.assertEqual(config["metric"]["direction"], "higher")
        self.assertEqual(config["mutable"], ["prompt.txt", "model.txt"])
        self.assertIn("heldout.jsonl", config["immutable"])
        self.assertIn("evaluate.py", config["immutable"])
        for name in config["mutable"] + config["immutable"]:
            self.assertTrue((LAB / name).is_file(), name)

    def test_config_works_with_fallback_parser(self):
        config = parse_yaml_simple((LAB / "lab.yaml").read_text())
        self.assertEqual(config["mutable"], ["prompt.txt", "model.txt"])
        self.assertIn("METRIC ", config["eval"])
        self.assertEqual(config["timeout"], 600)


class EvaluateTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        shutil.copytree(LAB, self.dir, dirs_exist_ok=True)

    def evaluate(self, command=ALWAYS_BILLING):
        return subprocess.run(
            [sys.executable, "-B", "evaluate.py"],
            cwd=self.dir,
            env={**os.environ, "MODEL_CMD": command},
            capture_output=True,
            text=True,
        )

    def test_scores_heldout_set(self):
        result = self.evaluate()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("METRIC accuracy=25.00", result.stdout)

    def test_scores_capitalized_expected_labels(self):
        (self.dir / "heldout.jsonl").write_text(
            '{"input": "I was charged twice.", "label": "Billing"}\n'
            '{"input": "App crashes on launch.", "label": "Bug"}\n'
        )
        result = self.evaluate(ALWAYS_BILLING)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Billing: 1/1", result.stdout)
        self.assertIn("METRIC accuracy=50.00", result.stdout)

    def test_model_name_is_passed_to_command(self):
        (self.dir / "model.txt").write_text("swapped-model\n")
        script = "import sys; print('billing' if sys.argv[1] == 'swapped-model' else 'x')"
        result = self.evaluate(shlex.join([sys.executable, "-c", script, "{model}"]))
        self.assertIn("METRIC accuracy=25.00", result.stdout, result.stderr)

    def test_failed_model_call_is_a_crash(self):
        result = self.evaluate(shlex.join([sys.executable, "-c", "raise SystemExit(3)"]))
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("METRIC", result.stdout)

    def test_rejects_heldout_example_in_prompt(self):
        (self.dir / "prompt.txt").write_text("Bulk editing tags would save us hours.\n")
        result = self.evaluate()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("held-out example", result.stderr)


class ExamplesCommandTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def run_cli(self, *args):
        return subprocess.run(
            ["bash", str(ROOT / "bin" / "autoresearch"), "examples", *args],
            cwd=self.dir,
            capture_output=True,
            text=True,
        )

    def test_lists_directory_example(self):
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("prompt-optimization", result.stdout)

    def test_copies_all_lab_files(self):
        result = self.run_cli("copy", "prompt-optimization")
        self.assertEqual(result.returncode, 0, result.stderr)
        for source in LAB.iterdir():
            if source.is_file():
                self.assertTrue((self.dir / source.name).is_file(), source.name)

    def test_copy_does_not_overwrite_existing_files(self):
        (self.dir / "prompt.txt").write_text("mine")
        result = self.run_cli("copy", "prompt-optimization")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((self.dir / "prompt.txt").read_text(), "mine")
        self.assertFalse((self.dir / "lab.yaml").exists())


if __name__ == "__main__":
    unittest.main()
