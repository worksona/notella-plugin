# A run

## 1. Start

```bash
run start                       # prints the start time; use it as START below
run plan --since START [the user's flags]
```

With photos in `inbox/`, the plan offers `intake` and nothing else for pages. That is right: the hold and intake decide how many pages there are.

Show the plan in plain words: what will run, on which models, the rough cost, and everything under "Needs a person". Ask. On a no, `run finish --since START` and stop. With `--auto`, go on.

- **Over the cap** and `on_breach: warn`: say so, and suggest a smaller `--max-pages` or a skip flag. With `--auto`, go on with `--max-pages 8` and report it.
- **Over the cap** and `on_breach: hard`: the plan offers no model work. Do the free work and report.

## 2. Go round until nothing is left

1. `run plan --json --since START [flags] [--pages BATCH]`
2. Do everything in `free`:

   | Key | Do |
   |---|---|
   | `scan` | `python3 "$CLAUDE_PLUGIN_ROOT/scripts/notella_images.py" scan` |
   | `stubs` | `run stubs --pages …` |
   | `advance`, `file-duplicate` | `run advance` |
   | `file-stuck` | `run advance --stuck` |
   | `ledgers` | "Ledgers" below |

3. Start a subagent for the jobs in `next` ("Starting a stage" below). Wait for all of them.
4. Log each one, and record failures.
5. Back to 1. Stop when `next` and `free` are both empty.

**Fix the batch.** After intake, or at once if the inbox was empty, take `batch` from the first plan that lists page work and pass it as `--pages` from then on. Without it, each round would pick up more pages and pass the limit. If `batch` is empty, there is no page work: leave `--pages` out.

The estimate covers the subagents only. This session's own calls come on top: start a run in a fresh session, because a long conversation is paid for again on every call.

`later` is what the plan already knows comes after. It is for the estimate; do not start it early.

If the same plan comes back twice with nothing done in between, stop and report it. Something is not being written.

## Starting a stage

Use the Agent tool, `general-purpose`, with the job's `model`.

- **Page stages:** one subagent per eight items. Different stages may run at the same time, because the plan never gives one page two stages at once.
- **intake:** always one subagent, for the whole inbox.
- **daily and weekly:** one subagent per brief, one after the other, **in the order listed**. Each reads the one before.
- **themes, principles, models, monthly:** one at a time.

The prompt:

```
NL_DIR is <facility>. The plugin is at <absolute path of $CLAUDE_PLUGIN_ROOT>; use that path wherever a file says $CLAUDE_PLUGIN_ROOT.
Read <plugin>/skills/<skill>/SKILL.md and follow it for one stage only: <stage>.
Items: <items>.   [with --reprocess]
Read the files yourself: do not call the Skill tool and do not start other agents.
Do not log usage; I do that. Change nothing the stage does not write.
Keep helper scripts out of the notella folder and the plugin.
Report per item: done, skipped, held, blocked or error with the reason, the id of any page you created, and your exact model ID.
```

Add one line for these stages:

| Stage | Line to add |
|---|---|
| `diagram+sketch` | `Do both drawing stages, diagram and sketch.` |
| `daily` | `The date is closed.` |

When one returns:

```bash
python3 "$CLAUDE_PLUGIN_ROOT/scripts/notella_usage.py" log --agent <agent id> --actor <skill> --task <stage> \
  --pages A,B            # or --date DAY; add --status error if it failed
run fail --page ID --stage STAGE --reason "…"           # for each page it reports as error
run fail --item ITEM --stage STAGE --reason "…"         # for a photo, day, week, month or date, as the plan names it
```

`--pages` for intake is the new page ids from the report; leave it out if there are none. For a week use its Monday, for a month its first day. For intake the task is `intake-page-metadata`. `held`, `skipped` and `blocked` are not errors. For `diagram+sketch`, record the half that failed. A failed sketch does not hold the page up.

A failed brief holds back every brief after it, because each reads the one before. A failed themes stage holds nothing back.

## Ledgers

```bash
NOTELLA_KANBAN_URL=http://127.0.0.1:1 node "$D/scripts/aggregate-ledgers.mjs"      # with NL_DIR set
```

`$D` is `$NOTELLA_DESKTOP_DIR`, else the first of `~/Documents/WORKSONA/notella-desktop` and `~/WORKSONA/notella-desktop` that has the script. The address is wrong on purpose. The script first tries a running dev server, and that server may be on a different facility. This makes it work on `NL_DIR` directly. Without `node`, report "ledgers skipped" and go on; do not go round again for them.

## 3. Close

1. `run review --report` with `--auto`. Otherwise `run review`, and carry on in `references/review.md`. Leave it out with `--skip-review`.
2. `notella_usage.py check --since START`, and log any run it lists. Then this session: `notella_usage.py log --session --since START --actor notella-run --task run`.
3. `run finish --since START --flags="<flags>" --summary '{"pages": 5, "held": 0, "failed": 0, "dailies": 1, "weeklies": 0}'`. This releases the lock. **When the run stops early, do steps 1 to 4 all the same,** and add `"stopped_early": true`. What was not started needs no record: the next plan offers it again.
4. Report: pages through each stage; held, blocked and failed ones by id; briefs written; themes and the rest; what was left for a later run; what needs a person; and the real cost from the log beside the estimate.

"Nothing to do" is a good answer. Give it with the review list, and stop.

## Flags

| Flag | Effect |
|---|---|
| `--auto` | No questions. Review writes `logs/review-pending.md`. If `NL_DIR` is not set, stop. |
| `--dry-run` | The plan only |
| `--max-pages N` | Pages per run, 20 if not given |
| `--pages A,B` | Only these pages |
| `--only STEP` | `read`, `draw`, `extract`, `brief`, `themes` or `close` |
| `--skip-synthesis` | Steps 4 and 5 |
| `--skip-weekly`, `--skip-themes`, `--skip-models`, `--skip-monthly`, `--skip-review` | That part |
| `--skip-principles` | Principles, and models, which follow them |
| `--catch-up-weeks N` | Only the newest N weeks that are due |
| `--themes-now` | Refresh themes whatever their age |
| `--redo A,B` | Read these pages again from classify to actions, then their daily and weekly |
| `--rebuild-briefs FROM..TO` | Write again the dailies in these dates whose pages were read again since, and their weeklies |
| `--model-override STAGE=MODEL` | For this run only. Say so in the report. |

Pass all of them to `run plan`, the same every round.

**`--redo` and `--rebuild-briefs` need a person's yes, with the number of pages and the cost.** Before `--redo`, say that new wording gives an action a new id, so verdicts already given on those pages' actions stop applying.

## Project discovery

Follow `project-discovery.md`, with these changes:

- Only when asked, or when `manifest.yaml` has no projects. Never with `--auto`.
- Skip duplicate pages.
- A yes in chat is needed for each project. Then `state update-manifest`.
- To fill in earlier pages, start the `metadata` stage with `--reprocess` for the pages that name the project. **Do not redo first-pass:** it would give their actions new ids.
