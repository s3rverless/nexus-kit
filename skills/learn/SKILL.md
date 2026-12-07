---
name: learn
description: Start a Nexus learning track in ~/nexus/learning. Use when the user says they want to learn or study a topic over several sessions.
---

# Nexus learning track

Arguments: the topic.

1. Slugify. If `~/nexus/learning/<slug>/` already exists, report its status instead.
2. `mkdir -p ~/nexus/learning/<slug>` and copy
   `~/nexus/templates/{CLAUDE,TODO,TRAJECTORY}.md` into it (add PLAN.md only if a
   roadmap would help).
3. Fill CLAUDE.md with the goal, current level and resources the user mentioned.
4. Add a row to the Learning tracks table in `~/nexus/NEXUS.md`, replacing the
   `_none yet_` placeholder row if present.
5. Commit: `learn: <slug> — <summary>`.

Learning sessions follow RULES.md (by default the user types the commands and Claude
guides).
