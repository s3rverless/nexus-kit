---
name: status
description: Report where Nexus work stands — the whole dashboard, or one project or learning track. Use when the user asks for a status, what they were working on, or where a project is.
---

# Nexus status

Arguments: an optional project or learning-track name.

- **No name:** read `~/nexus/NEXUS.md` and summarize the dashboard conversationally:
  what's active, what's blocked, what was touched recently.
- **With a name:** slugify it and find `~/nexus/projects/<slug>/` (or
  `~/nexus/learning/<slug>/`; if neither exists, list the closest matches). Read
  TRAJECTORY.md "Current state" and TODO.md, then report: where it stands, what was
  last done, what's next, open questions. Read PLAN.md / CLAUDE.md only if the
  question needs them.

Read-only: no commit.
