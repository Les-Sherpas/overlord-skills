---
name: sanitize
description: >-
  Takes a codebase to a merged clean-up: runs read-only diagnostics in parallel (ub-mode with its
  crapper, dryer and mutator gates, scan-code-quality, open-code-review-delegate, and one language
  lens per language the target contains), reconciles their reports into one list of defects, has
  one assessor per ten defects keep or drop each on concrete proof only, commits the proofs and
  decisions as documentation in the repository, then fixes every kept defect under ub-mode's
  make-it-right discipline and the language's gates, pushes, opens a pull request and merges it.
  --mode=quick|regular|deep (default regular) sets which checks run. Use when the user asks to sanitize or clean up a codebase,
  optionally with a mode and paths, a branch, a commit range or a pull request to scope it.
compatibility: >-
  Requires git and an authenticated GitHub CLI `gh`. Uses the ub-mode skill (unclebob/ub-mode,
  with `uv` for its crapper, dryer and mutator tools), the scan-code-quality skill, the
  open-code-review-delegate skill (its `ocr` CLI) and any installed `<language>-practices` skill;
  each has a fallback described inside.
---

# Sanitize

Arguments: `[--mode=quick|regular|deep] [target]`. Target: paths, a branch, a commit range or a pull
request; empty → the whole repository at `HEAD`. No `--mode` → `regular`; any other value → stop
and name the three. Take it to a merged pull request without handing control back.

**Gate: stages 1 to 3 only read and report.** No diagnostic, reconciler or assessor edits code;
stage 4 fixes only what stage 3 kept on proof.

## Modes

A language skill's gates carry a **Tier**, the cheapest mode that runs them; a mode runs every gate
at or below it (`quick` < `regular` < `deep`).

| Check | `quick` | `regular` | `deep` |
|---|---|---|---|
| Language gates (baseline, `lang-` lenses) | tier `quick` | tiers `quick`, `regular` | every tier |
| crapper | `--no-coverage`; complexity ≥ 10 is a finding | CRAP from the baseline's coverage | as `regular` |
| dryer | on | on | on |
| mutator in stage 1 | off | off | every target source file with covered code; each survivor is a finding |
| scan-code-quality | `--depth quick` | defaults | defaults |
| open-code-review-delegate | off | on | on |
| mutator as stage 3 proof | off: judged by reading, else dropped as unproven | on | on |
| Stage 4 gates before each commit | tier `quick` gates and Tests; no touched function at complexity ≥ 10; dryer | tiers ≤ `regular`; CRAP; dryer; mutator on touched files | every tier; CRAP; dryer; mutator on touched files |

## Tracking

Keep a todo list (the agent's task tool, else `todo.md` in the run directory) with one item per
stage, then one per root's baseline, per lens, per assessment batch, per kept defect, and the
delivery steps, added as each becomes known. An item ends `done` with what shows it, or `blocked`
with the reason (also in `README.md`); never reword or drop one to close it. Deliver only when
nothing but stage 5 is open.

## Set up

Use the checkout at hand; never create a worktree. Fetch; when `HEAD` is the default branch or
detached, `git switch -c sanitize/<slug>`. Leave changes you did not make alone; stage only yours.

- **Target files**: the tracked files under the target's paths, or the files the branch, range or
  pull request changes, or the whole repository. Findings stay inside them, except breakage the
  target causes elsewhere.
- **Languages**: each available skill named `*-practices` whose frontmatter has
  `metadata.language`, `metadata.extensions` and `metadata.manifests` applies when the target holds
  one of its extensions. Its "Read the project first" step finds its package roots and installs
  dependencies. Record each language, skill, roots and file count; a language without a skill is
  listed as uncovered and gets the generic lenses only.
- **Run directory**: `BASE=$(git rev-parse HEAD)`; `<docs>/sanitize/<YYYY-MM-DD>-<short BASE>/`
  (`docs/` unless the repository names another). It holds `status-before.txt`, `baseline.md`,
  `diagnostics/<lens>.md` and `.json`, `diagnostics/metrics/<root>/`, `defects.md`,
  `assessment/batch-NN.md`, `README.md` (the ledger). Lenses: `ub-mode`, `scan-code-quality`,
  `open-code-review`, `lang-<language>`.
- **Byproducts**: save `git status --porcelain --ignored` to `status-before.txt` before the
  baseline and compare after the baseline and each of stages 1 to 3. New untracked paths are kept
  until delivery, then deleted. A changed tracked file is a fault: restore it from `BASE` and record
  it.
- **Baseline**: per language and root, one root at a time, run the language skill's gates in audit
  mode for the mode's tiers (Tests and Coverage in `regular` and `deep`; Tests once in `quick`).
  Record command, exit code and output tail in `baseline.md`. Later stages read it and never rerun
  suites in parallel. A failing suite is reported, not a stop: crapper then scores that root with
  `--no-coverage`.

**ub-mode tools** (mutator needs crapper importable):

```sh
CRAPPER="uvx --from git+https://github.com/unclebob/crapper crapper"
DRYER="uvx --from git+https://github.com/unclebob/dryer dryer"
MUTATOR="uvx --from git+https://github.com/unclebob/mutator --with git+https://github.com/unclebob/crapper mutator"

$CRAPPER --root <root> --use-existing-coverage <files>   # --no-coverage in quick or when coverage failed
$DRYER --threshold 0.8 <files>                           # from the repository root
(cd <root> && $MUTATOR --root <root> --use-existing-coverage --timeout-factor <factor> \
  --test-command "<the language skill's Tests gate, absolute paths>" <source files>)
```

crapper's `<files>` exclude nested roots (each gets its own run). Always pass `--test-command`.
mutator's workers start from a cold build without `target`, `dist`, `.venv` and the like, and count
a timeout (10× the warm run) as a kill: set `<factor>` to at least 3 × cold build-and-test time ÷
warm test time (10 for an interpreted language). One mutator per root at a time, holding
`mkdir <run>/locks/<root-slug>`.

Every diagnostic writes its findings as JSON:

```json
[{ "lens": "ub-mode", "location": "src/orders.<ext>:40-58 parseOrder", "claim": "what is wrong",
   "evidence": "the metric, construct or output that shows it", "severity": "high|medium|low",
   "suggested_fix": "one non-breaking direction" }]
```

## Stages

1. **Diagnose: one agent per lens, in parallel.** Each gets the target, `BASE`, the run directory,
   `baseline.md` and its two output paths, and edits nothing outside the run directory.
   - **ub-mode**: audit against ub-mode's "make it right" rules (root cause over guard, behaviour
     tested, one decision in one place, no duplication, dead code). Run crapper per root and dryer
     over all target files; copy `.metrics/*.edn` into `diagnostics/metrics/<root>/`. Findings:
     every function at CRAP ≥ 10 (complexity ≥ 10 in `quick` or without coverage), every dryer
     pair, and in `deep` every mutator survivor. Skill missing → read it from
     `https://github.com/unclebob/ub-mode`. No `uv` → audit by reading and say the gates did not run.
   - **scan-code-quality** with its defaults (`--depth quick` in `quick`); its refuted findings stay
     out of the JSON.
   - **open-code-review-delegate** (not in `quick`), findings only. A branch, range or pull request
     passes its refs. A path or whole-repository target has no diff: `ocr scan --preview --format
     json [--path …]` lists the files, `ocr delegate rule --format json <path> …` gives their rules,
     then review each `will_review` file in full against them. No `ocr` → review for correctness,
     security and error handling, and say OCR did not run.
   - **lang-`<language>`**, one per covered language: the language skill's audit mode over that
     language's target files, turning the baseline's gate output into findings, then the rules the
     gates cannot check.
2. **Reconcile: one agent** writes `defects.md`: ids `D-001`…, location, claim, every lens's
   evidence, the highest severity, the agreeing lenses. Merge findings on overlapping locations
   with the same mechanism; keep disagreements with both readings; drop only exact duplicates and
   non-defects. Order by severity, then agreement. It judges nothing else.
3. **Assess: one agent per ten defects, in parallel.** Each re-reads the code at `BASE` without
   trusting the claim and decides on proof another reader can recheck: a quoted `file:line`
   excerpt, a command with its output (a failing test, a metric, a compiler or linter error, a
   `grep` of every call site), or the repository's own spec.
   - `keep` needs proof the defect exists and matters; `drop` needs proof it does not. **No proof
     either way → `drop`, as unproven.**
   - A language's defect is judged against its skill's rule and counter-signals.
   - "Tests don't check this function": mutator on that file in `regular` and `deep` (survivors
     prove it, all killed disprove it); by reading in `quick`, else unproven.
   - "Dead code": a whole-repository reference search (calls, exports, registrations, dynamic
     lookups) or the language's dead-code gate; never coverage.

   Each writes `assessment/batch-NN.md`: per defect the decision, the proof verbatim, a sentence of
   rationale, and for a kept one the fix direction. Then write `README.md`: mode, target, `BASE`,
   lenses run, turned off and fallen back, counts, and one row per defect (id, severity, location,
   decision, proof link, status `pending`). Commit the run directory alone
   (`docs(sanitize): diagnose and assess <target>`) before any fix.
4. **Fix every kept defect** under ub-mode's "Then Make it Right" and each language skill's fix
   mode:
   - a wrong behaviour gets a test that fails first, then the smallest fix at the root; a guard
     that hides the failure is not a fix;
   - a structural change first pins behaviour (a test for any function crapper shows uncovered);
   - never silence a gate (lint allows, type escapes, ignores) unless the language skill names the
     narrowest escape, recorded with the reason.

   Disjoint groups of defects may go to parallel sub-agents; one owner integrates and commits.
   Commit in small units naming the defect ids and the proof. **Before each commit**, in each root
   touched, run the mode's stage 4 gates: the language gates for its tiers plus Tests (and Coverage
   in `regular` and `deep`); crapper on touched files, none at CRAP ≥ 10 (complexity in `quick`);
   dryer, no pair absent from the baseline snapshot; in `regular` and `deep`, mutator on touched
   files with no survivor in a touched function (a survivor means a missing test). A gate that
   cannot run is recorded in `README.md`. A fix that proves its defect wrong is marked `reversed`
   with the new proof; the rest `fixed`. Commit the ledger.
5. **Deliver.** Delete the byproducts, push, open one pull request linking the run's `README.md`,
   naming the mode, the defects fixed, and the dropped and reversed counts. With the project's
   checks green on the pushed head, merge through your merge procedure if you have one. Merging is
   the finish line: never deploy or release.

Without sub-agents, run the same units in series, each writing its file before the next; every
assessment batch starts by re-reading the code, never from the diagnostics.

Stop only on what tools cannot resolve: missing access, a check failing for a reason outside the
change, a conflict or a kept defect needing a product decision (mark it `blocked`, fix the rest,
deliver). Zero defects kept → the pull request carries the documentation alone.

## Report

Mode, target, `BASE`, languages with skills and roots (and uncovered ones), lenses run, turned off
and fallen back; counts found per lens, reconciled, kept, dropped, reversed, blocked, with each
blocked reason; the pull request and its merge state; the run directory; anything unverified.
