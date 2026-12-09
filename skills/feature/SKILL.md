---
name: feature
description: >-
  Ships a feature from a description to merged pull requests: builds it on its own branch with
  tests, opens one pull request per repository, has each reviewed once in a fresh context, and
  merges them in dependency order. Use when the user asks for something to be built.
compatibility: >-
  Requires git and an authenticated GitHub CLI `gh`. Reviews use open-code-review when `ocr llm
  test` passes, open-code-review-delegate otherwise, else a reviewer sub-agent.
---

# Feature

The request says what to build. Take it to merged pull requests without handing control
back. No description → ask for it. A description open to two readings that lead to different
code → settle it with the `brainstorm` skill first; otherwise start.

## Set up

Use the checkout of each repository at hand (the session's directory, else the repository's
clone); never create a worktree. Fetch; when `HEAD` is the default branch or detached, `git switch
-c feat/<slug>`; any other branch is already the work's branch. Leave changes you did not make alone:
never stash, reset or commit them. Install missing dependencies.

## Build

Build it the way you judge best. A large or ambiguous feature can be planned first, and the plan
checked against the code before you build; the plan is not a deliverable. Work
that splits into independent parts goes to parallel sub-agents, each with its own files. Behaviour
you add gets tests that would fail without it. The project's checks pass before you open a pull
request.

## Deliver

1. **Pull requests.** One per repository, from its feature branch to its default branch, as large as
   the change needs. Across repositories, say which pull requests pair and which merges first.
2. **Review once, in a fresh context.** Run `ocr llm test`: it passes → the `open-code-review`
   skill on each pull request; it fails, or `ocr` or the skill is missing → the
   `open-code-review-delegate` skill; neither → one reviewer sub-agent per pull request with the
   diff and the description; no sub-agents → a separate pass over the diff yourself. Fix each
   finding, or reject it with a one-line reason on the pull request. Rerun the checks and push new
   commits on top; never rewrite pushed history. Review again only when the fixes changed
   behaviour.
3. **Merge** each pull request through your merge procedure if you have one, providers before
   consumers (a library or schema before its users, a backend before its frontend). Merging is the
   finish line: never deploy or release.

Stop only on what tools cannot resolve: missing access, a check failing for a reason outside the
feature, a conflict that needs a product decision. Park that repository, finish the others, report.

## Report

Per repository: the pull request, its merge state, findings fixed and rejected with reason, and
anything unverified.
