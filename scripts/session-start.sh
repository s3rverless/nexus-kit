#!/usr/bin/env bash
# SessionStart hook: give Claude the Nexus protocol plus the NEXUS.md dashboard.
# Plain stdout from a SessionStart hook is added to the session's context.
NEXUS="${NEXUS_ROOT:-$HOME/nexus}"
ROOT="${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$(dirname "$0")")" && pwd)}"

if [ ! -f "$NEXUS/NEXUS.md" ]; then
  cat <<EOF
[Nexus plugin] Installed, but the workspace (~/nexus) isn't set up yet. If the user
talks about projects, picking work back up, or wanting Claude to remember context,
offer to run /nexus:onboard: it creates ~/nexus and fills in their profile.
(Plugin files: $ROOT)
EOF
  exit 0
fi

cat <<EOF
# Nexus — persistent context (nexus plugin)

~/nexus is the source of truth for who the user is (USER.md), how to work with them
(RULES.md), and the state of every project (projects/<slug>/), learning track
(learning/<slug>/), and journal entry (journal/). NEXUS.md, below, is the dashboard.

Read protocol
- When the user mentions a project, asks for a status, or resumes ongoing work: read
  the matching folder — TRAJECTORY.md ("Current state") and TODO.md first; CLAUDE.md /
  PLAN.md only as needed. Never answer status questions from guesswork.
- Before substantive work, read ~/nexus/USER.md and ~/nexus/RULES.md.
- If USER.md still has its "<your name>" placeholder, offer /nexus:onboard.

Write protocol
- The user describes a new project or learning topic they intend to work on → use the
  nexus:new or nexus:learn skill (never scaffold by hand).
- Use the nexus:checkpoint skill without being asked whenever a milestone lands, a
  decision is made, direction changes, or a work session is wrapping up.

Conventions for every Nexus write
- Nexus stores context, never code; a project's CLAUDE.md records where its code lives.
- Slugs: lowercase kebab-case. Absolute dates only (YYYY-MM-DD).
- Every change ends with: cd ~/nexus && git add -A && git commit -m "<type>: <slug> — <summary>"
  (types: onboard, new, checkpoint, journal, learn, archive, edit).
- Size caps: NEXUS.md ≤ ~50 lines; TRAJECTORY.md "Current state" ≤ 15 lines; when a
  trajectory log passes ~150 lines, compress entries older than a month into one
  "### Summary through YYYY-MM" block, keeping decisions and their reasons.
- Write for a cold-start reader: a session with no prior context must be able to resume
  from Current state + TODO.md alone. No session-local shorthand or codenames.

(Plugin files: $ROOT)

[Nexus dashboard — ~/nexus/NEXUS.md]
EOF
head -c 4000 "$NEXUS/NEXUS.md"
exit 0
