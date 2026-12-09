---
name: workspace-restart
description: >-
  Starts the main session of a workspace that is already running on a fresh agent session:
  `overlord restart` starts the workspace's main session by name as an rpc child of overlord's
  daemon, rewrites every session's brief (a notice to each session holding a ticket whose brief
  changed) and returns the subject table from overlord's SQLite db. Use after the main session's
  agent died.
  Invoked as `/workspace-restart KEY|NAME`, e.g. `/workspace-restart "secret garden"`.
compatibility: >-
  Runs on the overlord host, on a workspace started by workspace-create: the `overlord` CLI on PATH, overlord's daemon
  (`overlord daemon`).
disable-model-invocation: true
---

# Workspace restart

Restarts a running workspace's main session on a fresh agent session; this session then acts as that main session.

## Critical constraints

- Run this skill only on the user's explicit `/workspace-restart` invocation: it takes over a live workspace's main
  session identity.
- Add `--force` to `overlord restart` only on the user's word: it stops the main session's running rpc child.
- Spawn and retire sessions only as workspace-create's "Scaling the workspace" says.
- Reach every session by message (`write` to its `agent://<pid>`), the main session above all: this skill types
  into no session (Lead System rule `no-typing`).
- Sessions never ask the user anything directly; the briefs this restart rewrites tell them so (Lead System rule
  `sessions-never-ask`).
- Delegate real work (Lead System rule `delegate`): rebrief a stalled session smaller, reassign it or replace it, per
  `~/.agents/skills/workspace-create/SKILL.md` section "A session that stalls".

## Argument: workspace key or name

`<workspace>` is the workspace's project key (starts with `/`) or its name.

When it is missing: run `overlord workspaces` (each workspace's key and name) and `overlord status --project <key>`
(that workspace's sessions), show the result, ask which workspace, and start nothing.

## Step 1: read the Lead System and workspace-create in full

Read both now, in full; they are the current version of everything the main session does, and a pointer to them is
not enough:

- the Lead System, the main session's standing rules (Settings → Prompts → Lead System): `overlord prompt show --id lead-system`;
- `~/.agents/skills/workspace-create/SKILL.md`, every section from the top to "Ending the workspace".

## Step 2: run overlord restart

```
overlord restart --project <workspace> --model <the main session's model>
```

Run it from any directory. The main session starts in the directory the workspace records, else in
`$OVERLORD_STATE_DIR/workspaces/<key-slug>/`; a recorded directory that is gone refuses the restart before anything
else. `overlord restart`:

1. Picks the main session: `--main <name>` when given, else the one the db records.
2. Exits 2 with `needs`, changing nothing, when the main session still runs as an rpc child or the db records no main
   session (see "overlord restart needs: exit 2").
3. Starts the main session by name on a fresh agent session, in a home labelled `🧭 main · <workspace name>` in the
   workspace's directory, and records it in the db.
4. Rewrites every session's brief from the current rules. When they changed, each session holding a ticket gets one
   `[brief] Re-read your brief` notice (`rebriefed`); idle sessions read it on their next dispatch. A
   home with no running agent gets one started now on its brief (`started`). A session whose home is gone is listed in
   `pane_gone`.
5. Returns the table.

## overlord restart needs: exit 2

| `needs` case | Action |
|---|---|
| The main session still runs as an rpc child (two main sessions side by side) | Show the user what it found and ask; rerun with `--force` only on the user's word. |
| No main session recorded | Ask the user which one; rerun with `--main <name>`. |

## overlord restart output

| Key | Action |
|---|---|
| `main` | Keep it as `MAIN`. |
| `rebriefed`, `started` | Count them for the reply. |
| `pane_gone` | Each session listed is the user's decision: write a Keep in mind note naming it (Lead System rule `keep-in-mind`). |
| `table` | Leave it out of the reply. |

## Reply to the user after overlord restart

Answer the user, who ran the restart, in one line: the main session is back, and how many sessions were rebriefed or
started. Leave out the table; the user asks for it when wanted (Lead System rule `quiet`).

When `overlord session list --project <workspace> --all` is empty after the restart (no live session, no db rows),
the workspace has no worker sessions left: say so; `overlord spawn` adds them on the user's word.

## Step 3: act as the main session

Act as the Lead System (`overlord prompt show --id lead-system`), then the Lead Personality (`overlord prompt show --id lead-personality`), and `~/.agents/skills/workspace-create/SKILL.md` section
"Be the main session" and every section after it, with `MAIN` and the db. `overlord status --project <workspace>`
shows each session.
