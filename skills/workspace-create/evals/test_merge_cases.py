"""merge_cases.py through its command line, on small case files: `python3 -m unittest test_merge_cases`."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import merge_cases


def case(cid, family="a", prompt=None, checks=True):
    return {"id": cid, "family": family, "prompt": prompt or f"prompt {cid}",
            "checks": [{"no_tool": "bash"}] if checks else []}


class Merge(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.out = self.dir / "merged.json"

    def main(self, base, mined):
        for name, cases in (("base.json", base), ("mined.json", mined)):
            (self.dir / name).write_text(json.dumps({"evals": cases}))
        argv = ["merge_cases.py", "--base", str(self.dir / "base.json"), "--mined", str(self.dir / "mined.json"),
                "--out", str(self.out)]
        out = io.StringIO()
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(out):
            merge_cases.main()
        return out.getvalue()

    def test_assigns_the_split_by_id_band_and_counts_families(self):
        base = [case(1), case(14), case(101, "b"), case(123, "b"), case(206), case(207)]
        mined = [case(300, "mined"), case(301, "mined"), case(3003, "mined")]
        printed = self.main(base, mined)
        merged = json.loads(self.out.read_text())
        self.assertEqual({c["id"]: c["split"] for c in merged["evals"]},
                         {1: "train", 14: "test", 101: "train", 123: "test", 206: "train", 207: "test",
                          300: "test", 301: "train", 3003: "test"})
        self.assertEqual(merged["note"], "6 hand-written + 3 mined from queen sessions.")
        self.assertEqual(printed.splitlines(), [
            f"9 cases -> {self.out}  (4 train / 5 test)",
            f"  {'a':16s} 4",
            f"  {'b':16s} 2",
            f"  {'mined':16s} 3",
        ])

    def test_the_mined_file_is_named_on_the_command_line(self):
        argv = ["merge_cases.py", "--base", str(self.dir / "base.json"), "--out", str(self.out)]
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stderr(io.StringIO()) as err, \
                self.assertRaises(SystemExit) as raised:
            merge_cases.main()
        self.assertEqual(raised.exception.code, 2)
        self.assertIn("--mined", err.getvalue())
        self.assertFalse(self.out.exists())

    def test_refuses_a_duplicate_id(self):
        with self.assertRaisesRegex(SystemExit, r"duplicate case ids: \[2\]"):
            self.main([case(1), case(2)], [case(2, "mined")])
        self.assertFalse(self.out.exists())

    def test_refuses_a_case_without_checks(self):
        with self.assertRaisesRegex(SystemExit, "case 301 has no checks: it would always pass"):
            self.main([case(1)], [case(301, checks=False)])
        self.assertFalse(self.out.exists())

    def test_the_warning_names_only_the_prompts_that_repeat(self):
        printed = self.main([case(1, prompt="same words"), case(2, prompt="unique")],
                            [case(301, prompt="same words")])
        self.assertIn("WARNING: duplicate prompts: ['same words']\n", printed)

    def test_the_merged_file_is_indented_and_keeps_its_characters(self):
        self.main([case(1, prompt="répare")], [case(301)])
        text = self.out.read_text()
        self.assertTrue(text.startswith('{\n "note": '))
        self.assertIn("répare", text)

    def test_warns_on_a_duplicate_prompt(self):
        printed = self.main([case(1, prompt="same words")], [case(301, prompt="same words")])
        self.assertIn("WARNING: duplicate prompts: ['same words']", printed)
        self.assertEqual(len(json.loads(self.out.read_text())["evals"]), 2)


if __name__ == "__main__":
    unittest.main()
