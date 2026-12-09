---
name: workspace-stop
description: >-
  Stops a workspace started by workspace-create: one workspace verb stops every
  session but the main session's, removes every bind file of the workspace's key,
  deletes that key's brief directory, pauses the scan and job cron rows, marks the
  workspace stopped and retires the closed sessions in overlord's db, then reports
  what closed and what failed. Run by the main session. Invoked as
  `/workspace-stop [KEY|NAME]`.
compatibility: >-
  Runs on the overlord host, on a workspace launched by workspace-create: the `overlord` CLI on PATH and overlord's
  daemon (`overlord daemon`).
disable-model-invocation: true
---

# Overlord stop

`/workspace-stop` stops every session of the workspace but the main session's.

## Critical constraints

- Run it only when the user invokes `/workspace-stop`.
- Pass `--close-working` only after the user confirms the sessions listed as mid-subject.
- Stop with `overlord stop --project <workspace>`; it acts on that workspace's recorded sessions only, never on another workspace and never on the main session.
- Report a stop that `failed` or a session still running as is; do not retry it blindly.

`<workspace>` is this workspace's project key or its name (`overlord workspaces` lists both). Without `--project`, `overlord stop` uses `$OVERLORD_KEY`.

## 1. Stop

Run `overlord stop --project <workspace>`.

- Sessions mid-subject (`status` `working`): it stops with `needs` (exit 2), lists them under `working`, and closes nothing. Name them to the user; rerun with `--close-working` once they confirm.
- Otherwise it:
  1. stops every session but the main session's and checks with the daemon that each one is gone;
  2. marks the workspace stopped (`workspaces.stopped_ts`);
  3. deletes the key's brief directory;
  4. retires the stopped sessions in the db;
  5. pauses the workspace's cron rows: each source's `scout-scan:<source>` and the job's `supervisor-pass`.
- Open subjects stay open, held by their retired sessions.

## 2. Report

One line per entry of `closed` and `failed`: the session, then closed or failed with its `error`.
Then `briefs_deleted`, and the paused cron rows (`scout_scan` by source, `supervisor_pass`; null when the workspace has none).
