---
name: voice
description: >-
  Writes in Loup's voice. Use before sending or drafting any message in Loup's name or as him: a Slack or
  WhatsApp message, an e-mail, an iMessage, a GitHub comment posted as Loup, a todo reply draft. Reads the
  current Voice prompt from overlord (Loup's override in Settings → Prompts, else the shipped default) and
  writes the message in that voice. Not for a session's own messages to other sessions or to the main session.
compatibility: >-
  Runs on the overlord host: the `overlord` CLI on PATH. Invoked as `/voice`, or on its own before a message
  in Loup's name.
---

# Voice

A message sent in Loup's name reads as Loup wrote it. This skill holds no copy of his voice: the text lives in overlord, where Loup edits it.

## Critical constraints

- Run `overlord prompt show --id voice` before every message and read its whole output; an edit in Settings → Prompts applies at once, so a copy from an earlier read may be stale.
- When the command fails (no `overlord` on PATH, no workspace), tell whoever asked for the message and stop; send nothing in a guessed voice.
- Send a message in Loup's name only when the task asks you to send it; otherwise hand back the draft.

## When to use

- Use for any message sent or drafted in Loup's name, on any channel: Slack, WhatsApp, e-mail, iMessage, a GitHub comment or review posted under his account, a todo reply draft.
- Skip for your own `agent://` messages to other sessions or to the main session, ticket notes, commit messages and pull request text; write those in your own words.

## Write the message

1. Run `overlord prompt show --id voice`. It prints Loup's override when he wrote one in Settings → Prompts, else the shipped default.
2. Write the message in that voice: its language, length, greeting and sign-off habits, and what it says to avoid. The prompt wins over your own style.
3. Send the message or hand back the draft, as the task asked.
