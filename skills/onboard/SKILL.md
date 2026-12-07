---
name: onboard
description: Set up Nexus for the user — create the ~/nexus workspace if it doesn't exist, then interview them to fill in USER.md and RULES.md. Use on first run, when the session context says the workspace isn't set up, or when USER.md still has its "<your name>" placeholder.
---

# Nexus onboard

1. **Workspace.** If `~/nexus/NEXUS.md` doesn't exist, run
   `bash "${CLAUDE_PLUGIN_ROOT}/scripts/init-workspace.sh"`.
   If that placeholder wasn't filled in, use the "Plugin files:" path from the Nexus
   session context, or Glob `**/scripts/init-workspace.sh` under `~/.claude/plugins`.
   It never overwrites an existing `~/nexus`. Report what it printed.
2. Read `~/nexus/USER.md` and `~/nexus/RULES.md`.
3. Interview the user in at most two rounds of 3–4 short questions: name, role/day
   job, goals for the next few months, machine/OS and where their code lives,
   preferred stacks, how they like Claude to work (autonomy, verbosity, when to ask).
   Skip anything they decline; leave it under "To fill in".
4. Rewrite USER.md with the answers (≤60 lines, facts only, absolute dates). Replace
   the `<your name>` placeholder in the title.
5. Show RULES.md and ask whether to keep, drop, or add rules; apply the changes.
6. If they named projects they're already working on, offer to create each one with
   the nexus:new skill.
7. Commit: `cd ~/nexus && git add -A && git commit -m "onboard: user — profile and rules"`.
8. Tell them what happens from now on in two or three lines: Nexus loads at every
   session start, Claude checkpoints on its own, and `/nexus:status` and
   `/nexus:dashboard` show where everything stands.
