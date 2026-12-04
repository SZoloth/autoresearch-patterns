import unittest
from pathlib import Path

from lib.parse_config import parse_config
from lib.render import render_file


ROOT = Path(__file__).resolve().parents[1]


class AgentOrganizationExampleTest(unittest.TestCase):
    def test_generates_solve_rate_experiment(self):
        config = parse_config(ROOT / "examples" / "agent-organization.yaml")
        self.assertEqual(config["metric"]["name"], "solve_rate")
        self.assertEqual(config["metric"]["direction"], "higher")
        self.assertEqual(config["mutable"], ["agent_organization.json"])
        self.assertCountEqual(config["immutable"], ["eval_agents.py", "problems.jsonl"])

        program = render_file(ROOT / "templates" / "program.md.tmpl", config)
        for instruction in (
            "agent_organization.json",
            "peer team",
            "coordinator-led team",
            "fixed problem set",
            "100 * solved / total",
        ):
            with self.subTest(instruction=instruction):
                self.assertIn(instruction, program)

        benchmark = render_file(ROOT / "templates" / "benchmark.sh.tmpl", config)
        self.assertIn("python3 eval_agents.py agent_organization.json problems.jsonl", benchmark)
