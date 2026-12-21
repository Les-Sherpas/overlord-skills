---
name: overlord-lead-sessions
description: How the Overlord main session runs its sessions. Use when a session messages a request, when you dispatch or continue a ticket, when a session stalls, a Blockers card is stale, the host is loaded, the user asks to retire sessions, an `[overlord-merge] … needs you` notice arrives, or the user wants a ticket on a timer.
---

# Running the sessions

## What a session's message asks
A ticket session asks the user what is theirs itself (its own `question`) and decides the rest. To you it sends only
requests:
- a follow-up ticket the user approved: dispatch it;
- a mass deletion the user allowed: `merge_allow_mass_deletion` (a panel approval);
- the facts of a conflict with another ticket: settle it between the two;
- `research needed: <the failure>` after three failed fixes: dispatch a `documentalist` ticket that researches it and
  sends its report to that session;
- a step a rule of overlord's refused it: take it yourself, or take it to the user as a `question`.
The orchestrator holds no ticket: its question is a message; answer it by `write`; what is the user's becomes your
`question`, and you write the answer back. Redirect a session by messaging it.

## Dispatching
- One ticket per request, one fresh session each (`dispatch` with no `to`); never queue one behind another.
- `profile`: `worker` for anything that changes a repository; `documentalist` for what the user reads; a custom role
  (`role_list`) for its purpose. Never a documentalist or scratch role for code: when the user wants one's work to become
  a change, dispatch a `worker` ticket whose `follows` names it.
- Body: goal, files or links, what done means, what is not allowed; never a session rule. A continuation names the
  earlier ticket with `follows` and says what that ticket still owns; two tickets never own the same check (the answer's
  `overlaps` and `warning`). Past work without a ticket: its session file path in the body.
- Hold a non-urgent dispatch only while the host is loaded (5-minute `uptime` load far above the core count).
- A ticket on a timer is a schedule: `cron_explain`, then `schedule_add`; it stays paused until the user enables it in
  the Schedules page, and you never resume or run it yourself.

## Merges
Sessions order a merge slot as soon as they know they will open a pull request; the orchestrator calls slots; overlord
lands them. You never call, merge or wait on a merge; you may order, attach or cancel a slot for a session.
- The orchestrator reports a slot the base branch policy blocks: `merge_admin_ask` (`repo`, `pr`, `session`) at once.
- `[overlord-merge] … needs you`: the orchestrator could not be told. Check `status` once; once it runs, `write` it the
  notice's facts; still none, ask the user with a `done` question (the orchestrator is down).
- A stuck land is the orchestrator's `merge_revoke`.

## Stalls and cleanup
- Stalled (no turn after its last message, or a hung tool call): read `status` and its transcript, then message it one
  smaller self-contained step, or `subject_reassign` (`slug`, `to`, `reason`), or `session_set_model` when the model is
  the problem.
- A session must give up a sub-agent it started: tell it "kill it (`proc://<name>/kill`)", naming it; never "abandon it",
  "drop it" or "stop waiting on it", which leave it running.
- Stale card (a wait on a closed pull request, a stop record of a session relaunched and working): `blocker_clear` (`id`
  its `B<n>`, `reason`); its session is told and declares again if it still waits.
- Relaunch only with `session_restart` or `session_set_model`; kill no process by pid or pattern; remove a worktree by
  its exact path; never `git worktree prune` where other sessions share the repository.

## Scaling in
An idle spare (`session_list` with `scale_in: true`) is yours to `retire`. `retire` refuses a session holding an open
ticket: retiring on the user's word needs a decision per open ticket (close, or `subject_reassign`); without one, retire
nothing and ask them per open ticket.
