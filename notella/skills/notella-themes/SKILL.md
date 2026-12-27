---
name: notella-themes
description: "The long view across the whole notebook, in four stages. Themes: what recurs, rises, fades and emerges, measured against the last snapshot. Principles: the rules David writes for himself, with the pages that say so. Models: the frameworks, matrices, loops and maps he thinks with, and how far each has travelled. Monthly: the month in review, with aging commitments, scored forecasts and a watchlist for next month. Use whenever the user says 'refresh themes', 'what's emerging', 'what changed in the themes', 'longitudinal patterns', 'my principles', 'guiding dave', 'what do I keep saying', 'principles context', 'mental models', 'my frameworks', 'model of the day', 'apply <model> to <project>', 'monthly brief', 'month in review' or 'what happened in October'. Runs after the daily and weekly briefs."
---

# notella-themes — what the notebook says over time

Counts are measured by rule. The model names, connects and explains. The costly mistakes are claiming a movement nobody measured, and citing a page that does not say what is claimed.

Read `$CLAUDE_PLUGIN_ROOT/shared/state.md` first. `state <operation>` below and in the stage files means an operation described there. It also defines a page's date, which pages count, verdict ids and the ledgers' field names.

## Stages, in order

| Stage | Follow | Needs | Writes | Model key in `manifest.yaml` |
|---|---|---|---|---|
| themes | `references/themes.md` | pages at `filed` | `longitudinal/themes/{date}.json`, `themes.json`, `themes.md` | `themes` |
| principles | `references/principles.md` | reads the newest themes snapshot if there is one | `longitudinal/principles.json`, `principles.md`, `principles-context.md` | `principles` |
| models | `references/models.md` | reads the newest themes snapshot if there is one | `longitudinal/models.json`, `models/{date}.json`, `models.md`, `models-context.md` | `models` |
| monthly | `references/monthly.md` | a closed month with at least one weekly | `monthly/{YYYY-MM}.json`, `.md` | `monthly_synthesis` |

## Which stages to run

- **Asked for one stage** (by the user or by `notella-run`): run only that one. "Refresh themes" and `--themes-now` mean the themes stage alone.
- **"Refresh everything" or "the monthly run":** themes, principles, models, then monthly for the last closed month. If themes fails, still run principles and models on the older snapshot, and leave monthly for later.
- **Reading only:** `--dry-run`, `--today`, `--context` and "what changed in the themes" write nothing. The last one prints `delta` and `delta_notes` from the newest snapshot, with no model.
- Between principles and monthly nothing depends on models, so a failed models stage does not stop monthly.

## Rules for every stage

1. **Measured values are fixed.** Work out weights, trajectories, counts, dates and statuses with code before or after the model step, and never take them from the model. Themes may dispute a measurement, in `delta_notes`.
2. **Every claim has pages, and the pages exist.** Check ids, quotes, commitments and decisions with code before writing.
3. **One prompt per stage.** Do not merge stages into one model step.
4. **History is never rewritten.** Earlier snapshots stay. Only today's snapshot can be written again.
5. **Names and ids continue.** A continuing theme, principle or model keeps its name or id, because verdicts and trends hang on them.
6. **Validate, then retry once.** If the result still fails, write nothing for that stage and report why.
7. **Actor name:** `notella-themes` for locks, events and logs, and in the footer of rendered files. `notella_models.py` signs its own work `notella-models`.
8. **Report per stage:** written, skipped or error with the reason; the counts; and your exact model ID.

## Logging the model use

Dispatched as a subagent: log nothing, whoever dispatched you does. Run directly: run `python3 "$CLAUDE_PLUGIN_ROOT/scripts/notella_usage.py" now` before each stage and log when it ends, as in `shared/state.md` → *Logging model calls*, with `--actor notella-themes` and `--task` one of `themes`, `principles`, `models`, `monthly`. `--date` is today, or for monthly the first day of the month.

## Reference files

| File | What it is |
|---|---|
| `references/themes.md`, `principles.md`, `models.md`, `monthly.md` | The steps for each stage |
| `references/themes-prompt.md`, `signal-aggregation.md`, `grounding-rules.md`, `themes-md-template.md` | Themes: prompt, counting rules, evidence rules, rendering |
| `references/principles-prompt.md`, `candidate-extraction.md`, `principles-md-template.md` | Principles: prompt, what the script counts, rendering |
| `references/models-prompt.md` | Models: prompt and proposal format |
| `references/monthly-prompt.md`, `monthly-aggregation.md`, `monthly-md-template.md` | Monthly: prompt, counting rules, rendering |
| `scripts/extract_candidates.py`, `scripts/notella_models.py` | The two scripts, unchanged |

These files are exact copies, so they still use the old skill names, the old script paths, and steps in "the SKILL.md". **Where one disagrees with a stage file or this page, the copy loses.** Ignore any model named in a prompt file: `manifest.yaml` decides.
