import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "examples" / "reader-model-writing"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fake_writer(prompt):
    if "\nDraft:\n" in prompt:
        return "TREE-NOTES\nFINAL\nrewritten text"
    return "direct draft"


class ReaderModelWritingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.harness = load("eval_writing", EXAMPLE / "eval_writing.py")

    def test_lab_config_parses_and_its_files_exist(self):
        parser = load("parse_config", ROOT / "lib" / "parse_config.py")
        config = parser.parse_config(EXAMPLE / "lab.yaml")
        self.assertEqual(config["metric"]["name"], "variant_win_rate")
        self.assertEqual(config["metric"]["direction"], "higher")
        self.assertEqual(config["mutable"], ["variant.txt"])
        # init.sh rejects a dry run when the eval block never mentions METRIC.
        self.assertIn("METRIC ", config["eval"])
        for name in config["mutable"] + config["immutable"]:
            self.assertTrue((EXAMPLE / name).is_file(), name)

    def test_judge_is_blind_to_the_intermediate_structure(self):
        seen = []

        def judge(prompt):
            seen.append(prompt)
            return "TIE"

        scores = self.harness.evaluate(EXAMPLE, fake_writer, judge)
        self.assertEqual(set(scores), {0.5})
        self.assertEqual(len(seen), 2 * len(scores))
        self.assertFalse(any("TREE-NOTES" in prompt for prompt in seen))

    def test_position_bias_cancels_across_both_orders(self):
        scores = self.harness.evaluate(EXAMPLE, fake_writer, lambda prompt: "A")
        self.assertEqual(set(scores), {0.5})

    def test_preference_follows_the_text_not_the_label(self):
        def prefers_rewrite(prompt):
            return "A" if "Text A:\nrewritten text" in prompt else "B"

        scores = self.harness.evaluate(EXAMPLE, fake_writer, prefers_rewrite)
        self.assertEqual(set(scores), {1.0})

    def test_malformed_replies_fail_instead_of_scoring(self):
        with self.assertRaises(ValueError):
            self.harness.final_text("tree only, no marker")
        with self.assertRaises(ValueError):
            self.harness.final_text("tree\nFINAL\n")
        with self.assertRaises(ValueError):
            self.harness.parse_verdict("Both are good")

    def test_llm_command_failure_raises(self):
        command = f'"{sys.executable}" -c "raise SystemExit(3)"'
        with self.assertRaises(RuntimeError):
            self.harness.run_llm(command, "prompt")


if __name__ == "__main__":
    unittest.main()
