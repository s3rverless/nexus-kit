---
name: archive
description: Archive a finished or abandoned Nexus project (move it to ~/nexus/archive and update the dashboard). Use when the user says a project is done, dropped, or should be archived.
---

# Nexus archive

Arguments: the project name.

1. Slugify and confirm `~/nexus/projects/<slug>/` exists (if not, list the closest
   matches and stop).
2. Run the nexus:checkpoint procedure for it first if this session touched it.
3. `cd ~/nexus && git mv projects/<slug> archive/<slug>`.
4. In `~/nexus/NEXUS.md`, remove its Active projects row (restore the
   `| _none yet_ | | |` placeholder if the table is now empty) and add it to
   "Recently archived" (`| <slug> | <final status> | <today> |`). Keep at most 5 rows
   there; replace a `_none_` placeholder with the table header
   `| Project | Status (one line) | Archived |`.
5. Commit: `archive: <slug> — <reason>`.
