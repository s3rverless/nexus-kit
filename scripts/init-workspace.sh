#!/usr/bin/env bash
# Create the ~/nexus workspace from the plugin's skeleton. Never touches an existing one.
set -euo pipefail
NEXUS="${NEXUS_ROOT:-$HOME/nexus}"
ROOT="$(cd "$(dirname "$(dirname "$0")")" && pwd)"   # plugin root (scripts/ is one level down)

if [ -e "$NEXUS" ]; then
  echo "exists: $NEXUS (left untouched)"
  exit 0
fi
command -v git >/dev/null 2>&1 || { echo "error: git is required" >&2; exit 1; }

mkdir -p "$(dirname "$NEXUS")"
cp -R "$ROOT/workspace" "$NEXUS"
cd "$NEXUS"
git init -q
git add -A
if git commit -q -m "nexus: initial scaffold — USER/RULES, templates, areas" 2>/dev/null; then
  echo "created: $NEXUS (git initialized, first commit made)"
else
  echo "created: $NEXUS (git initialized; commit failed — set git user.name and user.email, then commit)"
fi
