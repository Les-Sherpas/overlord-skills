"""ratchet_run.py with Inspect's eval faked: `python3 -m unittest test_ratchet_run` (needs inspect-ai)."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from inspect_ai.model import ChatMessageAssistant, ChatMessageSystem, ChatMessageTool, ChatMessageUser
from inspect_ai.tool import ToolCall

import ratchet_run

CASES = [{"id": i, "family": f"fam{i}", "polarity": "negative", "prompt": f"prompt {i}", "expected_output": "x"}
         for i in (1, 2, 3, 4, 5, 6)]
MESSAGES = [ChatMessageSystem(content="skill"), ChatMessageUser(content="prompt 1"),
            ChatMessageAssistant(content="", tool_calls=[ToolCall(id="c1", function="bash",
                                                                  arguments={"command": "overlord table"})]),
            ChatMessageTool(content="| slug |", function="bash", tool_call_id="c1"),
            ChatMessageAssistant(content="Déjà fait.")]


def score(value, why):
    return {"rules": SimpleNamespace(value=value, explanation=why)}


def usage(i, o, cached):
    return SimpleNamespace(input_tokens=i, output_tokens=o, input_tokens_cache_read=cached)


def sample(case):
    """What Inspect returns per case: 1 passes, 2 errors, 3 has no `rules` score, 4 fails on a limit, 6 passes with no
    recorded time."""
    cid = case["id"]
    s = SimpleNamespace(id=cid, error=None, scores={}, model_usage={}, metadata={"case": case}, limit=None,
                        output=None, total_time=None, messages=[])
    if cid == 1:
        s.scores = score("C", "all checks hold")
        s.model_usage = {"openrouter/m": usage(100, 20, None)}
        s.output = SimpleNamespace(model="served/m")
        s.total_time = 1.234
        s.messages = MESSAGES
    elif cid == 2:
        s.error = SimpleNamespace(message="boom " * 200)
    elif cid == 4:
        s.scores = score("I", "missing call")
        s.model_usage = {"openrouter/m": usage(50, 5, 7)}
        s.limit = SimpleNamespace(type="message")
        s.total_time = 2.0
    elif cid == 6:
        s.scores = score("C", "all checks hold")
        s.model_usage = {"openrouter/m": usage(10, 2, None)}
    return s


class Run(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.cases = self.dir / "cases.json"
        self.cases.write_text(json.dumps({"evals": CASES}))
        self.out = self.dir / "run"
        self.evals = []
        self.kwargs = {}

    def fake_eval(self, task, **kw):
        cases = [s.metadata["case"] for s in task.dataset]
        self.evals.append([c["id"] for c in cases])
        self.assertEqual(kw["log_dir"], str(self.out / "inspect"))
        self.kwargs = kw
        return [SimpleNamespace(samples=[sample(c) for c in cases])]

    def main(self, *args):
        argv = ["ratchet_run.py", "--out", str(self.out), "--cases", str(self.cases), *args]
        with mock.patch.object(sys, "argv", argv), mock.patch.object(ratchet_run, "inspect_eval", self.fake_eval):
            ratchet_run.main()

    def jsonl(self, name):
        return [json.loads(line) for line in (self.out / name).read_text(encoding="utf-8").split("\n") if line]

    def test_writes_rows_errors_and_traces_per_rep(self):
        self.main("--reps", "2", "--ids", "1,2,3,4")
        self.assertEqual(self.evals, [[1, 2, 3, 4], [1, 2, 3, 4]])
        rows = self.jsonl("results.jsonl")
        self.assertEqual([(r["prompt_id"], r["rep"]) for r in rows], [("1", 1), ("4", 1), ("1", 2), ("4", 2)])
        self.assertEqual(rows[0], {
            "prompt_id": "1", "rep": 1, "prompt": "prompt 1", "tags": ["fam1", "negative"], "grade": True,
            "explanation": "all checks hold", "status": "ok", "model": "served/m",
            "usage": {"input_tokens": 100, "output_tokens": 20, "cache_read_tokens": 0}, "latency_s": 1.23})
        self.assertEqual(rows[2], {**rows[0], "rep": 2})
        self.assertEqual((rows[1]["grade"], rows[1]["status"], rows[1]["model"], rows[1]["usage"]),
                         (False, "truncated", "openrouter/m",
                          {"input_tokens": 50, "output_tokens": 5, "cache_read_tokens": 7}))
        errors = self.jsonl("errors.jsonl")
        self.assertEqual([(e["prompt_id"], e["rep"], e["class"]) for e in errors],
                         [("2", 1, "sample_error"), ("3", 1, "sample_error"),
                          ("2", 2, "sample_error"), ("3", 2, "sample_error")])
        self.assertEqual(len(errors[0]["error"]), 500)
        self.assertEqual(errors[1]["error"], "no score")
        self.assertEqual(sorted(p.name for p in (self.out / "traces").iterdir()),
                         ["1_rep1.json", "1_rep2.json", "4_rep1.json", "4_rep2.json"])
        self.assertEqual(json.loads((self.out / "traces" / "1_rep1.json").read_text()), [
            {"role": "system", "content": "skill"},
            {"role": "user", "content": "prompt 1"},
            {"role": "tool_call", "name": "bash", "content": '{"command": "overlord table"}'},
            {"role": "tool_result", "name": "bash", "content": "| slug |"},
            {"role": "assistant", "content": "Déjà fait."},
        ])

    def test_an_errored_sample_does_not_abort_the_rep_and_is_retried(self):
        self.main("--reps", "1", "--ids", "1")
        self.assertIs(self.kwargs["fail_on_error"], False)
        self.assertEqual(self.kwargs["retry_on_error"], 2)
        self.assertEqual(self.kwargs["max_connections"], 8)
        self.main("--reps", "1", "--ids", "4", "--max-connections", "3")
        self.assertEqual(self.kwargs["max_connections"], 3)

    def test_a_sample_with_no_recorded_time_takes_the_time_the_run_took(self):
        self.main("--reps", "1", "--ids", "6")
        (row,) = self.jsonl("results.jsonl")
        self.assertGreaterEqual(row["latency_s"], 0)
        self.assertLess(row["latency_s"], 60)
        self.assertEqual(row["usage"], {"input_tokens": 10, "output_tokens": 2, "cache_read_tokens": 0})

    def test_resumes_past_a_line_separator_in_a_row(self):
        self.out.mkdir()
        rows = [{"prompt_id": "1", "rep": 1, "explanation": "one\u2028two\u2029three\x85four"},
                {"prompt_id": "4", "rep": 1, "prompt": "Ça"}]
        (self.out / "results.jsonl").write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n\n", encoding="utf-8")
        self.assertEqual(ratchet_run.done_slots(self.out), {("1", 1), ("4", 1)})

    def test_a_cases_file_with_a_bad_check_is_refused_before_any_model_call(self):
        bad = {**CASES[0], "checks": [{"max_calls": {"tool": "ask", "n": "2"}}]}
        self.cases.write_text(json.dumps({"evals": [bad]}))
        with self.assertRaisesRegex(ValueError, "case 1: max_calls: n must be an integer"):
            self.main("--reps", "1")
        self.assertEqual(self.evals, [])

    def test_rows_and_traces_keep_their_characters_and_traces_are_indented(self):
        self.cases.write_text(json.dumps({"evals": [{**CASES[0], "prompt": "répare le build"}]}))
        self.main("--reps", "1", "--ids", "1")
        self.assertIn("répare le build", (self.out / "results.jsonl").read_text(encoding="utf-8"))
        trace = (self.out / "traces" / "1_rep1.json").read_text(encoding="utf-8")
        self.assertTrue(trace.startswith('[\n {\n  "role": "system"'))
        self.assertIn("Déjà fait.", trace)

    def test_a_tool_call_in_a_trace_keeps_its_characters(self):
        call = ToolCall(id="c1", function="bash", arguments={"command": "echo é"})
        s = SimpleNamespace(messages=[ChatMessageAssistant(content="", tool_calls=[call])])
        self.assertEqual(ratchet_run.trace(s), [{"role": "tool_call", "name": "bash", "content": '{"command": "echo é"}'}])

    def test_the_output_directory_is_required(self):
        with mock.patch.object(sys, "argv", ["ratchet_run.py"]), contextlib.redirect_stderr(io.StringIO()), \
                self.assertRaises(SystemExit) as raised:
            ratchet_run.main()
        self.assertEqual(raised.exception.code, 2)

    def test_no_results_yet_is_no_slot_done(self):
        self.assertEqual(ratchet_run.done_slots(self.out), set())

    def test_resumes_on_case_and_rep(self):
        self.main("--reps", "1", "--ids", "1,4")
        self.main("--reps", "2", "--ids", "1,4,5")
        self.assertEqual(self.evals, [[1, 4], [5], [1, 4, 5]])
        self.assertEqual([(r["prompt_id"], r["rep"]) for r in self.jsonl("results.jsonl")],
                         [("1", 1), ("4", 1), ("1", 2), ("4", 2)])
        self.main("--reps", "2", "--ids", "1,4")
        self.assertEqual(len(self.evals), 3)

    def test_no_traces(self):
        self.main("--reps", "1", "--ids", "1", "--no-traces")
        self.assertEqual(len(self.jsonl("results.jsonl")), 1)
        self.assertEqual(list((self.out / "traces").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
