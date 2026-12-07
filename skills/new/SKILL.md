---
name: new
description: Scaffold a new Nexus project folder in ~/nexus/projects. Use when the user describes a new project they intend to work on, or asks to start tracking one.
---

# Nexus new project

Arguments: the project name.

1. Slugify ("Spotify Analytics" → `spotify-analytics`). If `~/nexus/projects/<slug>/`
   already exists, report its status instead (as the nexus:status skill does).
2. `mkdir -p ~/nexus/projects/<slug>` and copy
   `~/nexus/templates/{CLAUDE,PLAN,TODO,TRAJECTORY}.md` into it.
3. Fill CLAUDE.md and PLAN.md from what the user has said so far. If the brief is
   thin, ask 2–3 targeted questions (goal, stack, where the code will live) — no more.
4. Add a row to the Active projects table in `~/nexus/NEXUS.md`
   (`| <slug> | <status one-liner> | <today> |`), replacing the `_none yet_`
   placeholder row if present.
5. Commit: `new: <slug> — <summary>`.
