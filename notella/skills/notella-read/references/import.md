# Stage: import

Bring photos in from a folder without adding pages the facility already has. No model is needed, except your own look at near duplicates.

1. **Audit.** `images audit --source DIR [--recursive]`. Show the summary: counts per status, each near duplicate with its page and distance, and the quality of the new files.
2. **Look at near duplicates.** Open the source file and `pages/{page_id}/derived/thumb.jpg`. The same page exported again stays out. A different page that looks alike can come in.
3. **Ask what to stage:** new only (the default), or new and near, and whether to leave out poor photos (`--min-grade fair`). Show `images stage --from-audit --include new --dry-run` first.
4. **Stage on a yes.** Drop `--dry-run`. Files are copied; the source folder is never touched. Run it once per audit, because each run adds ledger rows.
5. Say that intake is next. Do not start it unless asked.

**Unattended:** stage only if the caller gave the include flags. Otherwise write the audit and stop.

**What's in the inbox?** `images inbox-check`. It changes nothing but its own report.

**Held photos** are in `inbox/_held/`, each with a note naming the page it matched. If the user says one is a different page, `images release NAME` puts it back and it will not be held again. Discarding one is the user's job, in Finder.

**Import history** is `longitudinal/imports.ndjson`: one row per decision, never edited.

PDFs are not supported: the tool cannot compare them with existing pages. Ask for the pages as JPEGs.
