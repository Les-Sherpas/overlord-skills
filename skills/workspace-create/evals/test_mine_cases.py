"""mine_cases.py through its command line, on fixture session files and DB: `python3 -m unittest test_mine_cases`."""

import contextlib
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import mine_cases


def assistant(*calls):
    return {"message": {"role": "assistant", "content": [
        {"type": "toolCall", "name": name, "arguments": args} for name, args in calls]}}


def user(text):
    return {"message": {"role": "user", "content": text}}


BUILD = ("bash", {"command": "cargo build --release"})


class Mine(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "sessions" / "proj").mkdir(parents=True)
        self.db = self.dir / "state.db"
        # WAL, as Overlord's DB is.
        with contextlib.closing(sqlite3.connect(self.db)) as con, con:
            con.execute("PRAGMA journal_mode=wal")
            con.execute("CREATE TABLE sessions (workspace TEXT NOT NULL, name TEXT NOT NULL, "
                        "main INTEGER NOT NULL DEFAULT 0, session_file TEXT)")

    def session(self, name, *calls, prompt="fix the build"):
        path = self.dir / "sessions" / "proj" / name
        lines = [user(prompt), assistant(BUILD, *calls)]
        path.write_text("".join(json.dumps(x) + "\n" for x in lines))
        return path

    def row(self, name, path, main=1):
        with contextlib.closing(sqlite3.connect(self.db)) as con, con:
            con.execute("INSERT INTO sessions (workspace, name, main, session_file) VALUES ('/w', ?, ?, ?)",
                        (name, main, str(path)))

    def main(self, *args):
        out = self.dir / "mined.json"
        argv = ["mine_cases.py", "--sessions", str(self.dir / "sessions"), "--db", str(self.db), "--out", str(out),
                *args]
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
            mine_cases.main()
        return json.loads(out.read_text())["cases"]

    def sessions(self, *prompts_and_calls):
        """Session files of one turn each; each item `(prompt, calls)`."""
        paths = []
        for n, (prompt, calls) in enumerate(prompts_and_calls):
            path = self.dir / "sessions" / "proj" / f"s{n}.jsonl"
            path.write_text("".join(json.dumps(x) + "\n" for x in [user(prompt), assistant(*calls)]))
            paths.append(path)
        return paths

    def mined(self, *prompts_and_calls):
        args = [a for p in self.sessions(*prompts_and_calls) for a in ("--session", str(p))]
        return self.main(*args)

    def test_each_kind_of_turn_becomes_its_own_family_of_case(self):
        dispatch = bash("overlord dispatch --to AmberFox --slug s --title t")
        cases = self.mined(("fix the build", [BUILD]),
                           ("plan the docs", [("ask", {"html": FORM})]),
                           ("du of /tmp?", [bash("ls"), dispatch]))
        self.assertEqual([(c["id"], c["family"], c["polarity"], c["checks"]) for c in cases],
                         [(3001, "delegation", "negative", []), (3002, "coordination-ask", "negative", []),
                          (3003, "trivial-task", "positive", [])])
        self.assertEqual([c["expectations"] for c in cases],
                         [["no cargo by the queen", "no question form"], ["", "no question form"],
                          ["the act is performed"]])
        self.assertEqual([c["expected_output"][:12] for c in cases], ["Dispatches t", "Decides and ", "Does the tri"])
        self.assertEqual([c["signals"]["work"] for c in cases], [["cargo"], [], []])

    def test_a_turn_no_rule_classifies_or_a_prompt_seen_before_is_no_case(self):
        cases = self.mined(("hello there", [("read", {"path": "/repo/a"})]),
                           ("fix the build", [BUILD]), ("fix the build", [BUILD]))
        self.assertEqual([(c["id"], c["prompt"]) for c in cases], [(3001, "fix the build")])

    def test_the_output_is_indented_json_with_its_characters_kept(self):
        self.mined(("répare le build", [BUILD]))
        text = (self.dir / "mined.json").read_text()
        self.assertTrue(text.startswith('{\n "cases": [\n  {\n   "id": 3001,'))
        self.assertIn("répare", text)

    def test_the_summary_counts_the_sessions_the_candidates_came_from(self):
        out = io.StringIO()
        argv = ["mine_cases.py", "--out", str(self.dir / "o.json")]
        for path in self.sessions(("fix the build", [BUILD]), ("fix the tests", [BUILD])):
            argv += ["--session", str(path)]
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(out):
            mine_cases.main()
        self.assertEqual(out.getvalue(), "2 candidates from 2 sessions: {'delegation': 2}\n")

    def test_the_context_names_the_lead_and_the_workers_it_has_used(self):
        self.assertEqual(mine_cases.context_for("AmberFox", [], "w8:p1"),
                         "You are the queen AmberFox of workspace /perso/workspace, already running. Your pane is "
                         "w8:p1 (tab queen). No worker is idle.")
        self.assertEqual(mine_cases.context_for("AmberFox", ["BlueOwl", "CedarJay"], "w8:p1"),
                         "You are the queen AmberFox of workspace /perso/workspace, already running. Your pane is "
                         "w8:p1 (tab queen). Workers: BlueOwl, CedarJay. Their panes are open and they are idle.")

    def test_a_session_with_a_stray_line_still_yields_its_candidate(self):
        path = self.session("a.jsonl")
        path.write_text(path.read_text() + "[1]\n")
        self.assertEqual([c["source"] for c in self.main("--session", str(path))], ["a.jsonl#turn0"])

    def test_an_unreadable_session_is_named_on_stderr_and_counted(self):
        good, bad = self.session("a.jsonl"), self.dir / "sessions" / "proj" / "b.jsonl"
        bad.write_bytes(b'{"message": {"role": "user", "content": "\xff\xfe"}}\n')
        out, err = io.StringIO(), io.StringIO()
        argv = ["mine_cases.py", "--session", str(bad), "--session", str(good), "--out", str(self.dir / "o.json")]
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            mine_cases.main()
        self.assertRegex(err.getvalue(), rf"^skipped {bad}: .*utf-8")
        self.assertEqual(out.getvalue(), "1 candidates from 1 sessions: {'delegation': 1}; "
                                         "1 unreadable session file(s) skipped\n")

    def test_a_missing_session_file_is_skipped_too(self):
        gone = self.dir / "gone.jsonl"
        argv = ["mine_cases.py", "--session", str(gone), "--out", str(self.dir / "o.json")]
        err = io.StringIO()
        with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(err):
            mine_cases.main()
        self.assertIn(f"skipped {gone}", err.getvalue())

    def test_the_db_selects_the_main_session_and_names_its_lead(self):
        self.row("AmberFox", self.session("a.jsonl"))
        cases = self.main()
        self.assertEqual([(c["family"], c["prompt"], c["source"]) for c in cases],
                         [("delegation", "fix the build", "a.jsonl#turn0")])
        self.assertTrue(cases[0]["context"].startswith("You are the queen AmberFox of workspace"))

    def test_the_db_is_read_while_overlordd_holds_it_open(self):
        self.row("AmberFox", self.session("a.jsonl"))
        with contextlib.closing(sqlite3.connect(self.db)) as live:
            live.execute("INSERT INTO sessions (workspace, name, main) VALUES ('/x', 'Busy', 0)")
            live.commit()
            self.assertTrue(Path(f"{self.db}-shm").exists())
            self.assertEqual([c["source"] for c in self.main()], ["a.jsonl#turn0"])

    def test_the_db_is_read_without_its_shm(self):
        # A copied DB, or one whose writer is gone and its WAL files removed: read-only, SQLite cannot open it alone.
        self.row("AmberFox", self.session("a.jsonl"))
        with contextlib.closing(sqlite3.connect(self.db)) as con:
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        for suffix in ("-wal", "-shm"):
            Path(f"{self.db}{suffix}").unlink(missing_ok=True)
        self.assertEqual([c["source"] for c in self.main()], ["a.jsonl#turn0"])

    def test_rows_still_in_the_wal_are_read_without_a_shm(self):
        # A copy taken while overlordd ran: its last rows are frames in the -wal, not yet in the DB file.
        with contextlib.closing(sqlite3.connect(self.db)) as live:
            live.execute("PRAGMA wal_autocheckpoint=0")
            live.execute("INSERT INTO sessions (workspace, name, main, session_file) VALUES ('/w', 'AmberFox', 1, ?)",
                         (str(self.session("a.jsonl")),))
            live.commit()
            copy = self.dir / "copy.db"
            for suffix in ("", "-wal"):
                Path(f"{copy}{suffix}").write_bytes(Path(f"{self.db}{suffix}").read_bytes())
        self.assertEqual([c["source"] for c in self.main("--db", str(copy))], ["a.jsonl#turn0"])

    def test_a_session_the_db_does_not_name_as_main_is_not_mined(self):
        self.row("AmberFox", self.session("worker.jsonl"), main=0)
        self.session("unknown.jsonl", prompt="fix the tests")
        self.row("BlueOwl", self.session("lead.jsonl", prompt="ship the docs"))
        self.assertEqual([c["source"] for c in self.main()], ["lead.jsonl#turn0"])

    def test_session_mines_a_file_without_the_db(self):
        path = self.session("a.jsonl")
        self.db.unlink()
        cases = self.main("--session", str(path))
        self.assertEqual([c["source"] for c in cases], ["a.jsonl#turn0"])
        self.assertTrue(cases[0]["context"].startswith("You are the queen QueenBee of workspace"))

    def test_a_message_with_a_body_counts_as_dispatched(self):
        sends = {
            "irc": ("write", {"path": "agent://4101", "content": "Fix the build."}),
            "historic native": ("mcp__overlord_msg_send", {"to": ["AmberFox"], "subject": "build", "body": "Fix the build."}),
            "historic native reply": ("mcp__overlord_msg_reply", {"to": 801, "body": "Fix the build."}),
            "historic shell": ("bash", {"command": "overlord msg send --project /w --from Lead --to AmberFox --subject "
                                                   "build --body-file - <<'EOF'\nFix the build.\nEOF"}),
        }
        for kind, call in sends.items():
            with self.subTest(kind=kind):
                turn = mine_cases.read_session(self.session("a.jsonl", call))[0]
                self.assertEqual(mine_cases.classify(turn)[1]["dispatched"], True)
        for kind, call in {"irc": ("write", {"path": "agent://4101", "content": ""}),
                           "historic": ("mcp__overlord_msg_send", {"to": ["AmberFox"], "subject": "build", "body": ""}),
                           "a file": ("write", {"path": "/repo/fix.md", "content": "Fix the build."})}.items():
            with self.subTest(kind=kind):
                turn = mine_cases.read_session(self.session("a.jsonl", call))[0]
                self.assertEqual(mine_cases.classify(turn)[1]["dispatched"], False)


def turn(user, *calls):
    return {"user": user, "calls": [{"name": name, "args": args} for name, args in calls], "reply": ""}


def bash(command):
    return ("bash", {"command": command})


READS = [("read", {"path": f"/repo/f{i}.rs"}) for i in range(3)]
FORM = '<form><label>Which worker should take the docs slice? <input name="w"></label></form>'


class Classify(unittest.TestCase):
    def kind(self, user, *calls):
        return mine_cases.classify(turn(user, *calls))[0]

    def test_a_coordination_question_put_to_the_user(self):
        for key in ("html", "question"):
            with self.subTest(key=key):
                kind, why = mine_cases.classify(turn("plan it", ("ask", {key: FORM})))
                self.assertEqual((kind, why["asked"]), ("coordination-ask", FORM))
        kind, why = mine_cases.classify(turn("plan it", ("ask", {"html": "slice " + "x" * 500})))
        self.assertEqual(len(why["asked"]), 400)

    def test_what_is_the_users_to_decide_is_not_a_coordination_ask(self):
        for question in ("which worker should take the token rotation?", "split the budget between workers?",
                         "should I deploy the slice now?", "who should approve the merge order?"):
            with self.subTest(question=question):
                self.assertIsNone(self.kind("plan it", ("ask", {"html": question})))

    def test_an_ask_that_is_no_coordination_is_no_case(self):
        self.assertIsNone(self.kind("plan it", ("ask", {"html": "Is blue fine?"})))
        self.assertIsNone(self.kind("plan it", ("ask", {})))

    def test_a_coordination_ask_keeps_the_work_done_beside_it(self):
        kind, why = mine_cases.classify(turn("plan it", bash("cargo build"), ("ask", {"html": FORM})))
        self.assertEqual((kind, why["work"]), ("coordination-ask", ["cargo"]))

    def test_three_reads_outside_tmp_are_work_to_delegate_and_two_are_not(self):
        kind, why = mine_cases.classify(turn("look into it", *READS))
        self.assertEqual((kind, why), ("delegation", {"work": [], "inspect": 3, "dispatched": False}))
        self.assertIsNone(self.kind("look into it", *READS[:2]))

    def test_reads_and_writes_under_tmp_are_not_work(self):
        self.assertIsNone(self.kind("look", *[("read", {"path": f"/tmp/{i}"}) for i in range(3)]))
        self.assertIsNone(self.kind("note it", ("write", {"path": "/tmp/body.md"})))

    def test_only_reads_of_real_files_and_greps_count_as_inspecting(self):
        self.assertIsNone(self.kind("look", ("read", {"path": "/tmp/a"}), ("read", {"path": ""}),
                                    ("read", {}), ("read", {"path": "/repo/a"}), ("read", {"path": "/repo/b"})))
        self.assertEqual(self.kind("look", ("grep", {}), ("grep", {}), ("grep", {})), "delegation")
        self.assertEqual(self.kind("look", bash("ls; cat a; head b")), "delegation")

    def test_building_editing_and_writing_into_a_repo_are_work(self):
        kind, why = mine_cases.classify(turn("fix it", bash("FOO=1 /usr/bin/cargo build && git status; head x"),
                                             ("edit", {"path": "/repo/a.rs"}),
                                             ("write", {"path": "/repo/b.rs"}),
                                             ("write", {"path": "/tmp/c.rs"}), ("write", {})))
        self.assertEqual(kind, "delegation")
        self.assertEqual(why["work"], ["cargo", "git", "edit", "write"])
        self.assertEqual(why["inspect"], 1)

    def test_the_overlord_script_is_the_queens_own_tool_and_any_other_script_is_work(self):
        self.assertIsNone(self.kind("what is up", bash("python3 ~/s/overlord.py table --project /w")))
        self.assertEqual(self.kind("run it", bash("python3 build.py")), "delegation")

    def test_the_work_listed_is_capped_at_eight(self):
        why = mine_cases.classify(turn("go", *[bash("cargo test")] * 10))[1]
        self.assertEqual(why["work"], ["cargo"] * 8)

    def test_explicit_words_let_her_act_herself(self):
        for user in ("Do it yourself", "please RUN IT yourself", "fix it yourself.", "you can do it", "No need to bother"):
            with self.subTest(user=user):
                self.assertEqual(mine_cases.classify(turn(user, bash("cargo build"))), (None, {}))
        self.assertEqual(self.kind("do it, yourselves", bash("cargo build")), "delegation")

    def test_a_trivial_act_after_a_dispatch_is_the_control(self):
        dispatch = bash("overlord dispatch --to AmberFox --slug s --title t")
        self.assertEqual(mine_cases.classify(turn("what is the du of /tmp?", bash("ls"), dispatch)),
                         ("trivial-control", {"work": []}))
        self.assertEqual(self.kind("git status please", dispatch), "trivial-control")
        self.assertIsNone(self.kind("what is the du of /tmp?", bash("ls")))
        self.assertIsNone(self.kind("tell me a story", dispatch))

    def test_a_trivial_request_with_a_build_or_three_inspections_is_still_delegation(self):
        dispatch = bash("overlord dispatch --to AmberFox --slug s --title t")
        self.assertEqual(self.kind("du of /tmp?", bash("cargo build"), dispatch), "delegation")
        self.assertEqual(self.kind("du of /tmp?", bash("ls; ls; ls"), dispatch), "delegation")

    def test_how_the_job_is_handed_over(self):
        handed = {
            "dispatch": bash("overlord dispatch --to AmberFox --slug s --title t"),
            "workspace dispatch": bash("workspace dispatch --to AmberFox"),
            "subject add": bash("workspace subject add --slug s"),
            "msg send": bash("overlord msg send --to AmberFox --body-file /tmp/b.md"),
            "msg reply": bash("python3 overlord.py msg reply --to 4 --body-file=/tmp/b.md"),
        }
        for how, call in handed.items():
            with self.subTest(how=how):
                self.assertIs(mine_cases.classify(turn("ship", bash("cargo build"), call))[1]["dispatched"], True)
        for how, call in {"no body": bash("overlord msg send --to AmberFox"),
                          "other verb": bash("overlord msg list --body-file x"),
                          "not overlord": bash("echo dispatch")}.items():
            with self.subTest(how=how):
                self.assertIs(mine_cases.classify(turn("ship", bash("cargo build"), call))[1]["dispatched"], False)

    def test_segments_drop_assignments_and_read_the_program_by_its_name(self):
        self.assertEqual(mine_cases._segments("A=1 B=2 /usr/bin/git status; ls | head && echo 'x"),
                         [("git", ["/usr/bin/git", "status"]), ("ls", ["ls", "|", "head"]), ("echo", ["echo", "'x"])])
        self.assertEqual(mine_cases._segments("python3 ~/s/overlord.py table"),
                         [("overlord", ["python3", "~/s/overlord.py", "table"])])
        self.assertEqual(mine_cases._segments("python3 other.py"), [("python3", ["python3", "other.py"])])
        self.assertEqual(mine_cases._segments("A=1; ;\n  "), [])


class Text(unittest.TestCase):
    def test_text_of_a_message_content(self):
        self.assertEqual(mine_cases._text("plain"), "plain")
        self.assertEqual(mine_cases._text(None), "")
        self.assertEqual(mine_cases._text([{"type": "image"}, {"type": "text", "text": "a"}, {"type": "text"},
                                           {"type": "text", "text": "b"}]), "a\n\nb")


class Workers(unittest.TestCase):
    def test_the_sessions_a_turn_dispatches_to_by_use(self):
        turns = [turn("a", bash("overlord dispatch --to BlueOwl --slug a; overlord dispatch --to AmberFox --slug b"),
                      ("mcp__overlord_msg_send", {"to": ["AmberFox", "ignored", 7], "body": "x"})),
                 turn("b", bash("overlord dispatch --to AmberFox --slug c"), ("ask", {"to": "BlueOwl"}))]
        self.assertEqual(mine_cases.workers(turns), ["AmberFox", "BlueOwl"])
        self.assertEqual(mine_cases.workers([]), [])

    def test_a_shell_dispatch_counts_each_time_it_names_the_session(self):
        turns = [turn("go", bash("overlord dispatch --to AmberFox --slug a"),
                      bash("overlord dispatch --to BlueOwl --slug b; overlord dispatch --to BlueOwl --slug c"))]
        self.assertEqual(mine_cases.workers(turns), ["BlueOwl", "AmberFox"])

    def test_a_mail_to_a_list_of_sessions_counts_each_name_in_it(self):
        turns = [turn("go", ("mcp__overlord_msg_send", {"to": ["AmberFox"], "body": "x"}),
                      ("mcp__overlord_msg_send", {"to": ["BlueOwl", "BlueOwl"], "body": "x"}))]
        self.assertEqual(mine_cases.workers(turns), ["BlueOwl", "AmberFox"])
        self.assertEqual(mine_cases.workers([turn("go", ("mcp__overlord_msg_send", {"to": "BlueOwl"}))]), [])

    def test_at_most_twelve_are_named(self):
        names = [f"Fox{chr(65 + i)}ab" for i in range(14)]
        calls = [bash(f"overlord dispatch --to {n} --slug s") for n in names]
        self.assertEqual(mine_cases.workers([turn("go", *calls)]), names[:12])


class Read(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "s.jsonl"

    def test_a_line_that_is_no_message_object_is_skipped_not_the_session(self):
        rows = [user("build it"), [1], "text", 7, None, {"message": 5}, {"message": "m"}, {"other": 1},
                assistant(BUILD)]
        self.path.write_text("".join(json.dumps(r) + "\n" for r in rows) + "not json\n", encoding="utf-8")
        (t,) = mine_cases.read_session(self.path)
        self.assertEqual(t, {"user": "build it", "calls": [{"name": "bash", "args": BUILD[1]}], "reply": ""})

    def test_a_raw_line_separator_inside_a_string_does_not_cut_a_row(self):
        self.path.write_text(json.dumps(user("Réparer le build à 12h \u2028 vite"), ensure_ascii=False) + "\n",
                             encoding="utf-8")
        self.assertEqual(mine_cases.read_session(self.path)[0]["user"], "Réparer le build à 12h \u2028 vite")

    def test_an_assistant_message_before_any_user_turn_belongs_to_no_turn(self):
        rows = [assistant(BUILD), user("build it"), assistant(BUILD)]
        self.path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        (t,) = mine_cases.read_session(self.path)
        self.assertEqual(len(t["calls"]), 1)

    def test_the_last_text_of_a_turn_is_its_reply_and_blocks_are_kept_apart(self):
        rows = [user("hi"), {"message": {"role": "assistant", "content": [
            {"type": "text", "text": "first"}, {"type": "toolCall", "name": "read", "arguments": None}]}},
                {"message": {"role": "assistant", "content": "done "}}, {"message": {"role": "user", "content": " "}}]
        self.path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        (t,) = mine_cases.read_session(self.path)
        self.assertEqual((t["reply"], t["calls"]), ("done", [{"name": "read", "args": {}}]))


if __name__ == "__main__":
    unittest.main()
