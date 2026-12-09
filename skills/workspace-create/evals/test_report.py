"""report.py on Inspect logs, with the log reader faked: `python3 -m unittest test_report` (needs inspect-ai)."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import report


def sample(sid, family, scores, epoch=1, error=None):
    return SimpleNamespace(id=sid, epoch=epoch, metadata={"family": family}, scores=scores, error=error)


def graded(value, why=""):
    return SimpleNamespace(value=value, explanation=why)


LOG = SimpleNamespace(
    stats=SimpleNamespace(model_usage={"m": SimpleNamespace(total_tokens=120)}),
    samples=[sample(1, "fam", {"rules": graded("C"), "graded": graded("I", "wrong " * 100)}),
             sample(2, "fam", {"rules": graded(1.0), "graded": graded(0)}, epoch=2),
             sample(3, "other", None, error=SimpleNamespace(message="boom")),
             sample(4, "other", None)])


class Load(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "a.eval").write_bytes(b"")

    def load(self, log=LOG):
        with mock.patch.object(report, "read_eval_log", return_value=log):
            return report.load(self.dir)

    def test_counts_each_scorer_per_family_and_sums_tokens(self):
        rows, tokens, _ = self.load()
        self.assertEqual({f: dict(r) for f, r in rows.items() if f == "fam"}, {"fam": {"rules": [True, True], "graded": [False, False]}})
        self.assertEqual(dict(tokens), {"m": 120})

    def test_a_sample_that_errored_is_a_failure_not_a_crash(self):
        _, _, fails = self.load()
        self.assertEqual([f for f in fails if f[0] == "other"],
                         [("other", 3, 1, "error", "boom"), ("other", 4, 1, "error", "no scores")])

    def test_a_failed_score_keeps_its_first_300_characters(self):
        _, _, fails = self.load()
        self.assertEqual(fails[0], ("fam", 1, 1, "graded", ("wrong " * 100)[:300]))

    def test_the_report_names_every_failure(self):
        out = io.StringIO()
        with mock.patch.object(report, "read_eval_log", return_value=LOG), contextlib.redirect_stdout(out):
            report.main([str(self.dir)])
        text = out.getvalue()
        self.assertIn("| family | " + self.dir.name + " rules | " + self.dir.name + " graded |\n|---|---|---|\n| fam | 2/2 | 0/2 |", text)
        self.assertIn("- other #3 e1 error: boom", text)


if __name__ == "__main__":
    unittest.main()
