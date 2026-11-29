# Nexus kit

Nexus gives Claude Code a memory that carries over between sessions. It's a small
git-tracked folder, `~/nexus`, holding markdown files about you and your projects.
Claude reads it at the start of every session and updates it as you work, so you
never have to re-explain where things stand.

Nexus holds context, never code. Your code stays wherever it lives, and each project's
Nexus folder records that path.

## What's inside

```text
~/nexus/
├── NEXUS.md        dashboard: one line per active project / learning track
├── USER.md         who you are and how you work (Claude fills this in with you)
├── RULES.md        standing rules for how Claude operates
├── projects/<slug>/
│   ├── CLAUDE.md       brief: what it is, where the code lives, constraints
│   ├── PLAN.md         current approach and milestones
│   ├── TODO.md         Now / Next / Later / Done
│   └── TRAJECTORY.md   "Current state" + dated log of decisions and why
├── learning/<slug>/  same shape, for things you're learning
├── journal/          dated free-form entries
├── archive/          finished projects
├── templates/        starter files for new projects
└── dashboard/        optional local web UI (Python stdlib, no install)
```

Plus, in `~/.claude/`:

- `skills/nexus/SKILL.md`: the protocol (`/nexus onboard | new | status | checkpoint | journal | learn | archive`)
- a short Nexus section in `CLAUDE.md` telling every session to read Nexus first
- three hooks in `settings.json`:
  - **SessionStart** shows `NEXUS.md` to Claude at the start of each session
  - **PreCompact** reminds Claude to checkpoint before its context gets compacted
  - **PostToolUse** logs which session touched which project (`.sessions.log`, gitignored)

## Install

Requires macOS or Linux, Claude Code, `git` and `python3`.

```sh
git clone https://github.com/s3rverless/nexus-kit.git
cd nexus-kit
bash install.sh
```

(Or download the ZIP from GitHub, unzip it, and run `bash install.sh` inside.)

The installer won't break an existing setup:

- If `~/nexus` already exists, it's left alone.
- An existing `~/.claude/CLAUDE.md` gets the Nexus section appended (once), and is backed up first.
- `settings.json` is backed up, and only the missing hooks are added. Your other settings stay as they are.
- An existing nexus skill is backed up before being replaced.

## First session

```sh
claude
```

Then type `/nexus onboard`. Claude asks a few questions, fills in `USER.md`, and
goes over `RULES.md` with you. After that, just work normally:

- **Start something:** describe it ("I want to build X"). Claude scaffolds `projects/x/`.
- **Pick it back up:** "where are we on X?" Claude reads Current state + TODO and resumes.
- **Save progress:** happens automatically at milestones and decisions, or run `/nexus checkpoint`.
- **See everything:** `/nexus status`, or `python3 ~/nexus/dashboard/serve.py` → http://127.0.0.1:4680

Every change is a git commit in `~/nexus`, so you get the whole history and can
undo anything.

## Uninstall

Delete `~/nexus` and `~/.claude/skills/nexus/`, remove the Nexus section (between the
`nexus-kit` markers) from `~/.claude/CLAUDE.md`, and remove the three hooks from
`~/.claude/settings.json`. Or restore the `.bak-*` files the installer made.
