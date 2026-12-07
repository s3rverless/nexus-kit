---
name: dashboard
description: Start the local Nexus web dashboard (projects, timeline, journal, tasks) at http://127.0.0.1:4680. Use when the user asks to open, see, or start the Nexus dashboard.
---

# Nexus dashboard

1. If `curl -s -m 2 http://127.0.0.1:4680/api/health` already answers, it's running:
   give the user the URL and stop.
2. Otherwise start it in the background (it binds to 127.0.0.1 only and serves
   `~/nexus`):
   `python3 "${CLAUDE_PLUGIN_ROOT}/dashboard/serve.py"`
   If that placeholder wasn't filled in, use the "Plugin files:" path from the Nexus
   session context. Use your background-run option so it keeps running, or tell the
   user to run that command in their own terminal if you can't.
3. Wait until `/api/health` answers (a few seconds), then give the URL:
   http://127.0.0.1:4680. To stop it: ctrl-c in its terminal, or end the background
   task.
