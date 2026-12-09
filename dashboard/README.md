# Nexus dashboard

A local web UI over the `~/nexus` markdown workspace — the same dashboard, projects,
timeline, journal, learning tracks and archive the nexus plugin maintains, but
clickable.

## Run

In Claude Code, run `/nexus:dashboard`. Or start it yourself from the plugin folder:

```sh
python3 dashboard/serve.py
```

Then open <http://127.0.0.1:4680>. Stop it with ctrl-c.

- Python 3 standard library only (works on the macOS system python, 3.9) — nothing to install.
- No external requests: fonts (Inter, OFL) and icons (Phosphor, MIT) are bundled in `vendor/`.
- Binds to `127.0.0.1` only, and refuses requests from other sites (Host, Origin and
  Content-Type checks), so a web page open in your browser can't read or write your workspace.
- `NEXUS_ROOT=/path/to/workspace` points it at another workspace (default `~/nexus`);
  `NEXUS_PORT=4681` moves the port.

All writes go through the same file formats and git commit conventions as the plugin's
skills (`skills/*/SKILL.md`) — trajectory entries with the `**Done:** /
**Decisions (and why):** / **Open questions:** / **Next steps:**` blocks, NEXUS.md table
rows, `## HH:MM —` journal entries, and one `<type>: <slug> — <summary>` commit per
mutation — so Claude Code sessions and the dashboard stay fully interoperable.

## What it does

| View | Reads | Writes |
|------|-------|--------|
| Dashboard | NEXUS.md + every project | — |
| Project · Brief | `CLAUDE.md` | brief fields (save on blur or ⌘S) |
| Project · Plan | `PLAN.md` | milestone checkboxes |
| Project · Tasks | `TODO.md` | add a task, move items to/from Done |
| Project · Trajectory | `TRAJECTORY.md` | Checkpoint button (entry + Current state + NEXUS.md row) |
| Timeline | every `TRAJECTORY.md` | — |
| Journal | `journal/YYYY-MM-DD.md` | append a timestamped entry |
| Learning | `learning/<slug>/` | same as a project (no PLAN.md) |
| Archive | `archive/` + NEXUS.md | restore back to `projects/` |
| Setup | `USER.md`, `RULES.md`, plugin wiring | save both docs (blur or ⌘S) |

Every tab has a **Structured / Markdown** toggle; Markdown shows the file exactly as it
is on disk.

## Keys

- `⌘K` — command palette (`checkpoint`, `status`, `journal`, `new <name>`, `learn <topic>`,
  `archive <slug>`, `open <slug>`); `Enter` runs the first item, `Esc` closes.
- `Enter` in the Tasks input adds a task to **Now**.
- `⌘S` saves the focused editor; `⌘↵` submits the checkpoint form.

## Files

- `serve.py` — server, markdown parsers/writers, git commits, JSON API.
- `index.html`, `app.js`, `style.css` — the UI (vanilla JS, no build step).
- `vendor/` — bundled Inter font and Phosphor icon font, with their licenses.

## API

`GET /api/state` returns the whole workspace. Mutations are `POST /api/…` with a JSON
body: `checkpoint`, `todo/add`, `todo/toggle`, `plan/toggle`, `brief`, `journal`, `new`,
`learn`, `archive`, `restore`, `docs`. Each one writes the markdown, commits, and returns
`{ok, toast, state}`.
