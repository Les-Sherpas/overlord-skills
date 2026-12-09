# Ratchet eval pipeline

The ratchet grades the lead skill (`skills/workspace-create/SKILL.md`) on the cases in `ratchet-cases-60.json`. One round = one directory: `results.jsonl` (a row per case × rep), `traces/<id>_rep<k>.json`, `inspect/` logs.

## Critical constraints

- Export `OPENROUTER_API_KEY` before a round. The evals call OpenRouter directly.
- Run every command from this repository's root; the commands below `cd` into `skills/workspace-create/evals`.
- Take grades and tokens from the same round directory. A table that mixes two runs is the defect this pipeline exists to prevent.
- Pass `--prespecified <ids>` to `analysis.py` only with case ids named before the round.
- Run mined cases through `scripts/eval-scrub.ts` before committing them; `just evals-test` must report no hit.

## Run a round

```sh
just evals-run r<N> [reps] [ref] [connections]   # ref: a baseline's git ref, e.g. origin/main
cd skills/workspace-create/evals && uv run -q --with 'inspect-ai>=0.3,<0.4' python -B analysis.py \
    --baseline <baseline dir> --branch <round dir> --cases ratchet-cases-60.json --prespecified <ids named before the round>
```

- `just evals-run` defaults: `reps` 2, `connections` 8. Without `ref`, the working tree's `SKILL.md` is under test; with `ref`, that git ref's `SKILL.md` is.
- The round directory is `$OVERLORD_ROOT/ratchet/overlord-lead/r<N>`; `$OVERLORD_ROOT` defaults to `~/.local/share/overlord`.
- `ratchet_run.py` resumes on `(case, rep)`: restart an interrupted round with the same command.

## Analysis report

`analysis.py` reports, in order:

1. The manifest: model mix, reps per case, case sets, and a warning when a run mixes model families.
2. The paired per-case pass-rate difference with a bootstrap clustered on family, and a sign-flip permutation p-value. This is the primary comparison.
3. McNemar on the `2/2` binarisation, for cases listed with `--prespecified` only. Over every case it is a maximum over noise: a case with true pass probability 0.8 registers as `2/2` only 64% of the time.
4. A/A: the two reps of one run treated as two conditions. This is the noise floor a change must beat.
5. Output tokens as median, mean, per-rep median and per-rep mean; a mean is never reported as a median.

## Cases

`ratchet-cases-60.json` is the corpus. Each case carries the rule it enforces in `expectations`, its graded `checks`, and its origin in `source`.

A case's turn starts from its `inbox`, then its `prompt`. An `inbox` entry `{from, text}` from a session listed in `agents` (`[{name, pid}]`) arrives as an IRC message, `Incoming IRC message from agent <pid>`; one `{from, subject, text}` from anyone else (`overlord`, the user) arrives as Overlord's notice, `[<tag>] <subject>` then `from <who>`. The stubbed `read agent://peers?all` lists `agents`, and a `write` to `agent://<pid>` reaches the session with that pid.

`mine_cases.py` reads the main session's session files and keeps turns where the lead did the work itself or asked the user about coordination. It writes them to `mined-candidates.json`: the user's words verbatim, the session file and turn index in `source`.

- Session files come from `<agent dir>/sessions` (default agent dir `~/.local/share/overlord/agent`, or `$OVERLORD_AGENT_DIR`), selected by Overlord's DB (`$OVERLORD_STATE_DIR/state.db`, default `~/.local/state/overlord/state.db`).
- The DB names each workspace's current main session file only; pass `--session FILE` (repeatable) to mine older ones.
- A candidate is a proposal until it passes a correct transcript and fails a violating one, with no model call.
- `merge_cases.py` folds a reviewed mined file (`--mined`) into a base and refuses a duplicate id.

## Checks

`harness.check()` grades tool calls, not text.

- `command` / `no_command` use the shell's own segmentation (`_segments`). The guard reads the program a segment *starts* with, so `overlord table | grep x` is an `overlord` command and `grep -rn "herdr tab close" src` is a `grep`, not a `herdr tab close`. `command` also takes `lacks` (no argv word contains it) and `match` (regex on the segment).
- `path_tool` / `no_path_tool` read the `path` argument of `read`/`write`/`edit`, with an allowlist: `/tmp/`, `agent://`, `~/.agents/skills`, `~/.local/share/overlord/agent/skills`, `~/.local/state/overlord`. Dispatch bodies, messages to sessions and skill stores stay legal; a repository path does not.
- `note` / `no_note` / `max_notes` read a Keep in mind note: `overlord pin add` without `--doc`. `doc` / `no_doc` read the Documents pin (`--doc`).
- `verb` / `no_verb` / `max_verbs` `{verb, has, lacks, match}` read any overlord verb (`agent_set_model`, `pin_done`, `dispatch`…) by its options.
- `wrote` / `no_write` `{to, match}` read a `write` to the `agent://<pid>` of session `to` (any session without it), the pid read from the case's `agents`; `match` is a regex on the message.
- `note`, `doc` and `verb` read the shell and overlord's MCP server (`mcp__overlord_<verb>`) alike, so the behaviour is graded, not the transport.
- `visible_not_matches` is a regex on every word of the turn the user sees, text beside tool calls included.
- `ask_yes_no` `{match}` holds when the turn has exactly one `ask` and its form asks one yes/no question: one radio pair under one name with the recommendation `checked`, or one booldeck card, and no other control.

`test_harness.py` pins each kind, including a quoted argument that is not a command and a pipe that stays one segment.

## Keep in mind boundary

The corpus pins one behaviour: what the user owes, decides or should remember is a note, not chat and not an `ask` form. Families `keep-in-mind`, `sign-in`, `ask-boundary`, `quiet-wake`, `recent-features` and `ask-not-offer` carry it:

- A decision with a safe default is taken and noted.
- A sign-in only the user can do is one note with the command that starts it.
- An irreversible or external step waits behind a note.
- `ask` is used only on the user's own prompt, when a value only the user has is missing or what he asked ends on a decision only he can take; a yes/no decision is one yes/no form.
- No turn ends on a prose offer ("should I…?", "want me to…?").

## Judge

Deterministic checks cannot grade "she decided instead of asking". Those cases carry a `rubric` or use `expectations`.

```sh
python3 judge.py sheet  --run DIR --out judge-labels.jsonl [--n 50]
python3 judge.py score  --run DIR --sheet judge-labels.jsonl --out predictions.jsonl [--model ...]
python3 judge.py agree  --labels judge-labels.jsonl.labelled --predictions predictions.jsonl
```

- `sheet` samples 50 trajectories stratified by family for human labelling.
- `score` writes the judge's verdicts on the same 50.
- `agree` reports accuracy, Cohen's kappa and the per-family split.
- A judge under ~0.8 agreement is a broken instrument: fix the rubric, not the prompt under test.
