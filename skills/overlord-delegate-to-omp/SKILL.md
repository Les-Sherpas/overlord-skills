---
name: overlord-delegate-to-omp
description: The rule for changing Overlord itself — what Overlord leaves to omp, where it may add its own layer, and what a pull request says when omp lacks something. Use before designing or reviewing an Overlord change that touches skills, MCP servers, credentials, sessions, the browser relay, models, memory, jobs, settings or omp upgrades.
---

# Delegate to omp

Overlord runs its sessions on omp. Whatever omp already does, Overlord MUST delegate to omp: no parallel store, copy,
helper or second code path. That covers skills, MCP servers and their OAuth/tokens, credentials, sessions and resume,
the browser relay, natives, models, memory, jobs, settings, and upgrades of omp itself.

Overlord keeps a layer of its own only where omp cannot: multi-session orchestration, per-role allowances, the panel UI.
When a change adds such a layer, its pull request states what omp lacks.

A small capability omp is missing is proposed to the main session as an omp-side change, not worked around in
Overlord. A ticket whose plan would re-implement omp is rewritten to delegate.
