# overlord-skills

The agent skills of [Overlord](https://github.com/spare-cycles/overlord), as an [omp](https://github.com/can1357/oh-my-pi)
marketplace. Overlord adds this repository as its default skill source (Settings → Skills) and omp loads the skills;
omp alone can load them too: `omp plugin marketplace add spare-cycles/overlord-skills`, then
`omp plugin install overlord-skills@overlord-skills`.

Every skill is optional: no Overlord prompt requires one.

`impeccable` is not in this repository: the catalog's `impeccable` plugin links to
[`pbakaus/impeccable`](https://github.com/pbakaus/impeccable) (Apache-2.0), pinned to a commit; install it with
`omp plugin install impeccable@overlord-skills`.

| Skill | What it does |
|---|---|
| `brainstorm` | Turns a half-formed idea into a design the user approves before any code is written. |
| `bugfix` | Takes a bug report to a merged fix: reproduce, root cause, failing test, fix, reviewed pull request. |
| `cite-or-refuse` | Answers only from official sources it cites, and refuses when none exists. |
| `fact-check-document` | Verifies every factual claim of a document against a tiered evidence hierarchy. |
| `feature` | Ships a feature from a description to merged pull requests, with tests and a fresh-context review. |
| `lavish` | Turns complex answers into reviewable HTML artifacts through `overlord lavish` (vendored from `kunchenguid/lavish-axi`). |
| `refine-document` | Rewrites one document to be factual, concise and organised for a declared reader. |
| `research` | Answers a research question through a seven-stage pipeline into a fully cited report. |
| `sanitize` | Takes a codebase to a merged clean-up: parallel diagnostics, assessed defects, fixes, pull request. |
| `scan-code-quality` | Scans a codebase for structural quality issues and ranks them with refactor suggestions. |
| `strip-legacy-content` | Rewrites documents to describe only the current state, keeping what it removes in a changelog file. |
| `voice` | Writes in Loup's voice, reading the Voice prompt from Overlord. |
| `workspace-create` | The main session's procedure: starts and runs a workspace of agent sessions on Overlord (with its eval harness). |
| `workspace-restart` | Starts a running workspace's main session again on a fresh agent session. |
| `workspace-stop` | Stops a workspace. |

## Layout

`skills/<name>/SKILL.md` (one level, omp's layout) and `.omp-plugin/marketplace.json`, whose `overlord-skills` plugin is the
repository root (the only local plugin; the others link to a repository). A skill's own files (`references/`, `scripts/`, `evals/`) stay under its directory.
`lavish` keeps its upstream `LICENSE`; its `npx -y lavish-axi` is `overlord lavish`.

## Eval tooling

`workspace-create` has an eval harness (`skills/workspace-create/evals`). `just evals-test` runs its tests with no model
call and the scrub check (`scripts/eval-scrub.ts`) over every file under `skills/`; `just evals-run r<N>` runs a ratchet
round against OpenRouter.

## License

MIT; `lavish` under its own license.

## Checks

`just check` (CI runs it on each pull request: `.woodpecker/check.yaml`) fails when a skill's frontmatter `name` is not its
directory or its `description` is empty, when this README's table lacks a skill or lists one that is gone, or, on a pull
request, when a skill file changed and the local plugin's `version` did not (linked plugins are exempt).

## Releasing a change

Overlord installs this repository unpinned, from `main`: whatever lands on `main` reaches every session at its next
refresh. `main` takes changes only through reviewed pull requests merged through Overlord's merge slots, never a direct
push.

omp installs a plugin into a cache keyed by its catalog `version`: bump `version` in `.omp-plugin/marketplace.json` with
every change to a skill, or `omp plugin upgrade` finds nothing new.
