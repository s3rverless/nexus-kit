# Nexus — persistent memory for Claude Code

Nexus is a Claude Code plugin that gives Claude a memory that carries over between
sessions. It keeps a small git-tracked folder, `~/nexus`, of markdown about you and
your projects. Claude reads it at the start of every session and updates it as you
work, so you never have to re-explain where things stand.

Nexus holds context, never code. Your code stays wherever it lives, and each project's
Nexus folder records that path.

## Install

In Claude Code:

```text
/plugin marketplace add s3rverless/nexus-kit
/plugin install nexus@nexus-kit
```

Start a new session, then run:

```text
/nexus:onboard
```

Onboarding creates `~/nexus` (as a git repo) and asks you a few questions to fill in
your profile and working rules.

Requirements: macOS or Linux, `git`, `python3`.

## Day to day

You mostly don't need commands. Just work:

- **Start something:** describe it ("I want to build X"). Claude scaffolds `projects/x/`.
- **Pick it back up:** "where are we on X?" Claude reads its current state and TODO and resumes.
- **Save progress:** Claude checkpoints on its own at milestones, decisions and when you wrap up.

| Command | What it does |
|---|---|
| `/nexus:onboard` | Create `~/nexus` and fill in your profile and rules |
| `/nexus:status [name]` | Summarize the dashboard, or one project |
| `/nexus:new <name>` | Scaffold a project |
| `/nexus:learn <topic>` | Scaffold a learning track |
| `/nexus:checkpoint` | Save this session's progress (log entry, current state, TODO, dashboard row) |
| `/nexus:journal [text]` | Add a timestamped journal entry |
| `/nexus:archive <name>` | Move a finished project to `archive/` |
| `/nexus:dashboard` | Start the local web dashboard at http://127.0.0.1:4680 |

Every change is a git commit in `~/nexus`, so you get the full history and can undo
anything.

## What's in `~/nexus`

```text
~/nexus/
├── NEXUS.md        dashboard: one line per active project / learning track
├── USER.md         who you are and how you work
├── RULES.md        standing rules for how Claude operates
├── projects/<slug>/
│   ├── CLAUDE.md       brief: what it is, where the code lives, constraints
│   ├── PLAN.md         current approach and milestones
│   ├── TODO.md         Now / Next / Later / Done
│   └── TRAJECTORY.md   "Current state" + dated log of decisions and why
├── learning/<slug>/  same shape, for things you're learning
├── journal/          dated free-form entries
├── archive/          finished projects
└── templates/        starter files for new projects (edit them to taste)
```

It's your data. Plugin updates and uninstalls never touch it.

## What the plugin runs on your machine

Everything runs locally. The plugin makes no network requests and sends nothing anywhere.

| Hook | When | What |
|---|---|---|
| SessionStart | every session start | Prints the Nexus protocol and `NEXUS.md` (first 4,000 characters) into Claude's context (`scripts/session-start.sh`) |
| PreCompact | before context compaction | Reminds Claude to checkpoint first (`scripts/pre-compact.sh`) |
| PostToolUse | after Write/Edit | If the file is under `~/nexus/projects` or `~/nexus/learning`, appends one line (time, session id, project) to `~/nexus/.sessions.log`, which is gitignored (`scripts/session-log.py`) |

The skills read and write markdown files in `~/nexus` and run `git` there. Each change is
one local commit, and nothing is pushed. `/nexus:onboard` creates `~/nexus` from the
plugin's `workspace/` folder (`scripts/init-workspace.sh`) and never overwrites an
existing one.

The dashboard (`/nexus:dashboard`) is a small Python server with no dependencies. It
binds to `127.0.0.1` only and refuses requests from other web pages.

## Privacy

Nexus stores what you tell it (your profile in `USER.md`, project notes, journal entries)
as plain files in `~/nexus` on your own machine. Nothing is uploaded, synced or shared
by the plugin, and the files stay until you delete them. The dashboard's fonts and icons
are bundled, so opening it doesn't contact any outside server either.

The plugin never calls a model itself. Its notes go to whatever model runs your Claude
Code session, the same as anything else you type: Anthropic's API in a normal session,
or nothing beyond your machine if Claude Code runs on a local model.

## Fully local: run it on a local model

To keep your notes on your machine entirely, install Nexus only in a Claude Code profile
that runs on a local model. For example, a launcher that points Claude Code at
[Ollama](https://ollama.com) (`ANTHROPIC_BASE_URL=http://127.0.0.1:11434`) and uses its
own profile (`CLAUDE_CONFIG_DIR`). Install from a local checkout so it works offline:

```sh
git clone https://github.com/s3rverless/nexus-kit.git ~/nexus-kit
CLAUDE_CONFIG_DIR=~/.claude-local claude plugin marketplace add ~/nexus-kit
CLAUDE_CONFIG_DIR=~/.claude-local claude plugin install nexus@nexus-kit
```

Then leave it uninstalled or disabled in your normal profile
(`claude plugin disable nexus@nexus-kit`). The skills are short, step-by-step
procedures, so mid-size local models can follow them. Expect them to be slower than
Claude.

## Repo layout

```text
.claude-plugin/plugin.json       plugin manifest
.claude-plugin/marketplace.json  makes this repo its own one-plugin marketplace
.claude-plugin/icon.png          listing icon
hooks/hooks.json                 the three hooks above
scripts/                         session-start.sh, pre-compact.sh, session-log.py, init-workspace.sh
skills/<command>/SKILL.md        one skill per /nexus:<command>
workspace/                       skeleton that /nexus:onboard copies to ~/nexus
dashboard/                       local web UI (see dashboard/README.md); vendor/ holds its bundled fonts and icons
```

Test a local checkout without installing it: `claude --plugin-dir /path/to/nexus-kit`.
Check its structure with `claude plugin validate /path/to/nexus-kit`.

## Update and uninstall

```text
/plugin update nexus@nexus-kit
/plugin uninstall nexus@nexus-kit
```

Uninstalling removes the hooks and commands. `~/nexus` stays. Delete it yourself if
you want it gone.

## License

MIT. See [LICENSE](LICENSE).
