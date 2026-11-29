---
name: nexus
description: Manage the user's Nexus workspace (~/nexus) — persistent cross-session project context. Use when the user starts or mentions a project or learning topic, asks for status on ongoing work, wants to checkpoint/save session progress, write a journal entry, archive a project, or set up their profile. Subcommands - onboard, new, status, checkpoint, journal, learn, archive.
---

# Nexus protocol

Nexus lives at `~/nexus` (a git repo). It stores *context*, never code — code stays
in its own directory and the project's CLAUDE.md records that path.

Dispatch on the arguments: `onboard`, `new <name>`, `status [name]`, `checkpoint`,
`journal [text]`, `learn <topic>`, `archive <name>`. No arguments → `status`
(or `onboard` if `USER.md` still has its `<your name>` placeholder).

## Shared conventions
- Slugs: lowercase kebab-case ("Spotify Analytics" → `spotify-analytics`).
- Every mutation ends with `cd ~/nexus && git add -A && git commit -m "<type>: <slug> — <summary>"`
  (types: onboard, new, checkpoint, journal, learn, archive, edit).
- Size caps: NEXUS.md ≤ ~50 lines; TRAJECTORY.md "Current state" ≤ 15 lines; when a
  trajectory log exceeds ~150 lines, compress entries older than a month into one
  "### Summary through YYYY-MM" block, preserving decisions and their reasons.
- Absolute dates only (YYYY-MM-DD).
- Write for a cold-start reader: a session with zero prior context must be able to
  resume from Current state + TODO.md alone. No session-local shorthand or codenames.

## onboard
First-run setup of the user's profile.
1. Read `~/nexus/USER.md` and `~/nexus/RULES.md`.
2. Interview the user in at most two rounds of 3–4 short questions: name, role/day
   job, goals for the next few months, machine/OS and where their code lives,
   preferred stacks, how they like Claude to work (autonomy, verbosity, when to ask).
   Skip anything they decline; leave it under "To fill in".
3. Rewrite USER.md with the answers (≤60 lines, facts only, absolute dates). Replace
   the `<your name>` placeholder in the title.
4. Show RULES.md and ask whether to keep, drop, or add rules; apply the changes.
5. If they named projects they're already working on, offer to `new` each one.
6. Commit (`onboard: user — profile and rules`).

## new <name>
1. Slugify. If `~/nexus/projects/<slug>/` already exists, do `status <slug>` instead.
2. `mkdir -p ~/nexus/projects/<slug>`, copy `~/nexus/templates/{CLAUDE,PLAN,TODO,TRAJECTORY}.md` in.
3. Fill CLAUDE.md and PLAN.md from what the user has said so far. If the brief is thin,
   ask 2–3 targeted questions (goal, stack, where the code will live) — no more.
4. Add a row to the Active projects table in NEXUS.md (replace the "_none yet_"
   placeholder row if present).
5. Commit.

## status [name]
- No name: read `~/nexus/NEXUS.md` and summarize the dashboard conversationally.
- With name: read that project's TRAJECTORY.md Current state + TODO.md and report:
  where it stands, what was last done, what's next, open questions. Read
  PLAN.md/CLAUDE.md only if the question needs them. Learning tracks work the same
  way under `learning/`.

## checkpoint (also runs automatically — see triggers)
For each project touched this session:
1. Append a log entry at the top of "## Log (newest first)" in TRAJECTORY.md:
   date, session goal, done, decisions + why, open questions, next steps.
2. Rewrite "## Current state" (≤15 lines) to reflect reality now.
3. Sync TODO.md — check off finished items into Done, add newly discovered tasks.
4. Update the project's NEXUS.md row (status one-liner + date).
5. Apply the compaction rule if the log is over ~150 lines.
6. Commit.

**Automatic triggers** (checkpoint without being asked): a milestone lands, a
significant decision is made, direction changes, work is wrapping up, or a
pre-compaction reminder fires while uncheckpointed Nexus work exists.

## journal [text]
Append a timestamped entry to `~/nexus/journal/YYYY-MM-DD.md` (create from
`templates/journal.md` if missing) using the given text and/or conversation
context. Commit.

## learn <topic>
Same as `new` but under `~/nexus/learning/<slug>/` (skip PLAN.md unless useful) and
add the row to the Learning tracks table. Learning sessions follow RULES.md.

## archive <name>
`git mv ~/nexus/projects/<slug> ~/nexus/archive/<slug>`, move its NEXUS.md row to
"Recently archived" (keep at most 5 rows there), commit.
