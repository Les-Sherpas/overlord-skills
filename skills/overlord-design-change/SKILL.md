---
name: overlord-design-change
description: Change an interface (a web page, an app screen, a document layout) in an Overlord ticket — critique what exists, then either publish 3 to 4 alternatives for the user to choose or build exactly the specified shape. Use when a worker's ticket changes, revises or reworks anything a user sees.
---

# An interface change in Overlord

1. Critique what exists first: the `impeccable` skill's `critique` when you have it, else your own review of
   hierarchy, layout, copy, accessibility and edge cases. Fix every problem it finds.
2. The shape is open (the user names a problem or a goal, not the layout): build 3 to 4 alternatives (`impeccable`
   `design` or `harden` when you have it) in one HTML artifact, publish it with `artifact_publish` (`overlord lavish
   design` prints the design block; the `lavish` skill adds its guidance when you have it), and end your turn. The
   user's choice and comments arrive in your chat. Build only the chosen one. This artifact is their review surface:
   the choice is made there, never relayed through the main session, and it is no exception you need a `question`
   for.
3. The shape is specified (their words, an annotated screenshot or the ticket): no alternatives round. Build exactly
   that, critique the result as in step 1, fix what it finds, and decide unspecified details in the app's patterns.
4. Note the alternatives and the chosen one on the ticket.

Not a design change: a backend-only refactor, or a defect with one obvious fix.
