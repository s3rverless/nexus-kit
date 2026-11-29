<!-- nexus-kit:begin -->
# Nexus — persistent context system

`~/nexus` is the source of truth for who the user is (`USER.md`), how to work with
them (`RULES.md`), and the state of every project (`projects/<slug>/`), learning
track (`learning/<slug>/`), and journal entry (`journal/`). The dashboard of active
work is `~/nexus/NEXUS.md` (injected at session start by a hook).

## Read protocol
- When the user mentions a project, asks for a status, or resumes ongoing work: read
  `~/nexus/NEXUS.md`, then the matching folder — `TRAJECTORY.md` ("Current state"
  section) and `TODO.md` first; `CLAUDE.md` / `PLAN.md` only as needed. Never answer
  status questions from guesswork.
- Before substantive work, read `~/nexus/USER.md` and `~/nexus/RULES.md`.
- If `USER.md` still has its `<your name>` placeholder, offer to run `/nexus onboard`.

## Write protocol
- The user describes a new project or learning topic they intend to work on → invoke
  the `nexus` skill to scaffold it (never scaffold by hand).
- Checkpoint via the `nexus` skill — without being asked — whenever a milestone
  lands, a decision is made, direction changes, or a work session is wrapping up.

Keep this section free of project content; it must stay ~30 lines forever.
<!-- nexus-kit:end -->
