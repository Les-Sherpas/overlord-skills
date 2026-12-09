---
name: bugfix
description: >-
  Takes a bug report to a merged fix: reproduces the symptom, traces it to its root cause, proves
  the cause with a test that fails, fixes it at its source and repairs what the bug already broke
  where it can, opens one pull request per repository, has each reviewed once in a fresh context,
  and merges them in dependency order. Use when the user reports a bug: a symptom, an
  error, a failing test or an issue link.
compatibility: >-
  Requires git and an authenticated GitHub CLI `gh`. Reviews use open-code-review when `ocr llm
  test` passes, open-code-review-delegate otherwise, else a reviewer sub-agent.
---

# Bugfix

The bug report is a symptom, an error, a failing test or an issue link. Take it to merged pull
requests without handing control back. No report → ask for it.

`$SKILL_DIR` below stands for this skill's directory (the one holding this file).

## Set up

Use the checkout of each repository at hand (the session's directory, else the repository's
clone); never create a worktree. Fetch; when `HEAD` is the default branch or detached, `git switch
-c fix/<slug>`; any other branch is already the work's branch. Leave changes you did not make alone:
never stash, reset or commit them. Install missing dependencies.

## Find the root cause

No fix before the cause is known. A fix aimed at where the error surfaces is a symptom fix.

1. **Reproduce** the symptom as reported, before reading code for a cause. Read the report's links
   (issue, logs, failing run), the full error and stack trace, and recent changes to the code
   involved. A bug that does not reproduce: gather more data, never guess.
2. **Locate.** Across components (CI → build → deploy, API → service → database), log what enters
   and leaves each boundary and run once to see which one breaks. Deep in a call stack, trace the
   bad value backward to where it originates ([references/root-cause-tracing.md](references/root-cause-tracing.md)).
   Compare against similar code that works and list every difference.
3. **Test one hypothesis at a time:** "X is the cause because Y", checked with the smallest change
   that could refute it. Refuted → a new hypothesis, never a second change stacked on the first.
4. **Prove it.** The cause is established when a test written against it fails for the reason you
   state. Write it where the project keeps its tests; without a test framework, a script that exits
   non-zero. Keep the command and its failing output for the pull request.

Three failed fixes mean the design, not the hypothesis, is wrong: stop and raise it with the user.
A cause that is genuinely environmental or timing-dependent gets the handling it needs (retry,
timeout, error message) and logging, and the report says what was ruled out.

Tools: `$SKILL_DIR/scripts/find-polluter.sh <path> <test glob>` bisects a suite for the test that
leaves unwanted state; [references/condition-based-waiting.md](references/condition-based-waiting.md)
replaces sleeps in flaky tests with polling for the real condition.

## Fix

Fix the cause where it lives, even in another repository or layer; the symptom's site changes only
when it also mishandled the bad input. Watch the proving test pass, then run the project's checks.
Then repair what the bug already broke (bad rows, stuck jobs, stale caches) in the same change when
the repository can carry it (a migration, a backfill, an invalidation). A repair that writes
production data or touches infrastructure is not run: give the user the exact command and its
expected effect.

## Deliver

1. **Pull requests.** Commit the test and the fix, push, and open one pull request per repository
   to its default branch. The description gives the symptom, the root cause and how it was traced,
   the reproduction with its output before and after, and the damage repaired or left. Across
   repositories, say which pull requests pair and which merges first.
2. **Review once, in a fresh context.** Run `ocr llm test`: it passes → the `open-code-review`
   skill on each pull request; it fails, or `ocr` or the skill is missing → the
   `open-code-review-delegate` skill; neither → one reviewer sub-agent per pull request; no
   sub-agents → a separate pass over the diff yourself. Give the reviewer the root cause and the
   reproduction, so it checks the fix addresses the cause. Fix each finding, or reject it with a
   one-line reason on the pull request. Rerun the proving test and the checks, push new commits on
   top. Review again only when the fixes changed behaviour.
3. **Merge** each pull request through your merge procedure if you have one, providers before
   consumers (a library or schema before its users, a backend before its frontend). Merging is the
   finish line: never deploy or release.

Stop only on what tools cannot resolve: missing access, a cause in third-party code (report it and
where to raise it upstream, fix nothing at the symptom), a check failing for a reason outside the
fix, a conflict that needs a product decision. Park that repository, finish the others, report.

## Report

The root cause and the reproduction (command, output before and after); per repository the pull
request, its merge state, findings fixed and rejected with reason; damage repaired and damage left
with its repair command; anything unverified.
