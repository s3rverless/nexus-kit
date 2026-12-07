---
name: journal
description: Add a timestamped entry to today's Nexus journal (~/nexus/journal/YYYY-MM-DD.md). Use when the user wants to note something down, reflect on the day, or record something that doesn't belong to one project.
---

# Nexus journal

Arguments: the text to record (optional; otherwise draw it from the conversation).

1. Open `~/nexus/journal/YYYY-MM-DD.md` for today. If it doesn't exist, create it
   from `~/nexus/templates/journal.md` (fill in the date; drop the empty
   `## HH:MM —` line).
2. Append `## HH:MM — <short title>` followed by the entry. Keep the user's own words
   where they gave them; tidy only for clarity.
3. Commit: `journal: YYYY-MM-DD — <summary>`.
