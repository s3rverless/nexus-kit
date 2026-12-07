---
name: checkpoint
description: Save this session's progress into Nexus (trajectory log, current state, TODO, dashboard row, git commit). Use without being asked when a milestone lands, a significant decision is made, direction changes, work is wrapping up, or a pre-compaction reminder arrives while Nexus work is uncheckpointed.
---

# Nexus checkpoint

For each project or learning track touched this session:

1. In TRAJECTORY.md, add an entry at the top of "## Log (newest first)":
   ```
   ### YYYY-MM-DD — <session goal>
   - **Done:**
   - **Decisions (and why):**
   - **Open questions:**
   - **Next steps:**
   ```
2. Rewrite "## Current state" (≤15 lines) to reflect reality now.
3. Sync TODO.md: move finished items into Done (with the date), add newly
   discovered tasks.
4. Update the item's row in `~/nexus/NEXUS.md`: status one-liner and today's date.
5. If the log is over ~150 lines, compress entries older than a month into one
   "### Summary through YYYY-MM" block, keeping decisions and their reasons.
6. Commit: `checkpoint: <slug>[, <slug>] — <summary>`.

If nothing Nexus-tracked was touched, say so and don't commit. Then tell the user in
one line what was saved.
