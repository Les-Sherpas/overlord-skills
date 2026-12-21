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
| `overlord-agent-native-code` | How code is written in Overlord's repositories for the next agent to maintain: findable names, explicit data flow, invariants, tests as specification. |
| `overlord-delegate-to-omp` | What an Overlord change leaves to omp, where Overlord may add its own layer, and what a pull request says when omp lacks something. |
| `overlord-design-change` | How an Overlord worker takes an interface change: critique first, then alternatives when the shape is open or exactly the specified shape. |
| `overlord-lead-replies` | Right and wrong replies, silences and question cards for the Overlord main session. |
| `overlord-lead-sessions` | How the Overlord main session reads, dispatches, unblocks, cleans up and retires its sessions. |
| `overlord-pull-request` | A worker's pull request from merge slot to merge: gate, self-review, readiness, what the land sends back, trains, titles. |
| `refine-document` | Rewrites one document to be factual, concise and organised for a declared reader. |
| `research` | Answers a research question through a seven-stage pipeline into a fully cited report. |
| `scan-code-quality` | Scans a codebase for structural quality issues and ranks them with refactor suggestions. |
| `strip-legacy-content` | Rewrites documents to describe only the current state, keeping what it removes in a changelog file. |

## Layout

`skills/<name>/SKILL.md` (one level, omp's layout) and `.omp-plugin/marketplace.json`, whose `overlord-skills` plugin is the
repository root (the only local plugin; the others link to a repository). A skill's own files (`references/`, `scripts/`) stay under its directory.

## License

MIT.

## Checks

`just check` (CI runs it on each pull request: `.github/workflows/check.yaml`) fails when a skill's frontmatter `name` is not its
directory or its `description` is empty, when this README's table lacks a skill or lists one that is gone, or, on a pull
request, when a skill file changed and the local plugin's `version` did not (linked plugins are exempt).

## Releasing a change

Overlord installs this repository unpinned, from `main`: whatever lands on `main` reaches every session at its next
refresh. `main` takes changes only through reviewed pull requests merged through Overlord's merge slots, never a direct
push.

omp installs a plugin into a cache keyed by its catalog `version`: bump `version` in `.omp-plugin/marketplace.json` with
every change to a skill, or `omp plugin upgrade` finds nothing new.
