"""Property-based tests for lib/record.py and lib/migrate.py data handling.

Requires `hypothesis` (test-only dependency): pip install hypothesis
Run with: python3 -B -m unittest discover
"""

import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:
    from hypothesis import given, settings, strategies as st
except ImportError:  # hypothesis is test-only; don't fail discovery without it
    raise unittest.SkipTest("hypothesis not installed (pip install hypothesis)")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
import graph as graph_lib  # noqa: E402
import migrate  # noqa: E402
import record  # noqa: E402

METRIC = "score"
ROOT = "aaaaaaa"  # hex strategy below never produces 'a', so no collisions

# results.tsv is tab/newline delimited and read_results_tsv strips the file,
# so descriptions are restricted to single-line text without edge whitespace.
descriptions = st.text(
    alphabet=st.characters(blacklist_categories=("Cc", "Cs", "Zl", "Zp")),
    max_size=40,
).filter(lambda s: s == s.strip())
metrics = st.floats(allow_nan=False, allow_infinity=False)
statuses = st.sampled_from(["keep", "discard", "crash"])
exp_types = st.sampled_from(["architecture", "parameter", "other"])
commits = st.text(alphabet="0123456789bcdef", min_size=7, max_size=7)

# (commit, metric, status, type, description, exists_in_git)
rows = st.tuples(commits, metrics, statuses, exp_types, descriptions, st.booleans())
row_lists = st.lists(rows, min_size=1, max_size=12, unique_by=lambda r: r[0])


@contextlib.contextmanager
def in_tempdir():
    old = os.getcwd()
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        try:
            yield Path(tmp)
        finally:
            os.chdir(old)


def write_header(path="results.tsv"):
    Path(path).write_text(f"commit\t{METRIC}\tstatus\ttype\tdescription\n", encoding="utf-8")


class RecordTsvRoundTrip(unittest.TestCase):
    @settings(max_examples=100, deadline=None)
    @given(row_lists)
    def test_append_results_tsv_round_trips_through_migrate_reader(self, data):
        with in_tempdir():
            write_header()
            for commit, value, status, exp_type, desc, _ in data:
                record.append_results_tsv(commit, METRIC, value, status, exp_type, desc)
            parsed = migrate.read_results_tsv()

        self.assertEqual(len(parsed), len(data))
        for row, (commit, value, status, exp_type, desc, _) in zip(parsed, data):
            self.assertEqual(row["commit"], commit)
            self.assertEqual(float(row[METRIC]), value)
            self.assertEqual(row["status"], status)
            self.assertEqual(row["type"], exp_type)
            self.assertEqual(row["description"], desc)

    @settings(max_examples=50, deadline=None)
    @given(statuses, metrics)
    def test_append_results_tsv_is_noop_without_file(self, status, value):
        with in_tempdir() as tmp:
            record.append_results_tsv("abc1234", METRIC, value, status, "other", "x")
            self.assertFalse((tmp / "results.tsv").exists())


class GraphTsvRoundTrip(unittest.TestCase):
    @settings(max_examples=100, deadline=None)
    @given(row_lists)
    def test_graph_save_load_and_tsv_export_round_trip(self, data):
        g = graph_lib.init_graph("s", {"name": METRIC, "direction": "lower"}, ROOT, "main")
        graph_lib.update_node_metric(g, ROOT, 1.0, "baseline")
        for commit, value, status, exp_type, desc, _ in data:
            graph_lib.add_node(g, commit, ROOT, value, status, exp_type, desc, "main")

        with in_tempdir():
            graph_lib.save(g, "g/graph.json")
            self.assertEqual(graph_lib.load("g/graph.json"), g)
            Path("results.tsv").write_text(graph_lib.to_results_tsv(g), encoding="utf-8")
            parsed = migrate.read_results_tsv()

        # Baseline + every recorded node survives the export, keyed by commit.
        by_commit = {r["commit"]: r for r in parsed}
        self.assertEqual(set(by_commit), {ROOT} | {r[0] for r in data})
        for commit, value, status, exp_type, desc, _ in data:
            self.assertEqual(float(by_commit[commit][METRIC]), value)
            self.assertEqual(by_commit[commit]["status"], status)
            self.assertEqual(by_commit[commit]["description"], desc)


class MigrateProperties(unittest.TestCase):
    def run_migrate(self, data):
        """Run migrate.main() in a temp dir; return (graph.json bytes, graph)."""
        git_log = [{"hash": ROOT, "message": "init"}] + [
            {"hash": r[0], "message": r[4]} for r in data if r[5]
        ]
        config = {"name": "sess", "metric": {"name": METRIC, "direction": "lower", "unit": ""}}
        # Row 0 is the baseline; its own commit column is ignored by migrate.
        write_header()
        for commit, value, status, exp_type, desc, _ in [("0000000", 1.0, "keep", "baseline", "base", True)] + data:
            record.append_results_tsv(commit, METRIC, value, status, exp_type, desc)

        patches = [
            mock.patch.object(migrate, "get_git_log", return_value=git_log),
            mock.patch.object(migrate, "get_current_branch", return_value="main"),
            mock.patch.object(migrate, "parse_config_for_migration", return_value=config),
            mock.patch.object(migrate, "regenerate_program_md", return_value=False),
            mock.patch.object(migrate, "write_scratchpad"),
        ]
        with contextlib.ExitStack() as stack:
            for p in patches:
                stack.enter_context(p)
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            migrate.main()
        raw = Path(".autoresearch/graph.json").read_bytes()
        return raw, graph_lib.load()

    @settings(max_examples=75, deadline=None)
    @given(row_lists)
    def test_migration_preserves_rows_and_tree_invariants(self, data):
        with in_tempdir():
            _, g = self.run_migrate(data)

        nodes = g["nodes"]
        self.assertEqual(len(nodes), len(data) + 1)  # baseline + one per row

        ghosts = [n for n in nodes.values() if n["annotations"].get("ghost")]
        self.assertEqual(len(ghosts), sum(1 for r in data if not r[5]))
        for node in ghosts:
            self.assertIn(node["annotations"]["original_commit"], {r[0] for r in data})

        # Parent/children pointers are mutually consistent and acyclic to the root.
        for commit, node in nodes.items():
            for child in node["children"]:
                self.assertEqual(nodes[child]["parent"], commit)
            if commit != g["root"]:
                self.assertIn(commit, nodes[node["parent"]]["children"])
            self.assertEqual(graph_lib.path_to_node(g, commit)[0], g["root"])

        # Real (non-ghost) rows keep their metric and status; others become discard/crash/keep.
        for commit, value, status, _, _, in_git in data:
            if in_git:
                self.assertEqual(nodes[commit]["metric"], value)
                self.assertEqual(nodes[commit]["status"], status)

        # Head is the last non-ghost keep (or the root if there is none), and never a ghost.
        kept = [r[0] for r in data if r[5] and r[2] == "keep"]
        self.assertEqual(g["head"], kept[-1] if kept else ROOT)

        # Best is a keep/baseline node with the minimal metric among them.
        eligible = [n["metric"] for n in nodes.values() if n["status"] in ("keep", "baseline")]
        self.assertEqual(nodes[g["best"]]["metric"], min(eligible))

    @settings(max_examples=50, deadline=None)
    @given(row_lists)
    def test_second_migration_is_refused_and_leaves_graph_untouched(self, data):
        with in_tempdir():
            before, _ = self.run_migrate(data)
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as ctx:
                    migrate.main()
            after = Path(".autoresearch/graph.json").read_bytes()

        self.assertEqual(ctx.exception.code, 1)
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
