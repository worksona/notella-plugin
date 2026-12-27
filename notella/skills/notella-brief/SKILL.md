---
name: notella-brief
description: "Write the daily and weekly briefs from read and extracted notebook pages. Daily: theme of the day, decisions, open questions, priorities, what was resolved, what to watch tomorrow. Weekly: themes with their prior weight, open actions with their age, a scorecard of last week's focus, silent days, focus for next week. Each brief continues the one before it, and human verdicts override the model. Use whenever the user says 'daily brief', 'synthesize today's notes', 'what happened today', 'what did I resolve today', 'daily intelligence for 2026-05-02', 'weekly report', 'synthesize last week', 'what happened this past week' or 'did I do what I said I would last week'. Runs after pages are extracted and indexed, and before themes."
---

# notella-brief — the day and the week

A brief continues the one before it. An open question is carried until a page or a person settles it, and last week's advice is scored. The costly mistakes are losing an open item, calling a carried item new, and marking something done without evidence.

Read `$CLAUDE_PLUGIN_ROOT/shared/state.md` first. `state <operation>` below and in the stage files means an operation described there. It also defines a page's date, which pages count, and verdict ids.

## Stages, in order

| Stage | Follow | Needs | Writes | Model key in `manifest.yaml` |
|---|---|---|---|---|
| daily | `references/daily.md` | pages of that date at `filed` | `daily/{date}.json`, `.md` | `daily_synthesis` |
| weekly | `references/weekly.md` | at least one daily in that ISO week | `weekly/{week}.json`, `.md` | `weekly_synthesis` |

## Which stages to run

- **Asked for one** (by the user or by `notella-run`): run only that one.
- **Several dates or weeks:** one at a time, oldest first. Each reads the one before, so never run them in parallel.
- **Catching up on both:** finish a week's dailies, then its weekly, then go on to the next week. The next week's dailies read that weekly's open actions.
- A date or week that has not ended is written only when the user asks for it. A week then needs `--partial`.

## Rules for both stages

1. **Nothing open disappears.** Every item in the pool a stage builds comes back as carried, resolved or dropped, in its original words and with its original date. Silence is not resolution. A daily shows only the recently raised ones; the rest stay open under `parked` in the same file.
2. **Resolved needs evidence:** a quote from a page or brief, or a person's verdict.
3. **A verdict beats the model.** Apply verdicts before the model sees the open items.
4. **One prompt per stage.** Do not merge the two, or two dates, into one model step.
5. **Skip what is done.** If the file exists, change nothing unless `--reprocess` was given. Reprocessing overwrites that one file, logs a `correction`, and does not touch later briefs. Say which later ones were built on the old version.
6. **Older briefs are read, never rewritten.** They come in several shapes; each stage file says how to read them.
7. **Validate, then retry once.** If the result still fails, write nothing and report why.
8. **Actor name:** `notella-brief` for locks, events and logs, and in the footer of the rendered file.
9. **Report per brief:** written, skipped, or error with the reason; the counts; and your exact model ID.

## Logging the model use

Dispatched as a subagent: log nothing, whoever dispatched you does. Run directly: run `python3 "$CLAUDE_PLUGIN_ROOT/scripts/notella_usage.py" now` before each brief and log when it ends, as in `shared/state.md` → *Logging model calls*, with `--actor notella-brief`, `--task daily` or `--task weekly`, and `--date` (for a week, its Monday).

## Reference files

| File | What it is |
|---|---|
| `references/daily.md`, `weekly.md` | The steps for each stage |
| `references/daily-intelligence-prompt.md`, `weekly-prompt.md` | The prompts, with input and output shapes |
| `references/daily-md-template.md`, `weekly-md-template.md` | How each JSON is rendered |
| `$CLAUDE_PLUGIN_ROOT/scripts/notella_brief.py` | `arrange` and `render` for the daily |

The prompt and template files began as copies, so they still use the old skill names and refer to steps in "the SKILL.md". **Where one disagrees with a stage file or this page, the copy loses.** Ignore any model named in a prompt file: `manifest.yaml` decides.
