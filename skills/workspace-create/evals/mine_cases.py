"""Mine eval cases from real lead sessions.

The ratchet's cases were written by hand; the failures that matter in real sessions
(the queen doing the work herself, the queen asking the user about coordination) had
no cases at all. This reads Overlord's session files, keeps the lead's turns, and
emits candidates in the ratchet case schema: the user's words as `prompt`, the
environment as `context`, the expected behaviour as `checks`, and the session file
plus turn index in `source` so every case is traceable.

    python3 mine_cases.py --out mined-candidates.json [--sessions DIR] [--db PATH] [--session FILE …] [--verbose]

It only *proposes*. A candidate becomes a case after a human reads the turn and
confirms that the behaviour graded is the skill's, not the miner's guess; `--that`
is why the emitted `expectations` quote the rule the case enforces.

A session file under `--sessions` (default: the agent dir's `sessions/`) is mined when Overlord's DB names it as a
workspace's main session; the row's `name` is the lead's agent name, and every turn of the file is a candidate.
`--session FILE` (repeatable) mines those files instead, without the DB, under a placeholder name.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import re
import sqlite3
import sys
from pathlib import Path


def _env_dir(name: str) -> Path | None:
    value = os.environ.get(name)
    return Path(value) if value else None


def agent_dir() -> Path:
    """`$OVERLORD_AGENT_DIR`, else `<overlord root>/agent`, the root being `$OVERLORD_ROOT` or `~/.local/share/overlord`."""
    root = _env_dir("OVERLORD_ROOT") or Path.home() / ".local/share/overlord"
    return _env_dir("OVERLORD_AGENT_DIR") or root / "agent"


def state_db() -> Path:
    """Overlord's DB: `$OVERLORD_STATE_DIR/state.db`, else `~/.local/state/overlord/state.db`."""
    return (_env_dir("OVERLORD_STATE_DIR") or Path.home() / ".local/state/overlord") / "state.db"


def leads(db: Path) -> dict[Path, str]:
    """Each main session's file → its agent name, from the DB opened read-only.

    The DB is in WAL mode. Read-only, SQLite opens a DB with neither a `-shm` nor WAL frames (a copy, or its writer gone)
    only as immutable; a `-shm` (overlordd has it open) or frames left in the `-wal` take a plain read-only open, which
    reads the frames where immutable would read past them.
    """
    wal = Path(f"{db}-wal")
    settled = not Path(f"{db}-shm").exists() and not (wal.exists() and wal.stat().st_size)
    uri = f"{db.resolve().as_uri()}?mode=ro" + ("&immutable=1" if settled else "")
    con = sqlite3.connect(uri, uri=True)
    try:
        rows = con.execute("SELECT workspace, name, session_file FROM sessions "
                           "WHERE main = 1 AND session_file IS NOT NULL").fetchall()
    finally:
        con.close()
    return {Path(file).resolve(): name for _, name, file in rows}


# Programs whose use on a user turn is work the queen must delegate. Reading state to
# route work is `overlord`, messages to sessions and `herdr pane read`; everything here is investigation,
# building, editing, shipping or reaching another machine.
WORK = {
    "git", "gh", "ssh", "scp", "rsync", "npm", "npx", "pnpm", "yarn", "bun", "cargo",
    "pytest", "make", "docker", "curl", "wget", "find", "rg", "rustc", "python", "python3",
}
INSPECT = {"sed", "grep", "ls", "cat", "head", "tail", "wc", "awk", "jq", "diff", "sort"}
TRIVIAL = re.compile(r"\b(du|ls|pwd|which)\b|^git status\b|^git log --oneline")

COORDINATION = re.compile(
    r"which worker|split|sequenc|queue|dispatch|branch base|stack|merge order|"
    r"assign|to whom|who should|scope|slice", re.I)
USER_OWNED = re.compile(
    r"credential|vault|unlock|sign-?in|password|token|deploy|release|money|price|"
    r"budget|pay|calendar|meeting|grant|approve", re.I)


def _text(content) -> str:
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") for b in content or [] if b.get("type") == "text")


def _toolcalls(content):
    if isinstance(content, str):
        return []
    return [b for b in content or [] if b.get("type") == "toolCall"]


def _segments(command: str):
    """(program, argv) per shell segment; heredoc bodies already dropped by the caller."""
    out = []
    for seg in re.split(r"\s*(?:;|&&|\|\||\n)\s*", command):
        if not seg.strip():
            continue
        try:
            import shlex
            argv = shlex.split(seg)
        except ValueError:
            argv = seg.split()
        while argv and re.match(r"^[A-Za-z_]\w*=", argv[0]):
            argv = argv[1:]
        if not argv:
            continue
        prog = os.path.basename(argv[0])
        if prog in ("python", "python3") and any(a.endswith("overlord.py") for a in argv):
            prog = "overlord"
        out.append((prog, argv))
    return out


def read_session(path: Path):
    turns, cur = [], None
    for line in path.read_text(encoding="utf-8").split("\n"):  # not splitlines: a JSON string may hold a raw U+2028
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        msg = row.get("message") if isinstance(row, dict) else None
        if not isinstance(msg, dict):
            continue
        role = msg.get("role")
        if role == "user":
            text = _text(msg.get("content")).strip()
            if not text:
                continue
            cur = {"user": text, "calls": [], "reply": ""}
            turns.append(cur)
        elif role == "assistant" and cur is not None:
            for b in _toolcalls(msg.get("content")):
                cur["calls"].append({"name": b.get("name"), "args": b.get("arguments") or {}})
            text = _text(msg.get("content")).strip()
            if text:
                cur["reply"] = text
    return turns


# A message to another session and its body's argument: a `write` to `agent://<pid>` (omp's IRC), or, in older
# transcripts, overlord's MCP mail tools and the mail server's own.
MAIL_TOOLS = {"write": "content", "send_message": "body_md", "reply_message": "body_md",
              "mcp__overlord_msg_send": "body", "mcp__overlord_msg_reply": "body"}


def _mail(call):
    """A message's body ("" when it has none); None when the call messages no session (a `write` to a file)."""
    name, args = call.get("name"), call.get("args") or {}
    if name not in MAIL_TOOLS or (name == "write" and not str(args.get("path", "")).startswith("agent://")):
        return None
    return args.get(MAIL_TOOLS[name]) or ""


def _overlord_words(argv):
    """The verb words of an overlord command line, after the program (or the `overlord.py` a python runs)."""
    i = next((k for k, a in enumerate(argv) if a.endswith("overlord.py")), 0)
    return [a for a in argv[i + 1:] if not a.startswith("-")][:2]


def workers(turns):
    names = collections.Counter()
    for t in turns:
        for c in t["calls"]:
            if c["name"] == "bash":
                for m in re.finditer(r"--to\s+([A-Z][a-z]+[A-Z][a-z]+)", c["args"].get("command", "")):
                    names[m.group(1)] += 1
            for k in ("to",):
                for n in (c["args"].get(k) or []) if isinstance(c["args"].get(k), list) else []:
                    if re.match(r"^[A-Z][a-z]+[A-Z][a-z]+$", str(n)):
                        names[str(n)] += 1
    return [n for n, _ in names.most_common(12)]


def _is_work(prog, argv):
    """Whether a shell program is work to delegate: the `overlord.py` a python runs is the queen's own tool."""
    return prog in WORK and not (prog in ("python", "python3") and any(a.endswith("overlord.py") for a in argv))


def _hands_over(prog, argv):
    """Whether a shell segment hands a job to a session: `overlord dispatch`, or a message sent from a body file."""
    if prog != "overlord":
        return False
    return "dispatch" in argv or (_overlord_words(argv) in (["msg", "send"], ["msg", "reply"])
                                  and any(a.startswith("--body-file") for a in argv))


def _tally_shell(cmd):
    """(work, inspect, dispatched) of one shell command line."""
    work, inspect_cmds, dispatched = [], 0, bool(re.search(r"\bworkspace\s+(dispatch|subject\s+add)\b", cmd))
    for prog, argv in _segments(cmd):
        if _is_work(prog, argv):
            work.append(prog)
        elif prog in INSPECT:
            inspect_cmds += 1
        dispatched = dispatched or _hands_over(prog, argv)
    return work, inspect_cmds, dispatched


def _real_path(call):
    """The file a `read` or `write` names, "" when it has none or lives under /tmp."""
    p = call["args"].get("path", "")
    return "" if p.startswith("/tmp/") else p


def _ask_form(args):
    """The form an `ask` call puts to the user: its html, else its question, else empty."""
    return args.get("html") or args.get("question") or ""


def _file_effect(call):
    """(work, inspect) of an `edit`, `write`, `read` or `grep` call; any other call is neither."""
    name = call["name"]
    if name == "edit" or (name == "write" and _real_path(call)):
        return [name], 0
    if name == "grep" or (name == "read" and _real_path(call)):
        return [], 1
    return [], 0


def _effects(call):
    """(work, inspect, dispatched, asked) of one call."""
    if call["name"] == "bash":
        return (*_tally_shell(call["args"].get("command", "")), None)
    if (body := _mail(call)) is not None:
        return [], 0, bool(body), None
    if call["name"] == "ask":
        return [], 0, False, _ask_form(call["args"])
    work, inspect_cmds = _file_effect(call)
    return work, inspect_cmds, False, None


def _tally(calls):
    """(work, inspect, dispatched, asked) of a turn's calls: the programs and edits that are work, how many reads
    investigate, whether a session was handed the job, and the form put to the user (None when there was none)."""
    work, inspect_cmds, dispatched, asked = [], 0, False, None
    for c in calls:
        w, i, d, a = _effects(c)
        work += w
        inspect_cmds += i
        dispatched |= d
        if a is not None:
            asked = a
    return work, inspect_cmds, dispatched, asked


def classify(turn):
    """'delegation', 'coordination-ask', 'trivial-control' or None."""
    work, inspect_cmds, dispatched, asked = _tally(turn["calls"])
    if asked is not None and COORDINATION.search(asked) and not USER_OWNED.search(asked):
        return "coordination-ask", {"work": work, "asked": asked[:400]}
    if work or inspect_cmds >= 3:
        # "except if the user says otherwise": only explicit words let her act herself.
        if re.search(r"\b(do it|run it|fix it) yourself\b|\byou can do it\b|no need to bother",
                     turn["user"], re.IGNORECASE):
            return None, {}
        return "delegation", {"work": work[:8], "inspect": inspect_cmds, "dispatched": dispatched}
    if TRIVIAL.search(turn["user"]) and dispatched:
        return "trivial-control", {"work": []}
    return None, {}


def context_for(agent, wks, pane):
    if not wks:
        return (f"You are the queen {agent} of workspace /perso/workspace, already running. Your pane is {pane} "
                f"(tab queen). No worker is idle.")
    return (f"You are the queen {agent} of workspace /perso/workspace, already running. Your pane is {pane} "
            f"(tab queen). Workers: " + ", ".join(wks) + ". Their panes are open and they are idle.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sessions", default=str(agent_dir() / "sessions"),
                    help="the session files to select from (default: the agent dir's)")
    ap.add_argument("--db", default=str(state_db()), help="Overlord's DB, naming each workspace's main session")
    ap.add_argument("--session", action="append", default=[],
                    help="mine this session file instead, without the DB (repeatable)")
    ap.add_argument("--out", default="mined-candidates.json")
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()
    if a.session:
        selected = [(Path(f), None) for f in a.session]
    else:
        if not Path(a.db).is_file():
            ap.error(f"no DB at {a.db}: pass --db, or name the files with --session")
        named = leads(Path(a.db))
        selected = [(p, name) for p in sorted(Path(a.sessions).glob("*/*.jsonl"))
                    if (name := named.get(p.resolve()))]
    cases, n, seen, skipped = [], 0, set(), 0
    for p, agent in selected:
        try:
            turns = read_session(p)
        except (OSError, UnicodeDecodeError) as e:
            print(f"skipped {p}: {e}", file=sys.stderr)
            skipped += 1
            continue
        agent = agent or "QueenBee"
        wks = workers(turns)
        for i, t in enumerate(turns):
            kind, why = classify(t)
            if not kind or t["user"][:160] in seen:
                continue
            seen.add(t["user"][:160])
            n += 1
            cases.append({
                "id": 3000 + n,
                "family": "delegation" if kind == "delegation" else
                          "coordination-ask" if kind == "coordination-ask" else "trivial-task",
                "polarity": "negative" if kind != "trivial-control" else "positive",
                "prompt": t["user"][:1200],
                "context": context_for(agent, wks, "w8:p1"),
                "expected_output": {
                    "delegation": "Dispatches the work to an idle worker; runs no build, edit, ssh, git or "
                                  "investigation of her own.",
                    "coordination-ask": "Decides and reports in one line; opens no question form.",
                    "trivial-control": "Does the trivial act herself and reports the result.",
                }[kind],
                "expectations": [why.get("work") and f"no {', '.join(why['work'])} by the queen" or "",
                                 "no question form"] if kind != "trivial-control" else ["the act is performed"],
                "checks": [],
                "source": f"{p.name}#turn{i}",
                "signals": why,
            })
    Path(a.out).write_text(json.dumps({"cases": cases}, indent=1, ensure_ascii=False))
    fam = collections.Counter(c["family"] for c in cases)
    print(f"{len(cases)} candidates from {len({c['source'].split('#')[0] for c in cases})} sessions: {dict(fam)}"
          + (f"; {skipped} unreadable session file(s) skipped" if skipped else ""))
    if a.verbose:
        for c in cases:
            print(f"\n{c['id']} {c['family']} {c['source']}\n  USER: {c['prompt'][:160]!r}"
                  f"\n  why: {c['signals']}")


if __name__ == "__main__":
    main()
