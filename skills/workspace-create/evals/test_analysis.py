"""analysis.py through its command line, on small run directories: `python3 -m unittest test_analysis`."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import analysis

# Two train cases of family `a`, two test cases of family `b`.
CASES = [{"id": 1, "family": "a", "split": "train"}, {"id": 2, "family": "a", "split": "train"},
         {"id": 3, "family": "b", "split": "test"}, {"id": 4, "family": "b", "split": "test"}]


def row(cid, rep, grade, model="m", tokens=100):
    return {"prompt_id": str(cid), "rep": rep, "grade": grade, "model": model, "usage": {"output_tokens": tokens}}


class Analysis(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.cases = self.dir / "cases.json"
        self.cases.write_text(json.dumps({"evals": CASES}))

    def run_dir(self, name, rows):
        d = self.dir / name
        d.mkdir()
        (d / "results.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        return str(d)

    def main(self, *args):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["analysis.py", "--cases", str(self.cases), *args]), \
                contextlib.redirect_stdout(out):
            analysis.main()
        return out.getvalue()

    def pair(self):
        """Baseline fails everything; the branch passes the train cases only."""
        base = self.run_dir("base", [row(c, r, False, tokens=10 * r) for c in (1, 2, 3, 4) for r in (1, 2)])
        branch = self.run_dir("branch", [row(c, r, c in (1, 2), tokens=20) for c in (1, 2, 3, 4) for r in (1, 2)])
        return base, branch

    def test_paired_compares_every_case(self):
        base, branch = self.pair()
        out = self.main("--baseline", base, "--branch", branch)
        self.assertIn("- 4 cases; mean pass rate 0.000 -> 0.500; difference **+50.0 pp**", out)
        self.assertIn("- cases changed: 2  (improved 2, worsened 0)", out)
        self.assertIn("| a | 2 | 0.00 | 1.00 | +100 pp |", out)
        self.assertIn("| b | 2 | 0.00 | 0.00 | +0 pp |", out)
        self.assertIn("- none listed: the 2/2 rule is not used as evidence this round.", out)
        self.assertIn("- baseline: rep 1 0 passes, rep 2 0 passes, delta +0", out)
        self.assertIn("- branch: rep 1 2 passes, rep 2 2 passes, delta +0", out)
        self.assertIn("- baseline: median 15, mean 15, per-rep median 10 / 20, per-rep mean 10 / 20", out)
        self.assertNotIn("WARNING", out)

    def test_a_branch_that_worsens_a_case_shows_a_negative_difference(self):
        """Baseline passes case 1 2/2, case 2 1/2, case 3 2/2; the branch passes case 2 2/2 and loses case 3."""
        base = self.run_dir("base", [row(c, r, g) for c, grades in
                                     ((1, (1, 1)), (2, (1, 0)), (3, (1, 1)), (4, (0, 0))) for r, g in enumerate(grades, 1)])
        branch = self.run_dir("branch", [row(c, r, g) for c, grades in
                                         ((1, (1, 1)), (2, (1, 1)), (3, (0, 0)), (4, (0, 0))) for r, g in enumerate(grades, 1)])
        headline = self.dir / "headline.md"
        out = self.main("--baseline", base, "--branch", branch, "--prespecified", "2,3", "--out", str(headline))
        self.assertEqual(headline.read_text(),
                         "mean difference -12.5 pp, clustered CI [-75.0, +37.5], permutation p 1.000\n")
        self.assertIn("- 4 cases; mean pass rate 0.625 -> 0.500; difference **-12.5 pp**", out)
        self.assertIn("- cases changed: 2  (improved 1, worsened 1)", out)
        self.assertIn("| a | 2 | 0.75 | 1.00 | +25 pp |", out)
        self.assertIn("| b | 2 | 0.50 | 0.00 | -50 pp |", out)
        self.assertIn("- 2: baseline 1/2, branch 2/2", out)
        self.assertIn("- 3: baseline 2/2, branch 0/2", out)
        self.assertIn("- discordant +1/-1; exact p = **1.000**", out)
        self.assertIn("- baseline: rep 1 3 passes, rep 2 2 passes, delta -1", out)
        self.assertIn("- branch: rep 1 2 passes, rep 2 2 passes, delta +0", out)

    def test_paired_split_reads_only_that_split(self):
        base, branch = self.pair()
        out = self.main("--baseline", base, "--branch", branch, "--split", "test")
        self.assertIn("# test split only (2 cases)", out)
        self.assertIn("- 2 cases; mean pass rate 0.000 -> 0.000; difference **+0.0 pp**", out)
        self.assertIn("family-clustered bootstrap 95% CI **[+0.0, +0.0] pp**", out)
        self.assertNotIn("| a |", out)
        self.assertNotIn("WARNING", out)

    def test_paired_split_stops_when_either_run_has_no_sample_in_it(self):
        base = self.run_dir("base", [row(3, 1, True)])
        branch = self.run_dir("branch", [row(1, 1, True)])
        for runs in ((base, branch), (branch, base)):
            with self.subTest(runs=runs), self.assertRaisesRegex(SystemExit, "no samples for this split"):
                self.main("--baseline", runs[0], "--branch", runs[1], "--split", "test")

    def test_a_rep_a_case_lacks_counts_as_a_failure_in_the_noise_floor(self):
        rows = [row(1, 1, True), row(1, 2, True), row(2, 1, True), row(3, 2, False)]
        paired = self.main("--baseline", self.run_dir("base", rows), "--branch", self.run_dir("branch", rows))
        self.assertIn("- baseline: rep 1 2 passes, rep 2 1 passes, delta -1", paired)
        single = self.main("--single", self.run_dir("run", rows))
        self.assertIn("- rep 1 2 passes, rep 2 1 passes, delta -1", single)

    def test_a_prespecified_case_missing_from_one_run_only_is_named(self):
        base = self.run_dir("base", [row(c, r, True) for c in (1, 2) for r in (1, 2)])
        branch = self.run_dir("branch", [row(c, r, True) for c in (1,) for r in (1, 2)])
        out = self.main("--baseline", base, "--branch", branch, "--prespecified", "2")
        self.assertIn("- 2: missing from a run", out)

    def test_paired_split_without_samples_stops(self):
        base = self.run_dir("base", [row(1, 1, True)])
        branch = self.run_dir("branch", [row(1, 1, True)])
        with self.assertRaisesRegex(SystemExit, "no samples for this split"):
            self.main("--baseline", base, "--branch", branch, "--split", "test")

    def test_prespecified_counts_discordant_cases_and_names_a_missing_one(self):
        base, branch = self.pair()
        out = self.main("--baseline", base, "--branch", branch, "--prespecified", "1, 3,9")
        self.assertIn("- 1: baseline 0/2, branch 2/2", out)
        self.assertIn("- 3: baseline 0/2, branch 0/2", out)
        self.assertIn("- 9: missing from a run", out)
        self.assertIn("- discordant +1/-0; exact p = **1.000**", out)

    def test_out_writes_the_headline(self):
        base, branch = self.pair()
        report = self.dir / "report.md"
        out = self.main("--baseline", base, "--branch", branch, "--out", str(report))
        self.assertIn(f"wrote {report}", out)
        self.assertRegex(report.read_text(),
                         r"^mean difference \+50\.0 pp, clustered CI \[\+0\.0, \+100\.0\], "
                         r"permutation p \d\.\d{3}\n$")

    def test_manifest_warns_on_mixed_models_case_set_and_short_reps(self):
        base = self.run_dir("base", [row(1, 1, True), row(1, 2, True, model="other"), row(2, 1, False)])
        branch = self.run_dir("branch", [row(c, r, True) for c in (1, 2, 3, 4) for r in (1, 2)])
        out = self.main("--baseline", base, "--branch", branch)
        self.assertIn("- **baseline**: 3 samples, 2 cases, models {'m': 2, 'other': 1}", out)
        self.assertIn("WARNING: mixed model families in one run", out)
        self.assertIn("WARNING: case set differs by 2 ids from the case file.", out)
        self.assertIn("WARNING: 1 cases have fewer reps than the run's maximum.", out)
        self.assertIn("- 2 cases;", out)

    def test_needs_single_or_both_runs(self):
        base, _ = self.pair()
        with self.assertRaisesRegex(SystemExit, "give --single, or both --baseline and --branch"):
            self.main("--baseline", base)

    def test_single_describes_one_run(self):
        _, branch = self.pair()
        out = self.main("--single", branch)
        self.assertIn("## Manifest\n", out)
        self.assertIn("- 4 cases, mean **0.500** (4/8 samples)", out)
        self.assertIn("| a | 2 | 1.00 | 0 |", out)
        self.assertIn("| b | 2 | 0.00 | 2 |", out)
        self.assertIn("- rep 1 2 passes, rep 2 2 passes, delta +0", out)
        self.assertIn("- median 20, mean 20", out)

    def test_single_split_reads_only_that_split(self):
        _, branch = self.pair()
        out = self.main("--single", branch, "--split", "train")
        self.assertIn("## Manifest (train split)", out)
        self.assertIn("- 2 cases, mean **1.000** (4/4 samples), family-clustered 95% CI **[1.000, 1.000]**", out)
        self.assertNotIn("| b |", out)

    def test_single_split_without_samples_stops(self):
        run = self.run_dir("run", [row(1, 1, True)])
        with self.assertRaisesRegex(SystemExit, "no samples for this split in that run"):
            self.main("--single", run, "--split", "test")


class Bootstrap(unittest.TestCase):
    def test_clustered_interval_brackets_the_values(self):
        lo, hi = analysis.boot_clustered({"1": 0.0, "2": 1.0, "3": 0.5}, {"1": "a", "2": "a", "3": "b"}, n=200)
        self.assertLessEqual(0.0, lo)
        self.assertLessEqual(lo, hi)
        self.assertLessEqual(hi, 1.0)

    def test_constant_values_give_a_point_interval(self):
        self.assertEqual(analysis.boot_clustered({"1": 0.25, "2": 0.25}, {}, n=50), (0.25, 0.25))


class Tests(unittest.TestCase):
    def test_mcnemar_is_the_exact_two_sided_binomial(self):
        self.assertEqual(analysis.mcnemar(0, 5), 0.0625)
        self.assertEqual(analysis.mcnemar(5, 0), 0.0625)
        self.assertEqual(analysis.mcnemar(1, 5), 0.21875)
        self.assertEqual(analysis.mcnemar(0, 1), 1.0)
        self.assertEqual(analysis.mcnemar(3, 3), 1.0)
        self.assertEqual(analysis.mcnemar(0, 0), 1.0)

    def test_the_permutation_p_is_the_share_of_sign_flips_at_least_as_extreme(self):
        # Three equal differences: only the two uniform sign patterns of eight reach the observed mean.
        self.assertAlmostEqual(analysis.perm_p({"1": 1, "2": 1, "3": 1}, n=20000), 0.25, delta=0.02)
        self.assertAlmostEqual(analysis.perm_p({"1": 0.5, "2": -0.5}, n=20000), 1.0, delta=0.0001)

    def test_no_difference_cannot_be_extreme(self):
        self.assertEqual(analysis.perm_p({"1": 0, "2": 0}, n=100), 1.0)

    def test_an_effect_no_flip_matches_has_the_smallest_p_the_flips_allow(self):
        self.assertEqual(analysis.perm_p({str(i): 1 for i in range(20)}, n=1000), 1 / 1001)

    def test_the_interval_cuts_the_bootstrap_at_its_2_5_and_97_5_percentiles(self):
        values = {str(i): i / 39 for i in range(40)}
        lo, hi = analysis.boot_clustered(values, {k: k for k in values})
        self.assertGreater(lo, 0.38)
        self.assertLess(lo, 0.47)
        self.assertGreater(hi, 0.53)
        self.assertLess(hi, 0.62)


if __name__ == "__main__":
    unittest.main()
