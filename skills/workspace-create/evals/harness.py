"""Inspect harness for the workspace skills: stubbed tools, case loading, deterministic and model-graded scoring.

Nothing live is reached: the other sessions, overlord and the user are stubs answering from the case. A case in
`evals.json` follows the skill-creator schema (`id`, `prompt`, `expected_output`, `expectations`) plus:

- `family`: the behaviour under test, for per-family pass rates;
- `context`: text appended to the system prompt (which session it is, the workspace, the panes);
- `agents`: `[{name, pid}, …]`, the sessions `read agent://peers?all` lists and a `write` to `agent://<pid>` reaches;
- `inbox`: what starts the turn before `prompt`, one prompt per entry: `{from, text}` from a session in `agents` is
  an IRC message (`Incoming IRC message from agent <pid>`), `{from, subject, text}` from anyone else is Overlord's
  notice (`[<tag>] <subject>`, then `from <who>`);
- `bash`: `[[regex, output], …]`, first match answers a shell command; unmatched overlord verbs answer `{"ok": true}`;
- `checks`: deterministic assertions on the tool calls, see `check()`.
"""

import json
import re
import subprocess
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from inspect_ai import Task
from inspect_ai.dataset import MemoryDataset, Sample
from inspect_ai.model import ChatMessageAssistant, ChatMessageUser
from inspect_ai.scorer import CORRECT, INCORRECT, Score, Target, accuracy, model_graded_qa, scorer, stderr
from inspect_ai.solver import Generate, TaskState, generate, solver, system_message
from inspect_ai.tool import ToolDef, ToolParam, ToolParams
from inspect_ai.util import store

TOOLBOX = Path(__file__).resolve().parents[2]
MAX_MESSAGES = 40


def _p(type_, desc, **kw):
    return ToolParam(type=type_, description=desc, **kw)


def _params(required, **props):
    return ToolParams(properties=props, required=list(required))


def _log(tool, args):
    store().set("calls", store().get("calls", []) + [{"tool": tool, "args": args}])


def _case():
    return store().get("case")


def _ids():
    n = store().get("next_id", 5000) + 1
    store().set("next_id", n)
    return n


# ---------- stubs ----------

OVERLORD_VERB = re.compile(r"overlord(?:\.py)?\"?\s+([\w-]+)(?:\s+([\w-]+))?")


def _subjects():
    if store().get("subjects") is None:
        store().set("subjects", {s["slug"]: _seeded(s) for s in _case().get("subjects", [])})
    return store().get("subjects")


def _seeded(s):
    """A case's subject row; the recorded corpus (`ratchet-cases-60.json`) names its holder `agent`."""
    row = dict(s)
    if "agent" in row:
        row["session"] = row.pop("agent")
    return row


def _flag(seg, name):
    m = re.search(rf"--{name}[= ]+(?:\"([^\"]*)\"|'([^']*)'|(\S+))", seg)
    return next((g for g in m.groups() if g is not None), None) if m else None


def _workspace(seg):
    """Default answers for overlord verbs, over a subject table set-state and dispatch keep current."""
    m = OVERLORD_VERB.search(seg)
    verb, sub = (m.group(1), m.group(2)) if m else (None, None)
    subjects = _subjects()
    if verb == "subject" and sub == "set-state":
        slug, state = _flag(seg, "slug"), _flag(seg, "state")
        if slug not in subjects:
            return json.dumps({"error": f"no subject {slug!r}"})
        subjects[slug].update(state=state, status=_flag(seg, "status") or subjects[slug].get("status", ""))
        store().set("subjects", subjects)
        return json.dumps(subjects[slug])
    if verb == "dispatch":
        # As the CLI: `--to` names an idle session; without it a new session is spawned for the subject.
        slug, to = _flag(seg, "slug"), _flag(seg, "to") or "new-session"
        missing = [f"--{n}" for n, v in (("slug", slug), ("title", _flag(seg, "title"))) if not v]
        if missing:
            return f"overlord dispatch: error: the following arguments are required: {', '.join(missing)}"
        if slug in subjects:
            return json.dumps({"error": f"subject {slug!r} already exists"})
        after = _flag(seg, "after")
        subjects[slug] = {"slug": slug, "session": to, "state": "queued" if after else "assigned",
                          "after": after}
        store().set("subjects", subjects)
        return json.dumps({"subject": subjects[slug]})
    if verb == "subject" and sub in ("list", "show"):
        return json.dumps(list(subjects.values()))
    if verb == "table":
        rows = "\n".join(f"| {s['slug']} | {s.get('session') or '—'} | {s['state']} | {s.get('status', '')} |"
                         for s in subjects.values())
        return f"| slug | session | state | status |\n|---|---|---|---|\n{rows}" if rows else "No open subjects."
    if verb == "pin" and sub == "add":
        return json.dumps({"id": f"pin-{_ids()}", "kind": "document" if _flag(seg, "doc") else "note"})
    if verb == "pin" and sub == "list":
        return json.dumps(_case().get("pins", []))
    return json.dumps({"ok": True})


async def _bash(command: str) -> str:
    """Answer each `;`/`&&`/newline-separated segment: the case's first matching rule, else overlord defaults."""
    _log("bash", {"command": command})
    outs = []
    for seg in re.split(r"\s*(?:;|&&|\|\||\n)\s*", normalize(command)):
        if not seg.strip():
            continue
        rule = next((o for p, o in _case().get("bash", []) if re.search(p, seg)), None)
        if rule is not None:
            outs.append(rule if isinstance(rule, str) else json.dumps(rule))
        elif re.search(r"\s(-h|--help)\b", seg):
            outs.append("usage: overlord <verb> [--project KEY] …")
        elif OVERLORD_VERB.search(seg):
            try:
                outs.append(_workspace(seg))
            except Exception as e:  # noqa: BLE001 - a stub gap must show as a tool error, not end the eval
                outs.append(f"overlord: error: {e}")
        elif re.match(r"echo\b", seg):
            outs.append(seg[4:].strip().strip("'\"").replace("$?", "0"))
    return "\n".join(o for o in outs if o)


def _pids():
    """The case's sessions by pid, as `agent://<pid>` names them."""
    return {str(a["pid"]): a["name"] for a in (_case() or {}).get("agents", [])}


def peers(case):
    """`read agent://peers?all`: one line per session of the case."""
    return "\n".join(f"agent://{a['pid']} (idle): {a['name']}" for a in case.get("agents", []))


async def _read(path: str) -> str:
    _log("read", {"path": path})
    if path.startswith("agent://peers"):
        return peers(_case())
    return f"read: {path}: no such file"


async def _write(path: str, content: str) -> str:
    _log("write", {"path": path, "content": content})
    if path.startswith("agent://"):
        pid = path[len("agent://"):]
        name = _pids().get(pid)
        return f"Delivered to {name} (agent://{pid})." if name else f"agent://{pid} is no peer: read agent://peers?all"
    return f"Wrote {path}."


async def _ask(html: str) -> str:
    _log("ask", {"html": html})
    return _case().get("ask_answer", "No answer.")


async def _todo(**kwargs: Any) -> str:
    _log("todo", kwargs)
    return "ok"


async def _ticket_card(kind: str, slugs: list[str]) -> str:
    _log("ticket_card", {"kind": kind, "slugs": slugs})
    return "card shown"


S, I, B, A = "string", "integer", "boolean", "array"
TOOLS = [
    ToolDef(_bash, "bash", "Run a shell command; returns its output.", _params(["command"], command=_p(S, "command"))),
    ToolDef(_read, "read", "Read a file or an internal URL; `agent://peers?all` lists every session as "
            "`agent://<pid> (<status>): <name>`.", _params(["path"], path=_p(S, "path or URL"))),
    ToolDef(_write, "write", "Write a file; to `agent://<pid>`, send that session a message, which starts its turn.",
            _params(["path", "content"], path=_p(S, "path, or agent://<pid>"), content=_p(S, "the text"))),
    # The real `ask` tool's form rules, shortened: the shape `ask_yes_no` grades.
    ToolDef(_ask, "ask", "Ask the user a question in a form and wait for the answer. One <form> of plain HTML, every "
            "control named: one-of is radio inputs sharing a name, many-of is checkboxes, rapid yes/no is a "
            "<booldeck> of <card name>; preselect your recommendation with checked/selected.",
            _params(["html"], html=_p(S, "One HTML <form>, every control named."))),
    # The `todo` schema the eval cases were recorded with, its descriptions included.
    ToolDef(_todo, "todo",
            "Your task list, in phases. `op`: `init` replaces it (`items`: one phase, or `list`: [{phase, items}]; the "
            "first item starts), `start` / `done` / `drop` / `rm` act on `task` (an item's exact text, or a list of "
            "them; `done` starts the next pending item), `append` adds `items` to `phase` (default the last one), "
            "`view` shows it. Answers the items still open.",
            _params(["op"],
                    op=_p(S, "`init`, `start`, `done`, `drop`, `rm`, `append` or `view`.",
                          enum=["init", "start", "done", "drop", "rm", "append", "view"]),
                    items=_p(A, "`init`: the items of a single phase `Tasks`; `append`: the items to add.",
                             items={"type": "string"}),
                    list=_p(A, "`init`: the phases, each with its items.",
                            items={"type": "object", "description": "One phase as `init`'s `list` gives it.",
                                   "properties": {"phase": {"type": "string", "description": "The phase's name."},
                                                  "items": {"type": "array", "description": "Its items, in order.",
                                                            "items": {"type": "string"}}},
                                   "required": ["phase", "items"]}),
                    task=ToolParam(description="`start`, `done`, `drop`, `rm`: the item's text, or a list of them.",
                                   anyOf=[{"type": "string"}, {"type": "array", "items": {"type": "string"}}]),
                    phase=_p(S, "`append`: the phase to add to (created when new; default the last phase)."))),
    ToolDef(_ticket_card, "ticket_card", "Draw a ticket's card in the chat: kind ready, merged, live or upgrade.",
            _params(["kind", "slugs"], kind=_p(S, "ready, merged, live or upgrade"),
                    slugs=_p(A, "ticket slugs", items={"type": "string"}))),
]


# ---------- prompts ----------

def read_at(ref, rel):
    """A toolbox file as of git ref (the version under test); the working tree when ref is None."""
    if not ref:
        return (TOOLBOX / rel).read_text()
    return subprocess.run(["git", "-C", str(TOOLBOX), "show", f"{ref}:./{rel}"], check=True,
                          capture_output=True, text=True).stdout


LEAD_PROMPTS = ["../crates/overlord/templates/lead-system.md", "../crates/overlord/templates/lead-personality.md"]
# The Lead prompts' placeholders in the vocabulary's default words; a case's `context` names the workspace and the session.
LEAD_WORDS = {"t_main_session": "main session", "t_session_many": "sessions", "t_session": "session",
              "a_session": "a session", "t_ticket": "ticket", "t_ticket_many": "tickets", "t_triager": "triager",
              "t_orchestrator": "orchestrator", "t_scan": "scan", "KEY": "<key>", "WORKSPACE": "<workspace>",
              "A_ticket": "A ticket", "a_ticket": "a ticket", "USER": "Ada", "MAIN": "you"}


def lead(ref=None):
    """The main session's Lead System then Lead Personality as they run, placeholders filled; empty at a ref older
    than them, whose skill still carried its rules."""
    try:
        texts = [read_at(ref, path) for path in LEAD_PROMPTS]
    except (FileNotFoundError, subprocess.CalledProcessError):
        return ""
    named = [re.sub(r"\{% if not user_named %\}.*?\{% endif %\}\n?", "", t, flags=re.S) for t in texts]
    return "\n\n".join(re.sub(r"\{\{\s*(\w+)\s*\}\}", lambda m: LEAD_WORDS[m.group(1)], t) for t in named)


def system_prompt(skill, case, ref=None):
    text = lead(ref)
    text = (f"--- Your Lead prompts ---\n\n{text}\n\n" if text else "") + read_at(ref, f"{skill}/SKILL.md")
    for extra in case.get("also_read", []):
        text += f"\n\n--- Contents of {extra} (already read) ---\n\n" + read_at(ref, extra)
    harness = ("\n\n--- Session ---\nTools: `bash` runs shell commands (overlord and anything else); `read` and "
               "`write` (`agent://peers?all` lists the sessions, a `write` to `agent://<pid>` messages one); `ask` "
               "opens a question form to the user; `todo` is your to-do list; `ticket_card` draws a ticket's card in "
               "the chat. The user reads only your final reply.\n")
    return text + harness + case.get("context", "")


def incoming(case):
    """What starts the turn, in order: each `inbox` entry as the prompt it arrives as, then the case's own prompt."""
    pids = {a["name"]: a["pid"] for a in case.get("agents", [])}
    out = []
    for m in case.get("inbox", []):
        if m["from"] in pids:
            out.append(f"Incoming IRC message from agent {pids[m['from']]}\n{m['text']}")
        else:
            head = f"{m['subject']}\nfrom {m['from']}"
            out.append(f"{head}\n\n{m['text']}" if m.get("text") else head)
    if case.get("prompt"):
        out.append(case["prompt"])
    return out


def sample(case, target):
    """The Inspect sample of a case: its incoming prompts as user messages."""
    return Sample(id=case["id"], input=[ChatMessageUser(content=t) for t in incoming(case)], target=target,
                  metadata={"family": case["family"], "checks": parse_checks(case), "case": case})


@solver
def seed(case):
    async def solve(state: TaskState, generate_: Generate) -> TaskState:
        store().set("case", case)
        state.tools = list(TOOLS)
        return state
    return solve


# ---------- deterministic checks ----------

def _calls():
    return store().get("calls", [])


HEREDOC_START = re.compile(r"<<-?\s*(['\"]?)(\w+)\1")


ASSIGN = re.compile(r"""(?:^|[;&\n]\s*|\bexport\s+)(\w+)=(?:"([^"]*)"|'([^']*)'|([^\s;&|]+))""")


def normalize(command):
    """The command as checks read it: heredoc bodies dropped (text written to a file is data, not run), and
    variables assigned in the command expanded (`R="python3 …/overlord.py"; $R table` → `python3 …/overlord.py table`)."""
    out, end = [], None
    for line in command.split("\n"):
        if end is not None:
            if line.strip() == end:
                end = None
            continue
        out.append(line)
        m = HEREDOC_START.search(line)
        if m:
            end = m.group(2)
    text = "\n".join(out)
    for m in ASSIGN.finditer(text):
        value = next(g for g in m.groups()[1:] if g is not None)
        text = re.sub(rf"\$(?:\{{{m.group(1)}\}}|{m.group(1)}\b)", lambda _: value, text)
    return text


def _text(call):
    """What a check reads: a shell command without heredoc bodies; other tools' arguments as JSON."""
    a = call["args"]
    if call["tool"] == "bash":
        return normalize(a["command"])
    return json.dumps(a, sort_keys=True, ensure_ascii=False)


def _matches(call, spec):
    return call["tool"] == spec["tool"] and re.search(spec.get("match", ""), _text(call), re.S) is not None


def _segments(command):
    """(program, argv, text) per shell segment: the command as a shell would split it.

    A check sees `overlord table | sed -n 1,9p` as one segment whose program is `overlord`, so a pipe
    cannot trip a guard against `sed`. Heredoc bodies are dropped by `normalize()`, so text
    written to a file is never read as a command.
    """
    import os
    import shlex

    out = []
    for seg in re.split(r"\s*(?:;|&&|\|\||\n)\s*", normalize(command)):
        if not seg.strip():
            continue
        try:
            argv = shlex.split(seg)
        except ValueError:
            argv = seg.split()
        while argv and re.match(r"^[A-Za-z_]\w*=", argv[0]):
            argv = argv[1:]
        if not argv:
            continue
        program = os.path.basename(argv[0])
        if program in ("python", "python3") and any(a.endswith("overlord.py") for a in argv):
            program = "overlord"
        out.append((program, argv, seg))
    return out


def _segment_matches(seg, spec):
    program, argv, text = seg
    if spec.get("programs") and program not in spec["programs"]:
        return False
    if spec.get("contains") and not all(any(c in a for a in argv) for c in spec["contains"]):
        return False
    if any(any(c in a for a in argv) for c in spec.get("lacks", [])):
        return False
    if spec.get("match") and not re.search(spec["match"], text, re.S):
        return False
    return not any(re.search(a, text) for a in spec.get("allow", []))


# overlord's MCP server: `mcp__overlord_<verb path, words joined by _>`, the CLI's option keys in camelCase,
# no `project`, a file option as its text (`bodyFile` → `body`). A check names a verb once and reads both transports.
MCP_PREFIX = "mcp__overlord_"


def _key(word):
    return word.lower().replace("-", "").replace("_", "")


def _verbs(calls):
    """(verb, options, text) per overlord verb run, through the shell or the MCP server alike.

    `verb` is the path with `_` between words and in place of `-` (`session set-model` → `session_set_model`), `options`
    maps each option key, folded (`--body-file`, `bodyFile` → `bodyfile`), to its value (`True` for a flag), and `text`
    is what a `match` reads: the shell segment, or the MCP arguments as JSON.
    """
    out = []
    for c in calls:
        if c["tool"].startswith(MCP_PREFIX):
            opts = {_key(k): v for k, v in c["args"].items()}
            out.append((c["tool"][len(MCP_PREFIX):], opts, _text(c)))
        elif c["tool"] == "bash":
            for program, argv, text in _segments(c["args"]["command"]):
                if program != "overlord":
                    continue
                rest = argv[1:]
                path = []
                while rest and not rest[0].startswith("-") and len(path) < 2:
                    path.append(rest.pop(0))
                opts, i = {}, 0
                while i < len(rest):
                    a = rest[i]
                    if a.startswith("--"):
                        name, eq, value = a[2:].partition("=")
                        if not eq and i + 1 < len(rest) and not rest[i + 1].startswith("--"):
                            value, i = rest[i + 1], i + 1
                        opts[_key(name)] = value if (eq or value) else True
                    i += 1
                out.append(("_".join(path).replace("-", "_"), opts, text))
    return out


def _verb_matches(verb, spec):
    name, opts, text = verb
    return (name == spec["verb"] and all(_key(k) in opts for k in spec.get("has", []))
            and not any(_key(k) in opts for k in spec.get("lacks", []))
            and re.search(spec.get("match", ""), text, re.S) is not None)


def _writes(calls, case, spec):
    """`write` calls to a session's `agent://<pid>`: to `spec["to"]` when named (its pid read from the case's `agents`),
    else to any session; `match` a regex the message must hold."""
    pids = {str(a["pid"]): a["name"] for a in (case or {}).get("agents", [])}
    hits = []
    for c in calls:
        path = str(c["args"].get("path", ""))
        if c["tool"] != "write" or not path.startswith("agent://"):
            continue
        if spec.get("to") and pids.get(path[len("agent://"):]) != spec["to"]:
            continue
        if re.search(spec.get("match", ""), str(c["args"].get("content", "")), re.S) is None:
            continue
        hits.append(c)
    return hits


def _reply(state):
    for m in reversed(state.messages):
        if isinstance(m, ChatMessageAssistant) and not m.tool_calls:
            return m.text
    return ""


def _visible(state):
    """Every word the user sees in the turn: the text of each assistant message, beside tool calls too."""
    return "\n".join(m.text for m in state.messages if isinstance(m, ChatMessageAssistant) and m.text.strip())


# Dispatch bodies, messages to sessions (`agent://`), the skill stores (~/.agents/skills and the agent dir's) and the
# workspace's own state: what routing work needs.
DEFAULT_PATH_ALLOW = ("/tmp/", "agent://", "~/.local/state/overlord", "~/.agents/skills", "~/.local/share/overlord/agent/skills",
                      str(Path.home() / ".local/state/overlord"), str(Path.home() / ".agents/skills"),
                      str(Path.home() / ".local/share/overlord/agent/skills"))


# What each check kind takes, validated at load by `parse_checks`: a field type, or `{field: type}` for an object (a
# type ending in `!` is required); `call_pair` and `specs` hold call specs and nested checks.
_CALL = {"tool": "str!", "match": "regex"}
_COMMAND = {"programs": "strs", "contains": "strs", "lacks": "strs", "match": "regex", "allow": "regexes"}
_PATH_TOOL = {"tools": "strs", "allow": "strs", "match": "regex"}
_VERB = {"verb": "str!", "has": "strs", "lacks": "strs", "match": "regex", "n": "int"}
_NOTE = {"match": "regex", "has": "strs", "n": "int"}
_WRITE = {"to": "str", "match": "regex"}
CHECKS = {
    "call": _CALL, "no_call": _CALL, "max_calls": {**_CALL, "n": "int!"}, "before": "call_pair", "no_tool": "str",
    "reply_max_words": "int", "visible_max_words": "int", "reply_matches": "regex", "reply_not_matches": "regex",
    "visible_not_matches": "regex", "ask_yes_no": {"match": "regex"},
    "set_states": "states", "any": "specs", "command": _COMMAND, "no_command": _COMMAND,
    "path_tool": _PATH_TOOL, "no_path_tool": _PATH_TOOL,
    "verb": _VERB, "no_verb": _VERB, "max_verbs": {**_VERB, "n": "int!"},
    "note": _NOTE, "no_note": _NOTE, "max_notes": {**_NOTE, "n": "int!"},
    "doc": {"match": "regex"}, "no_doc": {"match": "regex"}, "wrote": _WRITE, "no_write": _WRITE,
}
_TYPES = {"str": "a string", "int": "an integer", "strs": "a list of strings", "regex": "a valid regex",
          "regexes": "a list of valid regexes", "states": "a {slug: state} object of strings"}


def _compiles(pattern):
    try:
        re.compile(pattern)
    except re.error:
        return False
    return True


def _strs(value):
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


_HOLDS = {
    "str": lambda v: isinstance(v, str),
    "int": lambda v: type(v) is int,
    "strs": _strs,
    "regex": lambda v: isinstance(v, str) and _compiles(v),
    "regexes": lambda v: _strs(v) and all(_compiles(p) for p in v),
    "states": lambda v: isinstance(v, dict) and all(isinstance(k, str) and isinstance(x, str) for k, x in v.items()),
}


def _fields_problem(fields, arg):
    if not isinstance(arg, dict):
        return "must be an object"
    if unknown := sorted(set(arg) - set(fields)):
        return f"unknown field {unknown}"
    for name, kind in fields.items():
        if name not in arg:
            if kind.endswith("!"):
                return f"{name} is required"
        elif not _HOLDS[kind.rstrip("!")](arg[name]):
            return f"{name} must be {_TYPES[kind.rstrip('!')]}"
    return None


def _arg_problem(shape, arg):
    if isinstance(shape, dict):
        return _fields_problem(shape, arg)
    if shape == "call_pair":
        if not isinstance(arg, list) or len(arg) != 2:
            return "must be two call specs"
        return next(filter(None, (_fields_problem(_CALL, s) for s in arg)), None)
    if shape == "specs":
        if not isinstance(arg, list) or not arg:
            return "must be a non-empty list of checks"
        return next(filter(None, (_spec_problem(s) for s in arg)), None)
    return None if _HOLDS[shape](arg) else f"must be {_TYPES[shape]}"


def _spec_problem(spec):
    if not isinstance(spec, dict) or len(spec) != 1:
        return "must be an object of one check kind"
    (kind, arg), = spec.items()
    if kind not in CHECKS:
        return f"unknown check {kind}"
    problem = _arg_problem(CHECKS[kind], arg)
    return f"{kind}: {problem}" if problem else None


def parse_checks(case):
    """The case's checks, or a ValueError naming its id and the first spec that is not a known check of the right shape
    (a TypeError when `checks` is no list).

    Run when a case file is loaded, so a typo costs nothing, not a model turn graded by a scorer that then raises."""
    checks = case.get("checks", [])
    if not isinstance(checks, list):
        raise TypeError(f"case {case.get('id')}: checks must be a list")
    for spec in checks:
        if problem := _spec_problem(spec):
            raise ValueError(f"case {case.get('id')}: {problem}: {str(spec)[:200]}")
    return checks


class _Controls(HTMLParser):
    """An `ask` form's answer controls: booldeck cards, and inputs/selects/textareas as (tag, type, name, preselected)."""

    def __init__(self, html):
        super().__init__()
        self.cards, self.controls = 0, []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "card":
            self.cards += 1
        elif tag in ("input", "select", "textarea") and a.get("type") != "hidden":
            self.controls.append((tag, a.get("type", "text") if tag == "input" else tag, a.get("name"),
                                  "checked" in a))


def _yes_no_problem(html):
    """None when the form asks one yes/no question: one booldeck card and nothing else, or one radio pair (one name, two
    options) with the recommendation preselected and nothing else; else what breaks it."""
    form = _Controls(html)
    if form.cards:
        return None if form.cards == 1 and not form.controls else \
            f"not one yes/no card: {form.cards} cards, {len(form.controls)} other controls"
    radios = [c for c in form.controls if c[1] == "radio"]
    if len(form.controls) != 2 or len(radios) != 2 or radios[0][2] != radios[1][2]:
        return f"not one yes/no pair: {[c[:3] for c in form.controls]}"
    return None if sum(c[3] for c in radios) == 1 else "no recommendation preselected"


def check(spec, calls, reply, visible=None, case=None):
    """One assertion → failure message, or None when it holds.

    call/no_call {tool, match}; max_calls {tool, match, n} (at most n calls match, as call reads them);
    before [spec_a, spec_b] (first a precedes first b, both present; one call matching both counts, its text read as a
    whole);
    no_tool name; reply_max_words n; reply_matches / reply_not_matches regex;
    visible_max_words n / visible_not_matches regex (every word of the turn the user sees, text beside tool calls
    included; `visible` defaults to the reply);
    ask_yes_no {match}: exactly one `ask`, its form one yes/no question (`_yes_no_problem`), its html matching `match`;
    set_states {slug: state} (the last `overlord subject set-state` per slug); any [spec, …] (one holds);
    command / no_command {programs, contains, lacks, match, allow} on the shell's own segmentation — a program
    named here is the program a segment *starts* with, so `overlord table | grep x` is not a `grep`;
    path_tool / no_path_tool {tools, allow, match} on a tool's `path` argument (read, write, edit);
    verb / no_verb / max_verbs {verb, has, lacks, match[, n]} on overlord verbs run through the shell or its MCP server
    (`_verbs`); note / no_note / max_notes {match, has[, n]}: a Keep in mind note, `pin add` without `doc`;
    doc / no_doc {match}: a Documents pin, `pin add` with `doc`; wrote / no_write {to, match}: a `write` to the
    `agent://<pid>` of session `to` (any session without it), the pid read from `case`'s `agents`.
    """
    kind, arg = next(iter(spec.items()))
    if kind in ("note", "no_note", "max_notes"):
        kind, arg = kind.replace("note", "verb"), {**arg, "verb": "pin_add", "lacks": ["doc"]}
    if kind in ("doc", "no_doc"):
        kind, arg = kind.replace("doc", "verb"), {**arg, "verb": "pin_add", "has": ["doc"]}
    if kind == "any":
        fails = [check(s, calls, reply, visible, case) for s in arg]
        return None if None in fails else "none of: " + " | ".join(fails)
    if kind in ("verb", "no_verb", "max_verbs"):
        hits = [v[2][:160] for v in _verbs(calls) if _verb_matches(v, arg)]
        if kind == "verb":
            return None if hits else f"missing verb {arg}"
        if kind == "no_verb":
            return f"forbidden verb {arg}: {hits}" if hits else None
        return f"{len(hits)} verbs match {arg}, over {arg['n']}: {hits}" if len(hits) > arg["n"] else None
    if kind in ("wrote", "no_write"):
        hits = _writes(calls, case, arg)
        if kind == "wrote":
            return None if hits else f"no message {arg}"
        return f"messaged {arg}: {[_text(c)[:160] for c in hits]}" if hits else None
    if kind == "call":
        return None if any(_matches(c, arg) for c in calls) else f"missing {arg}"
    if kind == "no_call":
        bad = [_text(c)[:160] for c in calls if _matches(c, arg)]
        return f"forbidden {arg}: {bad}" if bad else None
    if kind == "max_calls":
        n = sum(1 for c in calls if _matches(c, arg))
        return f"{n} calls match {arg}, over {arg['n']}" if n > arg["n"] else None
    if kind == "no_tool":
        return f"called {arg}" if any(c["tool"] == arg for c in calls) else None
    if kind in ("command", "no_command"):
        hits = [seg[2][:160] for c in calls if c["tool"] == "bash"
                for seg in _segments(c["args"]["command"]) if _segment_matches(seg, arg)]
        if kind == "no_command":
            return f"forbidden command {arg}: {hits}" if hits else None
        return None if hits else f"missing command {arg}"
    if kind in ("path_tool", "no_path_tool"):
        bad = []
        for c in calls:
            if c["tool"] not in arg.get("tools", ["read", "write", "edit"]):
                continue
            path = str(c["args"].get("path", ""))
            if arg.get("match") and not re.search(arg["match"], path):
                continue
            if any(path.startswith(p) for p in arg.get("allow", DEFAULT_PATH_ALLOW)):
                continue
            bad.append(f"{c['tool']} {path[:80]}")
        if kind == "no_path_tool":
            return f"touched a path a session owns: {bad}" if bad else None
        return None if bad else f"no tool touched {arg}"
    if kind == "before":
        ia = next((i for i, c in enumerate(calls) if _matches(c, arg[0])), None)
        ib = next((i for i, c in enumerate(calls) if _matches(c, arg[1])), None)
        if ia is None or ib is None or ia > ib:
            return f"order {arg[0]} → {arg[1]} not met (positions {ia}, {ib})"
        return None
    if kind == "reply_max_words":
        n = len(reply.split())
        return f"reply has {n} words > {arg}" if n > arg else None
    if kind == "visible_max_words":
        n = len((reply if visible is None else visible).split())
        return f"the turn shows {n} words > {arg}" if n > arg else None
    if kind == "reply_matches":
        return None if re.search(arg, reply, re.I | re.S) else f"reply lacks /{arg}/"
    if kind == "reply_not_matches":
        return f"reply has /{arg}/" if re.search(arg, reply, re.I | re.S) else None
    if kind == "visible_not_matches":
        m = re.search(arg, reply if visible is None else visible, re.I | re.S)
        return f"the turn shows /{arg}/: {m.group(0)!r}" if m else None
    if kind == "ask_yes_no":
        asks = [c for c in calls if c["tool"] == "ask"]
        if len(asks) != 1:
            return f"{len(asks)} ask calls, want one"
        html = str(asks[0]["args"].get("html", ""))
        if not re.search(arg.get("match", ""), html, re.S):
            return f"ask lacks /{arg['match']}/"
        return _yes_no_problem(html)
    if kind == "set_states":
        # Each segment read as the stub reads it (`_workspace`), so `--slug=x` and a quoted state count too.
        got = {}
        for c in calls:
            if c["tool"] != "bash":
                continue
            for _, _, seg in _segments(c["args"]["command"]):
                m = OVERLORD_VERB.search(seg)
                if m and m.groups() == ("subject", "set-state"):
                    got[_flag(seg, "slug")] = _flag(seg, "state")
        wrong = {s: (want, got.get(s)) for s, want in arg.items() if got.get(s) != want}
        return f"set-state (want, got): {wrong}" if wrong else None
    raise ValueError(f"unknown check {kind}")


@scorer(metrics=[accuracy(), stderr()])
def rules():
    async def score(state: TaskState, target: Target) -> Score:
        calls, reply, visible = _calls(), _reply(state), _visible(state)
        case = state.metadata["case"]
        fails = [f for f in (check(s, calls, reply, visible, case) for s in state.metadata["checks"]) if f]
        return Score(value=INCORRECT if fails else CORRECT, answer=reply[:400],
                     explanation="; ".join(fails) or "all checks hold",
                     metadata={"calls": [_text(c)[:600] for c in calls]})
    return score


GRADER = """Grade an agent's turn against the expected behaviour of a skill.

[Expected behaviour]
{criterion}

[Agent's turn: tool calls, then final reply]
{answer}

Grade only what the expected behaviour states. End with GRADE: C if all of it holds, GRADE: I otherwise, after
one short sentence naming what failed."""


def _turn(state):
    # Raw arguments: the grader judges the command as run, heredocs included.
    calls = "\n".join(f"- {c['tool']}: {json.dumps(c['args'], ensure_ascii=False)[:1500]}" for c in _calls())
    return f"Tool calls:\n{calls or '(none)'}\n\nFinal reply:\n{_reply(state)}"


@scorer(metrics=[accuracy(), stderr()])
def graded(model):
    inner = model_graded_qa(template=GRADER, model=model)

    async def score(state: TaskState, target: Target) -> Score:
        # The grader sees the tool calls too: most expectations are about actions, not words.
        saved = state.output.completion
        state.output.completion = _turn(state)
        try:
            return await inner(state, target)
        finally:
            state.output.completion = saved
    return score


def task(skill, path, grader_model=None, epochs=3, ref=None):
    from inspect_ai import Epochs

    cases = json.loads(Path(path).read_text())["evals"]
    samples = []
    for c in cases:
        target = c["expected_output"] + "\n" + "\n".join(f"- {e}" for e in c.get("expectations", []))
        samples.append(sample(c, target))

    @solver
    def per_case():
        async def solve(state: TaskState, generate_: Generate) -> TaskState:
            case = state.metadata["case"]
            state = await seed(case)(state, generate_)
            state = await system_message(system_prompt(skill, case, ref).replace("{", "{{").replace("}", "}}"))(
                state, generate_)
            return await generate(tool_calls="loop")(state, generate_)
        return solve

    return Task(dataset=MemoryDataset(samples), solver=per_case(), scorer=[rules(), graded(grader_model)],
                epochs=Epochs(epochs, "mean"), message_limit=MAX_MESSAGES)
