---
name: notella-run
description: "Run notella: work out what is due, start the other skills in order, and collect what only a person can settle. Checks the inbox, brings every page through reading, drawing, composition and extraction, writes missing briefs, refreshes themes when due, rebuilds the ledgers, then asks for verdicts. Use whenever the user says 'run notella', 'process my inbox', 'catch up my notes', 'notella status', 'what's pending in notella', 'what's stuck', 'notella review', 'morning review', 'mark done in notella', 'what is still open', 'pin this principle', 'set up notella', 'init the facility', 'validate the facility' or 'migrate the facility'. Also the unattended entry point: `--auto`."
---

# notella-run — what is due, and what needs you

Run decides and starts. The other skills do the work. It calls no model of its own: a script reads the files and says what comes next, and a person settles what the files cannot. The costly mistakes are paying for work nobody asked for, and settling a question that was yours.

Read `$CLAUDE_PLUGIN_ROOT/shared/state.md` first. `run <subcommand>` below and in the reference files means:

```bash
python3 "$CLAUDE_PLUGIN_ROOT/scripts/notella_run.py" <subcommand>     # with NL_DIR set
```

## What was asked

| Asked for | Do |
|---|---|
| "Run notella", "process my inbox" | A run: `references/run.md` |
| "Status", "what's pending", "what's stuck", or `--dry-run` | `run plan --dry-run` with the user's flags. Show it and stop. It writes nothing. |
| "Review", "what is still open", "mark X done", a verdict on one item | `references/review.md` |
| "Set up notella", "validate the facility", "migrate" | `references/setup.md` |
| New projects in the notes (`--discover-projects`) | `references/project-discovery.md`, with the changes in `run.md` |

## The six steps of a run

| Step | Skill it starts | Without a model |
|---|---|---|
| 1. read | `notella-read` | image scan |
| 2. draw and compose | `notella-drawings`, then `notella-composition` | empty drawing files for pages below the threshold |
| 3. extract | `notella-extract` | finished pages to `filed` |
| 4. brief | `notella-brief` | |
| 5. themes | `notella-themes`: themes, principles, models, monthly | ledgers first |
| 6. close | none | duplicates and long-stuck pages filed, ledgers, review |

`run plan` holds the rules for what is due. Do not work them out yourself, and do not add work it does not list.

## Rules

1. **Show the plan and its cost before starting, and wait for a yes.** With `--auto` there is nobody to ask: go ahead.
2. **Never do these without a person's word:** turn a page that is blocked, write old briefs again, read finished pages again, edit `manifest.yaml`, or record a verdict. With `--auto`, leave them on the review list.
3. **One run at a time.** `run start` takes the lock; if it refuses, stop and say so.
4. **Every stage runs in its own subagent, on the model the plan names.** Never do a stage in this session.
5. **Log every subagent, finished or failed,** before the next plan.
6. **A stage that failed is not tried again in the same run.** Record it with `run fail`, for a page or for anything else the plan listed.
7. **Nothing is deleted.** Filed pages keep every file.
8. **Actor name:** `notella-run`.

## Reference files

| File | What it is |
|---|---|
| `references/run.md` | A run from start to finish, all the flags, and how to rebuild the ledgers (with a script from the notella-desktop app) |
| `references/review.md` | The review list and the verdicts |
| `references/setup.md` | Setting up a facility, checking one, and bringing an older one up to date |
| `references/project-discovery.md` | Finding new projects. An exact copy, so it uses old names. **Where it disagrees with `run.md`, the copy loses.** |
| `references/scaffold/` | The files a new facility starts with |
