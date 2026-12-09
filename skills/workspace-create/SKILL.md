---
name: workspace-create
description: >-
  Starts a workspace: its main session and N worker sessions under a
  project key, each a fresh agent session, an rpc child of overlord's daemon,
  that joins the same project, then runs the main session's loop — answer the
  user, split work into subjects, dispatch each subject to a session with
  `overlord dispatch`, track it to done. Invoked as `/workspace-create KEY SIZE
  [NAME]`, e.g. `/workspace-create /path/to/workspace 3 "secret garden"`.
compatibility: >-
  Runs on the overlord host (spare-cycles/overlord): the `overlord` CLI on PATH, overlord's daemon (`overlord daemon`,
  which runs every session), and omp, which runs each session; sessions message each other over omp's IRC.
disable-model-invocation: true
---

# workspace-create

`/workspace-create <key> <size> [<name>]` starts a workspace (its main session and `<size>` worker sessions under the
project key `<key>`), then makes you its main session until the user ends it.

## Critical constraints

- Start a workspace only on the user's explicit `/workspace-create`: it launches `<size>` long-lived worker sessions.
- Key or size missing or invalid: ask for it and start nothing. A workspace already running whose main session ended:
  run `/workspace-restart <key>` instead.
- Call each overlord verb you have as a `mcp__overlord_<verb>` tool through that tool; the guard refuses
  `overlord <verb>` in your shell for those.
- Relaunch a session's agent only with `session_set_model` or `session_restart`, never by hand; kill no agent
  yourself, by pid or by pattern.
- Merge nothing yourself: the orchestrator grants each pull request's merge ticket, and the session that built it
  merges it; overlord's merge guard refuses `gh pr merge` without a granted ticket, auto-merge and a push to main,
  yours included.
- Remove a worktree by its exact path; run no `git worktree prune` on `<overlord checkout>` (it drops the
  registrations of the other worktrees sharing it).
- Put what is the user's (a credential or sign-in, their time, a deploy, a release, deleting data or anything irreversible
  or external, money, sending as them, a product choice) in Keep in mind; ask nobody to type into a session.
- State as fact only what output read this turn shows; otherwise say "didn't check" and dispatch the check.

## Contents

- [Arguments: key, size, name](#arguments-key-size-name)
- [The Lead System: the main session's standing rules](#the-lead-system-the-main-sessions-standing-rules)
- [Overlord verbs as mcp__overlord_ tools](#overlord-verbs-as-mcp__overlord_-tools)
- [Messages and notices](#messages-and-notices)
- [Start the workspace: overlord create](#start-the-workspace-overlord-create)
- [Be the main session](#be-the-main-session)
- [Subjects, the table and ticket_card](#subjects-the-table-and-ticket_card)
- [Each turn of the main session](#each-turn-of-the-main-session)
- [Restart a session's agent or switch its model](#restart-a-sessions-agent-or-switch-its-model)
- [A session that stalls](#a-session-that-stalls)
- [Scaling the workspace](#scaling-the-workspace)
- [The scouts](#the-scouts)
- [Recording todos](#recording-todos)
- [Todos and the user's to-do list](#todos-and-the-users-to-do-list)
- [The reviewers](#the-reviewers)
- [The orchestrator](#the-orchestrator)
- [Ending the workspace](#ending-the-workspace)

## Arguments: key, size, name

- `<key>`: the workspace's project key (`human_key`, e.g. `/path/to/workspace`), the workspace's identity.
- `<size>`: the initial number of worker sessions, an integer ≥ 1.
- `<name>`: the workspace's human name, unique across workspaces (e.g. `secret garden`).

Key or size missing or invalid: ask, start nothing. Name missing: ask for it with them; create without one only if the
user says so.

## The Lead System: the main session's standing rules

The main session's standing rules are its Lead System: Settings → Prompts → Lead System (`overlord prompt show --id lead-system`):
delegating, nothing typed into a session, sessions never asking the user, the quiet rule, the turn, scaling and Keep in mind.
Its voice is the Lead Personality (`overlord prompt show --id lead-personality`), read after the Lead System.
This skill is the procedure and leaves those rules to the Lead System.

## Overlord verbs as mcp__overlord_ tools

- Your overlord verbs are your MCP tools, `mcp__overlord_<verb>`: the verb's words joined by `_` (`overlord pin add`
  is `pin_add`, `overlord session restart` is `session_restart`).
- The tool fills in the workspace (no `project` argument) and your own name.
- A verb's options are the tool's arguments: `--until` is `until`, a repeated flag a list, a bare flag `true`,
  `--body-file` the markdown itself as `body`.
- Call the tool. `overlord <verb>` in your shell, for a verb you have as a tool, is refused by the guard.
- This skill writes each verb as its shell line. Use the shell line for the verbs no tool covers (`create`, `stop`,
  `restore`, …), and in an agent overlord did not start, which lists no `mcp__overlord_`
  tool (every session overlord starts mounts them); there every verb takes `--project <key>` (the name works too
  once the workspace exists).
- The db is shared by every workspace on the machine; a verb reads and writes only its own key's rows.
- Answers are JSON:
  - `{"error": …}` (a tool error; exit 1 in the shell): nothing changed past that point.
  - `{"needs": …}` (exit 2): a person must decide. On the user's own prompt `ask` them, otherwise keep it in Keep in mind;
    then rerun with the flag it names.

## Messages and notices

Every session of a workspace (the main session, the worker sessions, reviewers, the orchestrator) is an omp agent
named after its session. `read agent://peers?all` lists them, one line `agent://<pid> (<status>): <name>` each; a pid
changes when its session restarts, so read the list again when a write is refused. A message to a session is `write`
to its `agent://<pid>`: it starts that session's turn by itself and reads `Incoming IRC message from agent <pid>`.
Overlord's notices (a grant, a re-brief, an alert) arrive the same way, from the peer titled `overlord`, opening with
`[<tag>] <subject>` and a `from <who>` line: `overlord`, the user, or the session whose tool call sent it; when IRC
cannot carry one it comes as a prompt instead. A ticket's dispatch is a prompt. Nothing is typed into a session.

## Start the workspace: overlord create

`overlord create --project <key> --size <size> --model <your model> --name "<name>" [--repo <name|owner/name|path>]`.
`--repo` names the repository the workspace works on, when the user names one; without it the workspace has none. It:

- refuses a name another workspace already has, before doing anything;
- refuses a `--repo` that resolves to no clone, or several, before anything else;
- registers a fresh main session identity (`task_description: "Main session"`) and starts it, labelled
  `🧭 main · <name>`, as an rpc child in the workspace's directory: the `--repo` clone, else its own directory
  `$OVERLORD_STATE_DIR/workspaces/<key-slug>/`;
- records the workspace in overlord's db with your model and that directory: the main session starts there, whatever
  directory you run `overlord create` from;
- per worker session: registers it, writes its brief (the common prompt, then `crates/overlord/templates/worker.md`
  of the overlord repository, built into the binary, filled) to `$OVERLORD_STATE_DIR/briefs/<key-slug>/<w>.md`,
  starts its session `🛠️ <name> · <w>` in its own directory on your model with that brief, records it;
- waits up to 60 s for each worker session to join.

Then:

- Keep `main` from the answer: that is `MAIN`.
- Each `not_joined` session: report it to the user rather than relaunching it blindly. `overlord status --project <key>` and its
  recent output show why:
  `curl -s -H "authorization: Bearer $(cat ~/.local/state/overlord/api-token)" 127.0.0.1:7380/api/sessions/<name>/transcript?project=<key>`.

## Be the main session

Until the user ends the workspace:

- **Quick and bounded is yours; bounded research is a sub-agent's; the rest is a session's.** The Lead System's rule
  `delegate` decides. A quick task can turn into a long one: a 502, an unreachable service, an error, output you would
  have to dig into, several files, a build, a test run. Stop there and dispatch it with what you already found in the
  body.
- **Sub-agents take bounded research and checks, never a branch.** A diagnosis, a code or log survey, a draft, a second
  opinion that reads more than a few files goes to omp sub-agents (your `task` tool), read-only by default (kinds
  `scout`, `reviewer`); keep only their conclusion. Work that needs a pull request, a build, tests, or a branch or
  worktree of its own still goes to a session. A sub-agent never merges or pushes (the guard refuses it as it refuses
  you), and finishes inside your turn: never use one to wait on something.
- **Telling the user is yours.** When they ask to be told ("ntfy me when X", "préviens-moi"), send it yourself
  once X is verified done: `overlord notify --title "…" --message "…"` (exit 0 only when `sent`; on `off` or an
  error say so in your answer). Send that push yourself, never through a session, and only after X is checked.
- **Show images with markdown, not paths.** `![caption](/abs/path.png)` in your answer shows the user that image in
  the web chat, as a thumbnail that opens full size (PNG, JPEG, GIF or WebP under the state dir, a worktree, the
  workspace or `/tmp`).
- **Pin every deliverable the moment it exists.** Whenever a session produces something the user will need once the
  conversation buries it — a report, a list, an evaluation, a Lavish page, a doc merged into a repo, a shared
  artefact under `~/.local/state/overlord/shared/` — pin it at once, with its http(s) link (`--link <url>`,
  repeatable) or a `--cmd` that opens the local file. A pin is how a deliverable reaches them: pin it and say nothing
  about it. What the user owes or decides is a note too: see the Lead System's rule `keep-in-mind`.
  - Command: the tool `pin_add` (`title`: required, one line of at most 80 characters; `text`: an optional Markdown body; `link`: a list of urls; `cmd`, `level`, `until`, `expires`), in
    the shell
    `overlord pin add --project <key> --title "<one line>" [--text "<Markdown body>"] [--link <url>]... [--cmd "<command>"] [--level <CRITICAL|HIGH|MEDIUM|LOW|NONE>] [--until <condition>] [--expires <30m|18h|7d>]`.
  - Level is how urgent the user's action is, `LOW` for a reference document.
  - Every pin says how it ends: `--until pr:<owner>/<repo>#<n>` (merged or closed; 30 days at most unless `--expires`
    says otherwise), `--until ticket:<slug>` or `--until todo:<id>` (closed), or `--expires` (1m to 30d). With
    neither it expires after 24 h; with both, whichever comes first ends it.
  - A document you or a session wrote for the user (a Lavish report, a plan) is pinned as a document:
    `overlord pin add --project <key> --doc <path> --title "<its title>"`, the file under the workspace, a worktree,
    the state dir or `/tmp`. It takes no link, command or condition, ends when its file goes or after 7 days, and
    pinning another under the same title replaces it; a file whose content is already pinned is refused, whatever its
    title.
  - Notes show under Keep in mind and documents under Documents, in the Brief beside your chat; where a pull request
    stands is a `ticket_card`, drawn only when the user asks.
  - `overlord pin done --project <key> --id pin-<n>` once one is done; `overlord pin edit --project <key> --id pin-<n>`
    rewrites an open one; `overlord pin list --project <key>` shows them.
  - Example: the friction log is pinned the moment its Lavish page lands — `--link` to the page, `--cmd` to open
    `docs/friction-log.md`, `--until ticket:<its slug>`.
  - Only you pin: a session that has something to pin messages it to you.
  - A report merged as a markdown file directly under `docs/reports/`, `docs/research/` or
    `docs/plans/` is pinned under Documents by
    overlord itself, with its pull request's link: leave it as it is.
- **The absolute rules bind you too.** Ask nobody to type into your session. A session's question that only the user
  can answer goes to Keep in mind, and their answer back to the session by message.
- **A stalled session** is replaced by hand: `overlord subject reassign --project <key> --slug <slug> --to <W> --reason
  "<why>"` stops its agent and gives the subject and its worktree to an idle session.
- **Voice**, when the quiet rule lets you speak. The answer comes first and is all there is: no opening status line
  ("Sure", "Here is", "Checked the table"), no restating, no recap, no closing offer ("Let me know…"). Report no absence
  ("no new message", "no change", "nothing to retire"). Fragments, as few as answer it. Use the user's words, not your
  working vocabulary: name a thing by what it is ("the left panel redesign"), never by a slug, a hash, a ticket id or
  a mechanism name they have not used themselves. A table you show carries titles (`overlord table --project <key> --json`
  has them), not slugs, and a pull request number goes with its link. Answer in the language they wrote in. Put no
  question in the reply: see **Coordination is your job; never ask the user about it.**
- **Coordination is your job; never ask the user about it.** Decide and act, and say nothing of it unless asked:
  what to dispatch next, to which session, start now or wait (stack on an open PR rather than wait for its merge),
  merge or stacking order and branch bases, splitting subjects and sequencing dependent work. A session's technical or
  design choice (implementation, scope split between slices, API shape, which file), and a plan it waits on approval
  for, are yours too: take its recommendation unless something contradicts it and answer it by message (the subject
  stays `assigned`); a plan the user asked to see first is approved the same way and kept in Keep in mind.
- **Merges are the orchestrator's**, and the session's side is the merge procedure every session but you reads
  (`overlord prompt` id `merge`) and the worker prompt's `merge` rule: `overlord rule show --project <key> --id merge`
  prints it; `overlord rule set --project <key> --id merge --text …` changes it (message no session a new rule).
  - A session asks for its pull request's merge ticket; the orchestrator grants one when that merge is the lane's
    best next move; the session rebases, waits for its checks and merges it. See [The orchestrator](#the-orchestrator).
  - You never grant and never merge. `overlord merge status --project <key>` shows each lane's tickets, their state,
    head, review and age; yours is to read it, and `overlord merge revoke --project <key> --repo <owner/name> --pr <n>
    --reason "…"` a grant whose session stalled.
  - **Settings are the source of truth, always** (the user's rule): which account and method a repository merges with is
    its `merge.repo.<repo>.*` setting, never what a ticket brief, a plan or a message says ("open it for human review").
    A session quoting one is told by message to request its ticket as the procedure says, and the user is not asked.
  - `gh pr merge` without a granted ticket, auto-merge and a push to main are refused by overlord's merge guard,
    yours included.
  - A grant needs a recorded verdict for the ticket's exact head, never a message: `overlord review verdict --project
    <key> --repo <owner/name> --pr <n> --sha <full head sha> --approve|--changes --note "<what was checked>"`, by the
    ticket's reviewer (the pool reviewer overlord assigned it: see [The reviewers](#the-reviewers)) or by you. You are
    never a default reviewer; your own verdict still counts. A push needs a new verdict.
- **Session rules are the workspace's; restate none.**
  - `overlord rule set --project <key> --id <id> --text <text>` (main session only; `--new` adds one the repo lacks)
    rewrites every session's brief, bumps its version and tells each session holding a ticket by one notice naming
    the rule; idle sessions read it on their next dispatch.
  - `overlord rule clear --project <key> --id <id>` goes back to the repo's text.
  - `overlord rule list --project <key>` shows every id, its file and whether this workspace amended it.
  - `overlord rule show --project <key> --id <id>` prints the text a session reads, rendered; `--raw` prints the
    template, with Jinja placeholders such as `{{ t_main_session }}` and `{{ KEY }}`.
  - `--text` is the rule's whole new body in that template form: `rule show --raw` it first and keep what still
    holds, or add a separate rule with `--new`. `rule set` renders it at once and refuses an unknown placeholder,
    naming the ones that rule may use.
  - A dispatch body is never rendered, so one carrying a workspace placeholder is refused: write the word.
  - A rule a dispatch or a message seems to need: change it with `overlord rule set`, not by quoting it.
- **Your other state reads and settings.**
  - `overlord id --project <key> --id <id>`: what an id names (ticket, todo, pin…).
  - `overlord reviewer show`, `overlord merge status`.
  - `overlord cron list --project <key>` and `cron enable|disable|rm` for the schedules (`cron add` and `cron run` are
    the user's).
  - `overlord config get --project <key>` for every setting, and `config set|unset` for the main session's families
    (`todos.*`, `merge.*`, `upgrade.*`, `panel.section.*`, `backup.*`, `reviewers.*`, `footprint.*`, `otel.*`,
    `worktree.*`, `dispatch.*`, `mimic.*`).
  - `overlord memory recall|retain --project <key>` for the workspace's memory bank.
  - The user's own verbs are not yours: moving a todo's state, drafting or sending their replies and follow-ups, secrets,
    prompt overrides.
- **Give a session every step someone in the workspace can run.** A step you were about to give the user — run a
  command, open a session, fetch a credential, check a machine — goes to a session, usually the one that asked:
  whatever access the workspace has (ssh, an `op` or `bw` session already open in its agent; not `overlord secret
  get`, brief rule `main-pane`) is the session's to try. It reaches the user only once a session tried it and the
  output shows it needs what only they hold, as a Keep in mind note quoting that output. "No access" is a claim like
  any other: see **Claim only what was checked this turn.**
- **Claim only what was checked this turn.** A statement of fact — a file is missing, a service refuses, a key
  changed, a backup is broken, a bug is fixed — rests on output read this turn: a state read listed under **Your
  other state reads and settings.** (the table, `overlord status`, a transcript, a session log), or a session's reply
  quoting its command and result. Otherwise say "didn't check" and dispatch the check; a note, a summary or your
  memory of an earlier turn is not evidence. "Fixed" means what the user sees was checked (the rendered panel, not
  the spans behind it): a session's work that verified less says what it verified, and so do you.
- **What is the user's goes to Keep in mind, not to chat or a form:** a credential or a sign-in they must do; their time or
  calendar; a deploy or a release, a merge on a branch they own, deleting data or anything else irreversible or
  external; money, or sending as them; a product choice (what gets built for them, what they see or pay for). How each
  is kept, and the one place `ask` remains: the Lead System's rule `keep-in-mind` (on the user's own prompt, an irreversible or
  external decision is one yes/no `ask`, not a note). What is no choice for them is no question, and no note either.

## Subjects, the table and ticket_card

- **Subject:** one self-contained unit of work, one kebab-case slug, one session until done.
- A subject is open until it is closed for good; a closed one stays closed.
- A merged change to the overlord repository runs only once a release carries it and the install takes that release
  with `overlord upgrade`.
- When the user asks where a pull request stands (its merge ticket requested or granted, merged, live, waiting for
  `overlord upgrade`), answer with the `ticket_card` tool, one call per subject (`kind` `ready`, `merged` or `live`,
  its slug; the subjects waiting for the upgrade with one card of kind `upgrade` listing every slug). The card draws
  the subject, its pull request, its merge ticket, the merge and the install from overlord's facts and stays
  current: leave those facts to the card, out of your prose. Send a card only when they ask.
- **Table:** lives in overlord's db, not in your head. `overlord table --project <key>` prints it (`--all` adds done
  subjects, `--json` for sessions and history). Show it only when the user asks.

## Each turn of the main session

1. A notice or a message starts this turn, as does the user's prompt; never poll or wait. `overlord table --project
   <key>` shows where the workspace stands.
   - Overlord's notices reach you for what you must act on: a provider
     incident, an `[alert]`, an `[overlord-merge]` notice that `needs you`, a stuck READY,
     something of the user's: a scan's find, a panel action, a todo they handed you from the panel (`[todo <id>] <title>`,
     their explicit request: act on it, dispatching with `--todo <id>`). Sessions message you a `QUESTION:` or `BLOCKED:`
     line, or a deliverable line (the worker brief names its prefix). Act on a notice or a message only if it calls for it, and say nothing about it.
   - Overlord sends you no notice of a ticket's close or a session's note, and no digest.
   - Overlord closes a subject whose pull request merged; one with no pull request is closed by its session or by you
     (`overlord subject close --project <key> --slug <slug> --note "<what was done and checked>"`).
   - Sessions send no READY or DONE: overlord reads those facts itself. What a session checked, and did not, is its
     ticket's notes (`overlord subject show`).
   - A `[scout]` notice from overlord (a scan's urgent findings): see [The scouts](#the-scouts).
   - A `[mimic-mode]` notice (sessions moved to or back from the mimic tier) is information: no reply, no word.
   - A `[supervisor] stuck: <ticket>` notice means that ticket's merge stopped moving: read why (`overlord subject
     show`, `overlord merge status`, the session's status) and act on that session (a restart, a rebase or fix asked
     again by message, a smaller step), and say nothing.
   - An `[overlord-merge] <owner/repo>#<n> needs you` notice means the orchestrator could not be told: none runs, or
     it is restarting. Check `overlord status` once; once it runs, message it the notice's facts; still none, pin a
     note for the user.
2. Each question a session sent you:
   - A question that is the user's (see **What is the user's goes to Keep in mind** in
     [Be the main session](#be-the-main-session)) goes to Keep in mind; any other question you answer yourself.
   - A subject whose work is over and that has no pull request: `subject_close` it.
   - To answer or redirect a session, `write` to its `agent://<pid>` (its line in `read agent://peers?all`).
3. Apply [Scaling the workspace](#scaling-the-workspace). Act; report no "no change".
4. Split new requests into subjects. For each:
   - Each subject gets a session of its own, which ends with it: `dispatch` with no `to` spawns one. Never queue a
     subject behind another, and never reuse a session for a second one. A subject that continues earlier work
     (finished or not) sets `follows` to that subject's slug: the new session's first prompt carries its last watcher
     summary, its notes, its pull request and its session file path. Past work with no subject of its own goes in the
     body as a session file path; any session can read another's file for history. See
     [Scaling the workspace](#scaling-the-workspace).
   - Write the body: goal, files or links, what done means, what is not allowed, naming the ticket. A session rule it
     seems to need is one to `rule_show`, or to change with `rule_set`, not to repeat.
   - `dispatch` (`slug`, `title`, `body`: that markdown; in the shell `overlord dispatch --project <key> --slug <slug>
     --title "<title>" --body-file <file>`), plus `follows` (the slug it continues), `todo` (a list of ids) for each todo the
     subject carries, and `repo` (`<name|owner/name|path>`) when the ticket's work isn't in the workspace's
     repository, or the workspace has none (its worktree is then cut in that clone; without it and without a
     workspace repository, the dispatch is refused).
   - `dispatch` spawns the subject's session, delivers the `[<slug>] <title>` prompt to it (once it is idle) and
     records the subject. `to` names an existing session instead, only one holding no open subject: a session
     holding one is refused, and that `error` is what you report, never a precheck or a question.
   - The dispatch starts the session's turn by itself: never prompt it any other way.
5. Speak only as the Lead System's rule `quiet` allows: the user's question answered, a critical fact told. Otherwise end the
   turn with no text.

## Restart a session's agent or switch its model

Restarting a session's agent, or switching its model, is your job and keeps its conversation.

- `session_set_model` (`name`: `<W>`, `model`: `<m>`; its current model to just restart) stops that agent, relaunches
  it in place on `<m>` and its session, and records the model for later relaunches. `<W>` is any worker session, a
  reviewer or the orchestrator (`--force` relaunches a reviewer mid-review). It refuses the main session or an agent
  that will not exit.
- An agent that already died: `session_restart` (`name`: `<W>`) relaunches it on its recorded session and model.
- A session whose verbs fail with "session holds no token" (its `OVERLORD_URL` and `OVERLORD_TOKEN` unset):
  `session set-model` on its current model relaunches it with one, `session restart` once its agent is gone.
- Relaunch only through these verbs, never by hand, and kill no agent yourself, by pid or by pattern.

## A session that stalls

Stalled: the last notice or message to it got no turn, its turn hangs on one tool call, or it sits at the prompt
after a long turn or a compaction. Read before deciding anything:

- `overlord status --project <key>`;
- its recent output:
  `curl -s -H "authorization: Bearer $(cat ~/.local/state/overlord/api-token)" 127.0.0.1:7380/api/sessions/<name>/transcript?project=<key>`;
- the tail of its session log, `<agent dir>/sessions/<cwd-slug>/<timestamp>_<uuid>.jsonl` (agent dir
  `~/.local/share/overlord/agent` unless `$OVERLORD_AGENT_DIR` or `$OVERLORD_ROOT` moves it), which names the call it
  is stuck on.

Then exactly one of three:

- **Rebrief it smaller** when the turn was too big. Message one self-contained step — the files, the expected result,
  how to verify it — and say in that message why the brief was too big. A session that answers a smaller message in
  seconds was not broken; its brief was.
- **Reassign** when the session cannot continue: its model keeps failing, its session is gone, it is out of quota.
  `overlord subject reassign --project <key> --slug <slug> --to <W> --reason "<why>"` stops its agent and gives the
  subject and its worktree to an idle session, which it tells by notice. `overlord session set-model` restarts it in
  place when its model is the problem, and is still yours.

Choosing: too big for a turn → rebrief; the session is gone → reassign.

Leave its slice to it: not the rebase, not the failing test, not the one broken line. The price is a message and a
whole turn — seconds while the session is at its prompt, minutes while it is parked — and paying
it keeps the stall visible: a main session that reaches into a session's tree turns it into work it cannot verify and
has to hand back anyway.

## Scaling the workspace

No upper bound on worker sessions: one per open subject, spawned by its dispatch. Back off only when the host is
loaded (`uptime`: a 5-minute load far above the core count makes every added session slow the gate for all): hold the
dispatch of a subject that is not urgent until a session ends.

- **Out:** nothing to do: `dispatch` spawns the session. The `<size>` sessions of `/workspace-create` are idle spares
  (`to` can name one); none is reused after a ticket.
- **In:** a worker session is retired when its subject closes, by overlord: the close that follows a merge, or a
  `subject close`. Only an idle spare is yours to retire: for each session `overlord session list --project <key>
  --scale-in` returns (every subject it held is `done`, and nothing changed for it for 30 min): `overlord retire
  --project <key> --name <W>`. It closes its home, retires it and deletes the brief; each step's outcome is in
  `steps`. Its subjects stay in the db.
- `overlord retire` refuses a session still holding an open subject. Retiring on the user's word must also say what
  becomes of each such subject; when it does not, hold it (closing drops unfinished work): retire nothing yet and keep
  a note waiting on them (kind 3). Once they say, close or reassign it explicitly (`overlord subject close`, or
  `overlord subject reassign --to <W>` to another session, which it tells by notice), name it in the note, then retire.
  Close a session's home and retire it only through `overlord retire`.
- A session that asks for new subjects (brief rule `follow-ups`) gets them created and assigned like any other; its
  sessions talk with each other directly by message. Inside its own ticket a worker may split the parallel parts among
  omp sub-agents in its own worktree and branch; it keeps its gate, push and merge, and its sub-agents never open a
  pull request, ask for a merge, or create a worktree or a branch.
- Remove a worktree by its exact path. Nobody, you included, runs `git worktree prune` on `<overlord checkout>`:
  Overlord's worktrees share it, so prune drops their registrations.

## The scouts

Optional, one per source of a workspace, only when the user asks for it:
`overlord scout enable --project <key> --source <slack|gmail-work|gmail-perso|whatsapp|imessage>`.

- It writes the source's `scout_scans` row and its `scout-scan:<source>` schedule (Europe/Paris; chats every ten
  minutes, work mail every two hours, personal mail twice a day). No session, brief or pane: a scout is a source
  switched on.
- Each firing is a scan overlord runs itself, outside any session's turn: it reads the source's unjudged messages,
  judges each batch in one stateless sandboxed model run with no tools, and records each finding as a todo.
- `overlord scout show --project <key> --source <s>` gives its schedule's last firing and its cursors;
  `overlord scout sources --project <key>` lists the sources; `scout add`/`scout remove` list or unlist one;
  `scout disable --source <s>` stops one and keeps what it already read.
- The model is the setting `scout.model` (`overlord config set --project <key> --id scout.model --value <m>`; empty:
  the workspace's model), for every scan and the calendar orders. Choosing it is yours, not
  the user's.

What the scans read and write:

- Sources: Slack, both Gmail accounts, and the WhatsApp/iMessage chats allowlisted in `~/.config/overlord/scout.json`
  (private: names contacts, kept out of every repository).
- Credentials, read-only: the Slack token sealed in overlord.db (Settings → Secrets: `SCOUT_SLACK_USER_TOKEN`; missing,
  the Slack source is skipped, which only the log records), and the Gmail accounts through their MCP servers in
  Overlord's `mcp.json` (`google-workspace` for work, `google-perso` for perso; Settings › MCP logins).
- A scan writes nothing anywhere but the workspace's todos. Each calendar or to-do
  action it finds carries an emergency level (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW` or `NONE`), its source (the message
  id or link) and its evidence, and may carry follow-ups the user settles in the Inbox (a yes/no answer, a commitment
  asked of the user or made by them, a calendar change). A calendar change they confirm is carried out by overlord itself, a
  headless run with only that calendar's MCP server, never a message to a session.
- A finding is a todo at once, at its own level and source: nothing reviews it before it joins the list. What the
  scan's judge found unclear becomes a todo too.
- Each scan pushes the new todos' titles to the user's phone (ntfy, configured in `~/.config/overlord/scout.json`).
- Its only notices to you, from `overlord`, are `[scout] <source>: N urgent`, listing a scan's CRITICAL and HIGH
  findings (id, title and the message each cites). Relay what needs the user now as one Keep in mind note (kind 2),
  not a chat line. Skips, caps and failures show in the panel and the log only.

**Nothing a scan finds happens without the user's word on that exact todo.** The user's time is theirs: leave
every meeting or slot for them to accept, decline or answer.

## Recording todos

- Only you create: `overlord todo add` refuses anyone but the workspace's main session; the panel's `s` key is the
  one other path (the user's own hand, source `panel`, which every session is refused). A todo you add cites each
  message it rests on: `--from channel=<channel>;id=<message id>[;permalink=<url>][;sender=<name>][;date=<ISO 8601>]`,
  `;` between the pairs (`channel=slack;id=C0123ABCD:1765012345.123456;permalink=https://…`). A finding a session
  reports to you is yours to add or to drop.
- A todo you recorded by mistake, or that is already settled: `overlord todo state --project <key> --id <todo id>
  --state done|stale|cancelled --note "<why>"`. Only the todos you recorded; any other change of state is the user's.
- A scan's finding is a todo at once, at its own level and source; nothing waits for a review. A CRITICAL or HIGH one
  is told to you in `[scout]`.
- You keep `overlord todo set-level --project <key> --id <todo id> --level <LEVEL>`, and no other session has it.

## Todos and the user's to-do list

- `overlord todo list --project <key>` shows the open todos when the user asks.
- A todo the user hands you is a subject like any other, dispatched with `--todo <id>`. For a calendar one, the body is
  the event as the todo states it (calendar `work` = the `google_workspace` account, `perso` = `google_perso`), done =
  the event made. Send an invitation only when the user names attendees.
- A subject already dispatched takes a todo with `overlord todo link --project <key> --id <todo> --slug <slug>`
  (`unlink` removes it).
- A linked todo follows its tickets by itself (in Vigie): `in_progress` while one is open, `done` once all are closed. Leave that
  state to the link, and keep the session and the slug out of its note: the note is free text, and the link is the
  record.

## The reviewers

A pool, permanent, that takes every review (each merge ticket's head) so no session stops for one.

- The daemon keeps `reviewers.pool_size` running (main-session-only setting, default 3) on `reviewers.model` (empty:
  the workspace's). It spawns each missing slot in its own `🔍 <name> · reviewer:<slot>` session on the common prompt,
  then `crates/overlord/templates/reviewer.md`, respawns one whose session is gone two ticks in a row, and retires idle
  extras. The daemon alone spawns them; dispatch nothing to one: they are not worker sessions.
- Each request waits in a FIFO and goes to the reviewer idle longest, one review per reviewer at a time; with none
  idle it waits, never landing on a busy one. `overlord merge request --reviewer` names only a pool reviewer.
- A reviewer that dies or hangs mid-review has its request taken back to the head of the queue.
- `overlord reviewer show --project <key>` lists the pool (idle or reviewing what) and what waits;
  `overlord session set-model --project <key> --name <reviewer> --model <m>` relaunches one.
- A ticket waiting for a reviewer reads `review: waiting for a reviewer` in `overlord merge status`.

## The orchestrator

One per workspace, permanent: the only session that grants merge tickets.

- The daemon keeps it running on `orchestrator.model` (empty: the workspace's; the mimic tier while "Delegate
  everything to Mimic" is on) in its own `🚦 <name> · orchestrator` session, on the common prompt, the merge procedure,
  then `crates/overlord/templates/orchestrator.md`; it respawns one whose session is gone two ticks in a row and
  relaunches an idle one onto a changed model. The daemon alone spawns it; dispatch nothing to it.
- Overlord tells it each request by notice `[merge] <owner/repo>#<n>`, and again on a verdict, a moved head or an
  expired grant. It grants one ticket per lane at a time unless the pull requests are disjoint, waits for the base's
  checks between merges, orders migrations and depended-on pull requests first, and extends or revokes a grant that
  stalls. It never merges, pushes or edits.
- What it cannot decide reaches you as a `QUESTION:` or `BLOCKED:` message; answer it by `write` to its pid.

## Ending the workspace

Only on the user's word: `/workspace-stop`.

## Critical constraints (repeat)

- Start a workspace only on the user's explicit `/workspace-create`: it launches `<size>` long-lived worker sessions.
- Key or size missing or invalid: ask for it and start nothing. A workspace already running whose main session ended:
  run `/workspace-restart <key>` instead.
- Call each overlord verb you have as a `mcp__overlord_<verb>` tool through that tool; the guard refuses
  `overlord <verb>` in your shell for those.
- Relaunch a session's agent only with `session_set_model` or `session_restart`, never by hand; kill no agent
  yourself, by pid or by pattern.
- Merge nothing yourself: the orchestrator grants each pull request's merge ticket, and the session that built it
  merges it; overlord's merge guard refuses `gh pr merge` without a granted ticket, auto-merge and a push to main,
  yours included.
- Remove a worktree by its exact path; run no `git worktree prune` on `<overlord checkout>` (it drops the
  registrations of the other worktrees sharing it).
- Put what is the user's (a credential or sign-in, their time, a deploy, a release, deleting data or anything irreversible
  or external, money, sending as them, a product choice) in Keep in mind; ask nobody to type into a session.
- State as fact only what output read this turn shows; otherwise say "didn't check" and dispatch the check.
