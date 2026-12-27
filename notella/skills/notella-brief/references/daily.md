# Stage: daily — what the day was about

Writes `daily/{date}.json` and `daily/{date}.md`.

## Steps

### 1. Pages

`state list-pages` for the date, at phase `filed`, without duplicates. None: stop with `no-pages-for-date`. If pages for the date are not `filed` yet, name them in the report; do not wait for them.

If the brief already exists, stop. If it exists and a page of that date was filed after its `generated_at` and is not in its `page_ids`, report it as `stale`. Report it as `stale` too if any of its pages was re-read after it was written (`shared/state.md`). Only `--reprocess` rebuilds it.

For each page read `first-pass`, `metadata`, `actions` if present, and `transcribe`. Build the bundle in `daily-intelligence-prompt.md`. For `emphasis_top` take the five strongest marks; older pages have plain strings with no strength, so take the first five; equal marks keep page order. `projects` is `meta.yaml:project_attributions` and `page_number` is `metadata.json:pageNumber`. Leave out first-pass sections the bundle does not list.

### 2. What was left open

Read, all optional:

- **Previous brief:** the newest `daily/*.json` before the date, however old.
- **Last weekly:** the newest one whose Sunday is before the date.
- **Last monthly:** its `next_month_watchlist` predictions, as context only.
- **Verdicts:** `state list-verdicts` up to the end of the date, in the facility's timezone.

Build the carry pool in the prompt file's shape, from:

- the previous brief's questions and priorities that are not `resolved` or `dropped`, **including those under `parked`**;
- the weekly's `action_items_open` that are not `resolved` or `dropped`, **except any that a daily after that week already marked resolved or dropped**. Without this check a settled item comes back every day until the next weekly.

An item found in both appears once, with the earlier date.

**Decisions are not carried**, although the prompt file says so. A decision is settled when it is made, so it would stay in the pool for good, and the ledger would count it again every day. `new_decisions` holds only what today's pages decided, always `status: new`. When a page reverses an earlier decision, write the reversal as a new decision that names the old one.

**Older briefs** use other names. Read them like this, and give every item the brief's date as `carried_since`:

| Needed | Older names |
|---|---|
| question | `open_questions[]`, plain strings |
| closing paragraph | `executive_summary` or `summary` |

Take no actions from older shapes: not a daily's `actions` or `action_intelligence`, nor a weekly's `top_actions`, `open_items` or `open_commitments`. Many are loose fragments of page text, and the commitments ledger already has the real ones. An older item with no page keeps `source_page_id: null`; this is allowed on carried, resolved and dropped items.

**Apply verdicts.** A verdict belongs to a pool item when its `target_id` is the id of the item's text (`shared/state.md` → *Verdict ids*) and it was given on or after the item's `carried_since`. Only the id has to match, not `target_kind`. The latest one counts: `done` moves the item to pre-resolved, `drop` to pre-dropped, `wrong` removes it, `carry` leaves it. There is no other lower limit on the verdict's date, so one given while briefs were behind is still picked up.

### 3. Write the brief

Use the system and user prompt in `daily-intelligence-prompt.md`, with the memory block whenever there is a previous brief or something in the pool. You are the model: read the bundle and write the JSON yourself, with no script guessing at the content. Stay inside `per_task_caps.daily_synthesis` for input as the prompt file says. Never drop a pool item to save output, even past the output cap.

Before carrying an item, look for its answer in the day's transcripts, not only in the summaries. A carried item keeps the pool's `context`, `confidence` and `urgency`, unless a page today changes the urgency. It keeps its page too, so that the context and the page belong together. If a page today raises the same matter again, set `last_raised` to today on the item and say so in a momentum line. A name in common is not enough. Set `last_raised` on nothing else: the script fills in the rest.

Put every item in its own list. The script decides what is shown.

### 4. Validate

The shape and field rules are at the end of the prompt file. Check with code:

- `pages_analyzed` equals the number of pages.
- Every pool item comes back exactly once in its own section as carried, resolved or dropped, with the pool's text and `carried_since`. Pre-resolved and pre-dropped items count as well. None comes back as new.
- Every item marked resolved has one `resolved_today` row, and each row names a pool or pre-resolved item.
- A resolved row has a page from the bundle and a quote found on that page (in `cleanedTranscript`, first-pass or actions; compare the part inside quotation marks, ignoring case, spacing and markdown), or `evidence` starting `verdict:`.
- Every page id is in the bundle, or is the pool's own on a carried, dropped or resolved item: the closing page goes in `evidence_page_id`. No decision is carried.
- `urgency` and `status` hold allowed values; `theme_of_day` is one sentence; `watch_tomorrow` has one to three.
- With no pool, everything is new and `resolved_today` is empty.

### 5. Arrange, render and write

In the JSON, set `page_ids` to the ids of every page in the bundle, and `generated_at` to the time of writing. **Never leave `page_ids` out:** it is how `notella-run` knows which pages have been briefed. The pages themselves do not change.

Write the validated JSON to `daily/{date}.json`, then:

```
python3 "$CLAUDE_PLUGIN_ROOT/scripts/notella_brief.py" arrange "$NL_DIR/daily/{date}.json"
python3 "$CLAUDE_PLUGIN_ROOT/scripts/notella_brief.py" render  "$NL_DIR/daily/{date}.json"
```

`arrange` puts new items first, then the carried ones raised in the last 7 days: at most 10 priorities and 5 questions, those raised today first, then by urgency and the latest raised. It moves the other open items to `parked: {top_priorities, unresolved_questions}`. A parked item is still open: it is in the next pool, and comes back into view when a page raises it. If `arrange` says an item is missing, put it back and run it again. It prints the counts for the event; `carried_count` is the carried items shown, `parked_count` the rest. `render` writes the `.md` by `daily-md-template.md`. Then:

```
state log-synthesis {kind: synthesis.daily, date, json, md,
  evidence: {pages_analyzed, resolved_count, carried_count, new_count, parked_count}}     # reprocess: true with --reprocess
```

## Odd cases

| Case | Do |
|---|---|
| One page only | Write a short brief |
| No earlier brief and no open weekly actions | Everything is new; the footer says "predecessor none" |
| A verdict for something no longer in the pool | Ignore it |
| A person's verdict closes a question but a priority on the same matter is worded differently | Only the question closes. Carry the priority and mention the verdict in `momentum`. |
| The previous brief cannot be read | Stop and report it. Going on would drop everything it left open. |

This stage does not edit pages, earlier briefs, verdicts or ledgers.
