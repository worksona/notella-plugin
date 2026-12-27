# Stage: monthly — the month in review

Writes `monthly/{YYYY-MM}.json` and `.md`.

Options: `--month YYYY-MM` (default: the last month that has closed), `--partial` for a month that has not, `--reprocess` to overwrite.

## Steps

### 1. Check

- Month not over and no `--partial`: stop with `month-not-closed`.
- File exists and no `--reprocess`: stop with `exists`.
- No weekly for any week that touches the month: stop with `no-weeklies-for-month` and name the weeks.

### 2. Measure

Follow `monthly-aggregation.md` with code. These corrections matter: that file was written for ledgers with other field names, and as written it would skip every decision and every commitment.

- **Decisions:** the text is `decision` and the page is `source_page_id`. In the output they are still `decision` and `page_id`.
- **A decision counts once.** The ledger has a row for each day a brief carried it. Group rows by the id of their text and keep the earliest; it belongs to the month of that earliest row.
- **Commitments:** the text is `task` and the date is `source_date`.
- **Themes at the end of the month** are the newest snapshot, and at the start the one before it, as that file says. When both were made after the month ended, add to `notes`: "theme_arc: both snapshots are later than this month".
- **Re-read pages** (`shared/state.md`): leave out a decision or commitment whose page was re-read after the brief or record it came from, if the page no longer says it. Give the number in `notes`. Do the same check before repeating a claim from an old weekly.
- **Duplicates** are left out of every count, commitments included.
- **Themes that cannot be compared:** if the newest snapshot has `previous_snapshot: null`, `theme_arc` is empty, with a note. A forecast from a snapshot whose evidence was mostly re-read is `unknown`, not `missed`.
- **A month reviewed late:** if the next month is already over, `next_month_watchlist` is empty, with a note, the narrative ends without it, and check 3 in step 4 does not apply. A bet on a month that has passed is not a bet.

Sanity check before going on: if a ledger has rows dated in the month and you count none, a field name is wrong. Stop and fix it. If it has rows before and after the month but none in it, go on and add a note.

### 3. Write the brief

Use the system and user prompt in `monthly-prompt.md`. You are the model. Pass older weeklies as they are.

### 4. Validate

Put every measured value back over what you wrote, then run the five checks at the end of `monthly-prompt.md` with code. Also check that every page id and week named in the text was in the input. Set `generated_at` and the watchlist ids `{month}-w1`, `-w2` and so on.

### 5. Render and write

Render with `monthly-md-template.md`. Then `state log-synthesis {kind: synthesis.monthly, month, json, md, evidence}`, with the evidence from section 9 of `monthly-aggregation.md` plus `weeks_covered`, `weeks_missing`, `pages_total`, `partial` and `model`.

## Odd cases

| Case | Do |
|---|---|
| Some weeks have no weekly | Go on; list them in `weeks_missing` and say so in the narrative |
| No themes snapshot, or only one | The arc is empty, or every row is `new`; add the note |
| The newest snapshot is older than the end of the month | Go on; set `themes_current_stale: true` and suggest a refresh |
| A ledger is missing | Leave that section empty and add a note |
| No monthly for the month before | No watchlist to score; only emergent topics are |

This stage does not refresh themes, read page text (except to check that a page still says something), or record verdicts.
