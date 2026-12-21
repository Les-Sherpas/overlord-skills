---
name: overlord-pull-request
description: A worker's pull request from slot to merge in Overlord — ordering the merge slot, the gate, self-review and readiness, holds, what the land sends back, merge trains, Conventional Commit titles and why history is never rewritten. Use when an Overlord worker session opens, fixes or follows a pull request, or a merge notice arrives that it does not understand.
---

# A pull request in Overlord

Only overlord merges. A session orders a slot, makes its head green and self-reviewed, and then waits for notices. The
orchestrator calls ready slots, and overlord lands them.

## 1. Order the slot

As soon as you know your ticket will open a pull request, often before any code: `merge_order` with `slug`, `repo`
(owner/name), `areas` (the path prefixes you expect to touch), `size` (small|medium|large), `eta_minutes`. Add `branch`
only when the head branch is not your worktree's, and `depends` only for a real ordering (a migration, a library), never
for overlapping areas. Pass `depends: []` to `merge_update` to clear it. A slot a train carries cannot be named in
`depends`. Write `Depends on <owner/repo>#<n>` in the pull request body too. One slot per pull request; `merge_cancel`
drops one that will not merge.

## 2. Open the pull request

Open it from the slot's branch. Overlord attaches it within a minute and tells you, or tells you why it cannot (fix,
push, it tries again). Use `merge_attach` only for a pull request on another branch; a pull request opened elsewhere
needs a `Ticket: <slug>` body line. A draft never lands: `gh pr ready <n> --repo <owner/name>`.

### Title (where the workspace sets `merge.conventional-owners`)

`<type>(<scope>): <description>`. The squash subject is the title plus `(#n)`; attach, the call and the guard refuse any
other form.
- `feat`: anything a user sees that is new or changed (a screen, verb, setting, flow). `fix`: a user-visible bug fixed.
  `perf`, `refactor`, `docs`, `test`, `build`, `ci`, `chore`, `style`, `revert`: the rest. Only `feat`, `fix`, `perf`,
  `revert` and breaking changes reach the changelog, so a user-visible change is never `chore` or `refactor`.
- Scope: the area. Description: what changed for the user, in a few words.
- Breaking: `!` before the `:` and a body line `BREAKING CHANGE: <what changed, what to do instead>`.
- A migration, or a merge, review or brief flow change the title does not name: a body line `Changelog: <type>(<scope>):
  <description>`, its own changelog entry. The squash body is these lines.
- Retitle: `gh pr edit <n> --repo <owner/name> --title '…'`.

## 3. Ready: the same loop on every head you push

1. Gate: what the repository's CI runs, else format, lint, typecheck and tests, always through `run_process`, never
   `bash`. On the overlord repository: `just check`, `just test`, `just web-gate`.
2. Push, and check that it landed: `git ls-remote origin refs/heads/<branch>` prints your `git rev-parse HEAD`.
3. Self-review that head: omp's reviewer (the `task` tool with `agent: "reviewer"` over `git diff origin/<base>...HEAD`,
   which is what `/review` runs) or open-code-review. Fix every real finding and push. A fix is a new head, so run 1-3
   again. Repeat until a review of the current head leaves no finding open. No other reviewer exists; never wait for one.
4. Record: `merge_review` with `slot`, `tool` (`omp-review` or `ocr`), `head` (the sha reviewed), `findings` (still open
   after your fixes) and `summary` (what was found, fixed or dismissed, and why).
5. Overlord marks the slot ready by itself and tells you once the exact head has a 0-finding self-review, every check is
   green, every required check has reported and it merges cleanly. A repository with no CI at all takes a head no check
   ran on. Say in a ticket note which checks ran green on which head. Then message nobody and end your turn: you are not
   told when the slot is called.

A red check is yours, even one from the base: rebase onto the fixed base, or fix it in your pull request and say so.
Never mark a red slot ready as "pre-existing, not mine". `merge_update` with `ready: true` and `ci_override` (a reason)
is only for a failure no change can reach (a CI outage, a missing secret, a check the pull request cannot affect). It is
accepted once every check has finished, covers only the checks red then, and is logged and told to the main session and
the orchestrator.

Hold: a slot that must wait for other work (a release behind another pull request) gets `merge_update` with
`hold: true` and a `reason` before it turns ready. A held slot is never readied, and a ready one goes back to
`preparing`. `hold: false` releases it.

## 4. While ready or called

Never rebase onto the base, push, merge or turn on auto-merge: overlord brings the branch up to date itself. Push only
what must ship in this pull request. A push sends the slot back to `preparing`, even mid-land, and the new head needs
step 3 again.

## 5. What the land sends back (the notice says which)

The slot goes back to `preparing`. Fix, push, give the slot its new `head` (`merge_update`), then run step 3 on it. A
fix that pushes nothing (a title, a draft) leaves the old head, which overlord never readies again by itself:
`merge_update` with `ready: true`.
- Conflict: `git fetch origin`, `git rebase origin/<base>`, resolve, rerun the gate, `git push --force-with-lease`.
- Red check on the landing head: fix and push.
- Sequenced path (a migration list in `.overlord/merge.toml` `sequenced`) changed by the base: before the call you
  renumber it yourself, as the rebase-needed notice says (the next free step). At the call the orchestrator renumbers
  it, so push nothing meanwhile. If it cannot, its revocation names the head: reset onto it, fix and push.
- Mass deletion: restore what the head deletes. If it is meant, put a `question` (`template` go) to the user and, on
  their yes, `write` the main session so it allows it (`merge_allow_mass_deletion`).
- Required checks never reported, or no check at all: `git pull --ff-only`, an empty commit, push, new `head`, step 3.

Expired or revoked call: fix what its notice names, then `merge_update` with `ready: true`; overlord never requeues one
by itself. Anything you cannot fix: `merge_status`, then message the orchestrator what happened and what you need, and
end your turn. Never work around the land.

A base branch policy that blocks the merge (a required code-owner review) is the user's ladder (`merge.admin`). Use
`merge_admin_request` only when the orchestrator tells you the policy blocks your slot, then wait for the main session's
answer.

## 6. After the merge

The notices carry what comes next; never run `gh` to watch a pull request.
- `task link: <repo>#<n> merged`: the task's other pull requests are still to land.
- `task link: every pull request merged`: take the ticket's next step (a release, a live check) or `subject_close`.
- `… check red: <check>` on your head: fix it before anything else.
- `… merged, push CI red` / `release CI red` (for a day): fix it in a new pull request if your change caused it, else
  tell the orchestrator with the link.

## 7. Merge trains

A `TRAIN <owner/repo>#<base>: #a, #b, #c` message from the orchestrator makes you the driver:
1. `merge_order` your own slot for the train's pull request.
2. Branch `train/<slug>` from `origin/<base>` and `git merge` each carried slot's pull request head, in order, as it is
   attached, resolving conflicts.
3. Push and open one pull request whose body starts `Carries #<pr a>, #<pr b>` and whose title is one Conventional
   Commit header for the whole train. Then `merge_attach` it.
4. Run the full gate and add fix commits until green. A slot you cannot fix: `merge_train_drop` (`slot`, `carried`,
   `note`), and remove its commits.
5. Self-review the train's head and record it (step 3); that review covers every carried slot.

A carried slot that gains commits: merge them in, push, `merge_train_add`. Never close the carried pull requests: the
land closes them, and each carried session still closes its own ticket. A train you cannot finish: `merge_train_end`.
If your slot is carried, do not attach it to a slot of its own: message the driver about new commits.

## 8. History counts for nothing

A pull request squashes on merge; only the code that lands and its gate on the merged head count.
- Fix a problem in any layer of a stack with a new commit on the head. Never rewrite, split, reorder or fix up older
  commits or lower layers, and never re-gate intermediate layers. A stack whose lower layers do not build alone is fine.
  If separate layers cost time, collapse them into one pull request and say which layers it holds.
- Forbidden: `git rebase -i`, `--autosquash`, `--exec`, `--update-refs`, `git commit --fixup`/`--squash`,
  `git filter-branch`, `git filter-repo`, `gh stack rebase`, `gh stack modify`. Allowed: a plain
  `git rebase origin/<base>` to resolve a conflict, and `git commit --amend` of an unpushed commit.
- After a few minutes spent on history: stop, do the above, and report it as a defect.
