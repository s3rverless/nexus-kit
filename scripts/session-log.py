#!/usr/bin/env python3
"""PostToolUse hook: record which Claude Code session touched which Nexus project.

Reads the hook JSON from stdin; if the edited file lives under ~/nexus/projects/
or ~/nexus/learning/, appends "<iso-ts> <session_id> <kind> <slug>" to
~/nexus/.sessions.log (gitignored). Always exits 0 — never blocks the tool.
"""
import datetime
import json
import os
import sys

try:
    data = json.load(sys.stdin)
    fp = (data.get("tool_input") or {}).get("file_path") or ""
    sid = data.get("session_id") or ""
    root = os.path.realpath(os.path.expanduser(os.environ.get("NEXUS_ROOT", "~/nexus")))
    rp = os.path.realpath(fp) if fp else ""
    if sid and rp:
        for kind in ("projects", "learning"):
            base = os.path.join(root, kind) + os.sep
            if rp.startswith(base):
                slug = rp[len(base):].split(os.sep)[0]
                if slug:
                    ts = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
                    with open(os.path.join(root, ".sessions.log"), "a") as f:
                        f.write("%s %s %s %s\n" % (ts, sid, kind, slug))
                break
except Exception:
    pass
sys.exit(0)
