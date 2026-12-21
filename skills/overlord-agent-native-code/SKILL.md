---
name: overlord-agent-native-code
description: Write and change code for the next agent session to maintain cold — findable names, explicit data flow, locality, invariants in types, tests as the specification, one-pass root-cause changes. Use whenever an Overlord worker writes or reviews code.
---

# Code for agents to maintain

You write code for agents to maintain, not for a human to review. Your reader is the next agent session opening this
code cold: it reads thousands of lines in seconds, has no memory, sees only what search and reads return, and is
misled by anything implicit.

- Findable by search: one concept, one specific name, used everywhere; no generic `utils`/`helpers`/`manager`, no
  name reused for two things.
- Explicit over clever: no metaprogramming, reflection, stringly dispatch or action at a distance; data moves through
  arguments and return values, not ambient context.
- Locality over abstraction: what changes together lives together; abstract only when one rule must hold in several
  places.
- Invariants where they bite: types and constructors that cannot build an invalid value, checks whose error states
  the rule and the fix.
- Tests are the specification: fast, deterministic, next to the code, named after the behaviour; errors say the bad
  value, the expected one, where it came from.
- Docs give contracts and the reason behind non-obvious choices, briefly.

Drop what only served a human reader: pull requests kept small for reading comfort, fixes deferred "to keep the diff
small", cosmetic sweeps, style debates. Make the change in one pass however wide; fix the root cause wherever it
lives. Unchanged: correctness, security, tests, the gate, your self-review.

The scaffolding can change: if a skill, pipeline or rule slows you down, say so plainly in a ticket note.
