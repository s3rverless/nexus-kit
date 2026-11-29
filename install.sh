#!/usr/bin/env bash
# Nexus kit installer — sets up ~/nexus and wires it into Claude Code.
# Safe to re-run: never overwrites an existing ~/nexus, backs up anything it changes,
# and only adds hooks that aren't already present.
set -euo pipefail

KIT="$(cd "$(dirname "$0")" && pwd)"
CLAUDE_DIR="$HOME/.claude"
NEXUS_DIR="$HOME/nexus"
TS="$(date +%Y%m%d-%H%M%S)"

say()  { printf '\033[1;36m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!!\033[0m  %s\n' "$*"; }

for bin in git python3; do
  command -v "$bin" >/dev/null 2>&1 || { echo "Missing required command: $bin" >&2; exit 1; }
done

mkdir -p "$CLAUDE_DIR/skills/nexus"

# 1. The workspace -----------------------------------------------------------
if [ -e "$NEXUS_DIR" ]; then
  warn "$NEXUS_DIR already exists — leaving it untouched."
else
  say "Creating $NEXUS_DIR"
  cp -R "$KIT/nexus" "$NEXUS_DIR"
  (
    cd "$NEXUS_DIR"
    git init -q
    git add -A
    if git commit -q -m "nexus: initial scaffold — dashboard, USER/RULES, templates, areas" 2>/dev/null; then
      say "Initial commit made in $NEXUS_DIR"
    else
      warn "Couldn't commit (is git user.name/user.email set?). Run:"
      warn "  git config --global user.name 'Your Name'; git config --global user.email you@example.com"
      warn "  cd ~/nexus && git commit -m 'nexus: initial scaffold'"
    fi
  )
fi

# 2. The skill ---------------------------------------------------------------
SKILL="$CLAUDE_DIR/skills/nexus/SKILL.md"
if [ -f "$SKILL" ] && ! cmp -s "$SKILL" "$KIT/claude/skills/nexus/SKILL.md"; then
  cp "$SKILL" "$SKILL.bak-$TS"
  warn "Existing nexus skill backed up to $SKILL.bak-$TS"
fi
cp "$KIT/claude/skills/nexus/SKILL.md" "$SKILL"
say "Installed skill → $SKILL"

# 3. Global CLAUDE.md --------------------------------------------------------
GLOBAL_MD="$CLAUDE_DIR/CLAUDE.md"
if [ ! -f "$GLOBAL_MD" ]; then
  cp "$KIT/claude/CLAUDE.md" "$GLOBAL_MD"
  say "Created $GLOBAL_MD"
elif grep -q "nexus-kit:begin" "$GLOBAL_MD"; then
  say "$GLOBAL_MD already has the Nexus section — skipped."
else
  cp "$GLOBAL_MD" "$GLOBAL_MD.bak-$TS"
  printf '\n' >> "$GLOBAL_MD"
  cat "$KIT/claude/CLAUDE.md" >> "$GLOBAL_MD"
  say "Appended Nexus section to $GLOBAL_MD (backup: $GLOBAL_MD.bak-$TS)"
fi

# 4. Hooks in settings.json --------------------------------------------------
SETTINGS="$CLAUDE_DIR/settings.json"
[ -f "$SETTINGS" ] && cp "$SETTINGS" "$SETTINGS.bak-$TS"
python3 - "$SETTINGS" <<'PY'
import json, os, sys

path = sys.argv[1]
settings = {}
if os.path.exists(path):
    with open(path) as f:
        text = f.read().strip()
    if text:
        try:
            settings = json.loads(text)
        except json.JSONDecodeError as e:
            sys.exit("settings.json is not valid JSON (%s) — fix it and re-run." % e)

WANTED = [
    ("SessionStart", None,
     "if [ -f \"$HOME/nexus/NEXUS.md\" ]; then echo '[Nexus dashboard — ~/nexus/NEXUS.md]'; head -c 4000 \"$HOME/nexus/NEXUS.md\"; fi"),
    ("PreCompact", None,
     "echo 'Context is about to compact: if Nexus project work happened this session and is not yet checkpointed, run the nexus skill checkpoint protocol (TRAJECTORY.md entry + Current state, TODO.md, NEXUS.md row, git commit) first.'"),
    ("PostToolUse", "Write|Edit|NotebookEdit",
     "python3 \"$HOME/nexus/dashboard/session-log-hook.py\""),
]

hooks = settings.setdefault("hooks", {})
added = 0
for event, matcher, command in WANTED:
    groups = hooks.setdefault(event, [])
    present = any(h.get("command") == command
                  for g in groups for h in g.get("hooks", []))
    if present:
        continue
    group = {"hooks": [{"type": "command", "command": command}]}
    if matcher:
        group = {"matcher": matcher, **group}
    groups.append(group)
    added += 1

with open(path, "w") as f:
    json.dump(settings, f, indent=2, ensure_ascii=False)
    f.write("\n")
print("==> Hooks: %d added, %d already present → %s" % (added, len(WANTED) - added, path))
PY

cat <<EOF

Done. Next:
  1. Start Claude Code anywhere:   claude
  2. In the first session, type:   /nexus onboard
     (Claude interviews you and fills in ~/nexus/USER.md and RULES.md)
  3. Start a project by just describing it, or:   /nexus new <name>
  Optional dashboard:  python3 ~/nexus/dashboard/serve.py   → http://127.0.0.1:4680
EOF
