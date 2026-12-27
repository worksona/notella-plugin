# Your notella folder

Photos of notebook pages go into `inbox/`. Claude turns them into read pages, daily and weekly briefs, and a long view of what recurs.

## Using it

1. Copy photos into `inbox/`.
2. Tell Claude "run notella". It shows a plan and asks before it starts.
3. Tell Claude "notella review" to settle what only you can settle: done, drop, carry or wrong.

Add your projects to `manifest.yaml`. Models and spending limits are in it too.

## The skills

| Skill | What it does |
|---|---|
| `notella-run` | Decides what is due, starts the others, and asks you what only you can answer |
| `notella-read` | Photo to page: duplicates, which way up, transcription, dates and tags |
| `notella-drawings` | What is drawn: diagrams and sketches |
| `notella-composition` | Where things sit on the page |
| `notella-extract` | What the page means, and the tasks on it |
| `notella-brief` | The daily and weekly briefs |
| `notella-themes` | Themes, principles, mental models and the month in review |

## What is where

| Path | What |
|---|---|
| `pages/{id}/` | One page: the untouched photo in `raw/`, and everything read from it |
| `daily/`, `weekly/`, `monthly/` | The briefs, as `.json` and `.md` |
| `longitudinal/` | Themes, principles, models, and the ledgers of decisions, commitments, people and your verdicts |
| `events/`, `logs/` | What happened and what it cost |
| `inbox/_held/` | Photos held back because they look like a page you already have |
| `SCHEMA.md`, `CONCURRENCY.md` | The file formats and the writing rules |

A page moves through `read → extracted → filed`: being read, then its meaning and tasks taken out, then finished.

## What cannot be rebuilt

`pages/*/raw/`, `longitudinal/verdicts.ndjson` and `manifest.yaml`. The rest can be made again from them, at the cost of the model calls. Back up those three. Nothing here leaves this machine unless you send it.
