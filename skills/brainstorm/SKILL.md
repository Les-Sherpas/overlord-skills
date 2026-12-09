---
name: brainstorm
description: >-
  Turns a half-formed idea into a design the user has approved before any code is written:
  classifies the work as a spike, a bounded change or an architectural build, asks the questions
  that matter, weighs two or three approaches, and on the architectural path writes the approved
  design to a spec file. Use before building something whose requirements or shape are not settled,
  and when the user says "let's brainstorm", "design this", "how should we approach X". The approval
  gate holds on every path: implementation starts only after the user approves the intent.
---

# Brainstorm

`$SKILL_DIR` below stands for this skill's directory (the one holding this file).

## The gate

No implementation (no code, no scaffolding, no implementation skill) until you have told the user
what you intend and they have said yes. The design scales with the task; the gate does not. Present,
then stop: presenting and starting in the same breath skips the gate. Each task gets its own
approval; approving a spike does not approve keeping its code.

## Classify first

Say the classification out loud so the user can override it.

- **Spike**: a feasibility question whose output is an answer, not code you keep. State the question
  and the probe in 2-3 sentences, get a nod, find out as cheaply as correctness allows, report a
  recommendation. Anything built is throwaway.
- **Bounded**: a scoped change to a flow that already exists in this repository. No existing flow to
  change → not bounded. Ask the questions that matter, present a short design in chat (approach,
  files touched, testing), wait for yes. No spec file.
- **Architectural**: a new project or subsystem, or a change to how components fit together or to
  interfaces others depend on. Full process below.

In doubt, take the heavier path. Complexity found mid-task upgrades the path: stop and say so.
Nothing downgrades.

## Architectural path

1. **Context.** Read the files, docs and recent commits. A request spanning several independent
   subsystems gets decomposed first; brainstorm the first piece.
2. **Questions**, one per message, multiple choice where possible: purpose, constraints, success
   criteria.
3. **Approaches.** Two or three, with trade-offs, your recommendation first. Cut every feature the
   goal does not need.
4. **Design**, in sections sized to their complexity (architecture, components, data flow, errors,
   testing), approved section by section. Units with one purpose and a clear interface; in existing
   code, follow its patterns and fix only the problems that block this work.
5. **Spec.** Write it to `docs/specs/YYYY-MM-DD-<topic>-design.md` (or where the project keeps
   specs) and commit it on the work's branch; it ships with the first implementation pull request.
   Reread it once for placeholders, contradictions and requirements open to two readings, and fix
   them. A sub-agent may review it with [references/spec-reviewer-prompt.md](references/spec-reviewer-prompt.md);
   only issues that would derail implementation block.
6. **User review.** Ask the user to review the spec file; implementation starts once they approve.

## Visual companion

A browser tab for mockups, layouts and diagrams. Offer it only when a question is genuinely clearer
shown than told, the first time that happens, in a message holding nothing else. Accepted → read
[references/visual-companion.md](references/visual-companion.md) and start it with
`$SKILL_DIR/scripts/start-server.sh --open`. Even then, use it only for visual questions; text
questions stay in the terminal. Declined → don't offer again.
