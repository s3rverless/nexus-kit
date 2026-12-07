#!/usr/bin/env bash
# PreCompact hook: remind Claude to save Nexus progress before context is compacted.
echo "Context is about to compact: if Nexus project work happened this session and is not yet checkpointed, run /nexus:checkpoint first (TRAJECTORY.md entry + Current state, TODO.md, NEXUS.md row, git commit)."
exit 0
