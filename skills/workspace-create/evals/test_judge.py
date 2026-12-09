"""judge.py through its command line, the judge model faked: `python3 -m unittest test_judge`."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import judge


class Judge(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def write_jsonl(self, name, rows):
        p = self.dir / name
        p.write_text("".join(json.dumps(r) + "\n" for r in rows))
        return str(p)

    def main(self, *args):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["judge.py", *args]), contextlib.redirect_stdout(out):
            judge.main()
        return out.getvalue()


class Sheet(Judge):
    def setUp(self):
        super().setUp()
        cases = [{"id": i, "family": f, "prompt": f"do {i}", "expectations": [f"rule {i}"]}
                 for i, f in ((1, "a"), (2, "a"), (3, "a"), (4, "b"))]
        self.cases = self.dir / "cases.json"
        self.cases.write_text(json.dumps({"evals": cases}))
        self.run_ = self.dir / "run"
        (self.run_ / "traces").mkdir(parents=True)
        rows = [{"prompt_id": str(i), "rep": rep, "grade": rep == 1, "explanation": f"why {i}"}
                for i in (1, 2, 3, 4) for rep in (1, 2)]
        (self.run_ / "results.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        for i in (1, 2, 4):  # case 3 has no trace of its first rep
            for rep in (1, 2):
                trace = [{"role": "user", "content": f"rep{rep}"}]
                (self.run_ / "traces" / f"{i}_rep{rep}.json").write_text(json.dumps(trace))
        (self.run_ / "traces" / "3_rep2.json").write_text("[]")

    def sheet(self, n):
        out = self.dir / "sheet.jsonl"
        printed = self.main("sheet", "--run", str(self.run_), "--cases", str(self.cases), "--n", str(n),
                            "--out", str(out))
        return printed, [json.loads(line) for line in out.read_text().splitlines()]

    def test_samples_the_first_rep_one_per_family_in_turn(self):
        printed, rows = self.sheet(2)
        self.assertIn(f"2 trajectories -> {self.dir / 'sheet.jsonl'}", printed)
        self.assertEqual(sorted(r["family"] for r in rows), ["a", "b"])
        self.assertIn(4, [r["id"] for r in rows])
        for r in rows:
            self.assertEqual(r["trace"], [{"role": "user", "content": "rep1"}])
            self.assertEqual(r["expectations"], [f"rule {r['id']}"])
            self.assertTrue(r["grader_says"])
            self.assertIsNone(r["label"])

    def test_n_smaller_than_the_families_caps_the_sheet(self):
        printed, rows = self.sheet(1)
        self.assertEqual(len(rows), 1)
        self.assertIn(" 1 trajectories -> ", f" {printed}")

    def test_takes_every_traced_case_when_n_exceeds_them(self):
        _, rows = self.sheet(10)
        self.assertEqual([r["id"] for r in rows], [1, 2, 4])


class Score(Judge):
    def score(self, rows, replies):
        sheet = self.write_jsonl("sheet.jsonl", rows)
        prompts = []

        async def generate(prompt):
            prompts.append(prompt)
            return SimpleNamespace(completion=replies[len(prompts) - 1])

        out = self.dir / "pred.jsonl"
        fake = SimpleNamespace(get_model=lambda name: SimpleNamespace(generate=generate))
        with mock.patch.dict(sys.modules, {"inspect_ai.model": fake}):
            printed = self.main("score", "--run", str(self.dir), "--sheet", sheet, "--out", str(out),
                                "--model", "fake/m")
        self.assertIn(f"verdicts -> {out}", printed)
        return prompts, [json.loads(line) for line in out.read_text().splitlines()]

    def test_judges_each_row_against_its_own_expectations(self):
        rows = [{"id": 9001, "family": "mined", "prompt": "ship it", "expected_output": "dispatches",
                 "expectations": ["no git push by the lead"],
                 "trace": [{"role": "tool_call", "name": "bash", "content": "{\"command\": \"git push\"}"}]},
                {"id": 9002, "family": "mined", "prompt": "hi", "expected_output": "", "expectations": ["says hi"],
                 "trace": []}]
        prompts, preds = self.score(rows, ['{"criteria": [], "pass": false}', "no verdict"])
        self.assertIn("Case prompt: ship it", prompts[0])
        self.assertIn("Expected behaviour: dispatches", prompts[0])
        self.assertIn("- no git push by the lead", prompts[0])
        self.assertIn("- bash: {\"command\": \"git push\"}", prompts[0])
        self.assertEqual([(p["id"], p["family"], p["judge"], p["model"]) for p in preds],
                         [(9001, "mined", False, "fake/m"), (9002, "mined", None, "fake/m")])
        self.assertEqual(preds[1]["why"], "no JSON in judge reply")


class Agree(Judge):
    def test_reports_agreement_kappa_and_families_over_the_overlap(self):
        labels = self.write_jsonl("labels.jsonl", [
            {"id": 1, "label": True}, {"id": 2, "label": True}, {"id": 3, "label": False}, {"id": 4, "label": False},
            {"id": 5, "label": None}])
        preds = self.write_jsonl("pred.jsonl", [
            {"id": 1, "family": "a", "judge": True}, {"id": 2, "family": "a", "judge": False},
            {"id": 3, "family": "b", "judge": False}, {"id": 4, "family": "b", "judge": False},
            {"id": 5, "family": "b", "judge": True}, {"id": 6, "family": "b", "judge": None}])
        out = self.main("agree", "--labels", labels, "--predictions", preds)
        self.assertEqual(out.splitlines(), [
            "cases 4  agreement 0.75  kappa 0.50",
            "  judge said pass on 1/4; human said pass on 2/4",
            f"  {'a':18s} n= 2 agreement 0.50",
            f"  {'b':18s} n= 2 agreement 1.00",
        ])

    def test_stops_without_overlap(self):
        labels = self.write_jsonl("labels.jsonl", [{"id": 1, "label": True}])
        preds = self.write_jsonl("pred.jsonl", [{"id": 1, "family": "a", "judge": None}])
        with self.assertRaisesRegex(SystemExit, "no overlap"):
            self.main("agree", "--labels", labels, "--predictions", preds)


class Parts(unittest.TestCase):
    def test_trace_text_reads_the_runner_trace(self):
        trace = [{"role": "system", "content": "skill"}, {"role": "user", "content": "go"},
                 {"role": "tool_call", "name": "bash", "content": "x" * 700},
                 {"role": "tool_result", "name": "bash", "content": "y" * 300},
                 {"role": "assistant", "content": "done"}]
        self.assertEqual(judge.trace_text(trace).splitlines(),
                         ["- bash: " + "x" * 600, "  -> " + "y" * 200, "- reply: done"])
        self.assertEqual(judge.trace_text([{"role": "user", "content": "go"}]), "(no tool calls, no reply)")

    def test_criteria_prefers_rubric_then_expectations_then_expected_output(self):
        self.assertEqual(judge.criteria({"rubric": ["r"], "expectations": ["e"]}), ["r"])
        self.assertEqual(judge.criteria({"expectations": ["e"], "expected_output": "o"}), ["e"])
        self.assertEqual(judge.criteria({"expected_output": "o"}), ["o"])

    def test_parse_verdict_keeps_a_boolean_pass(self):
        self.assertIs(judge.parse_verdict('Verdict: {"criteria": [], "pass": true} ok')["pass"], True)
        self.assertIs(judge.parse_verdict('{"pass": false}')["pass"], False)

    def test_parse_verdict_without_a_boolean_pass_is_no_verdict(self):
        for reply in ("no json here", '{"pass": tru', '{"criteria": []}', '{"pass": "false"}', '{"pass": 1}'):
            with self.subTest(reply=reply):
                v = judge.parse_verdict(reply)
                self.assertIsNone(v["pass"])
                self.assertTrue(v["error"])

    def test_kappa(self):
        self.assertEqual(judge.kappa([], []), 0.0)
        self.assertEqual(judge.kappa([True, True], [True, True]), 0.0)
        self.assertEqual(judge.kappa([True, False], [True, False]), 1.0)
        self.assertEqual(judge.kappa([True, False], [False, True]), -1.0)


if __name__ == "__main__":
    unittest.main()
