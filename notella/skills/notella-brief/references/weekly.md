# Stage: weekly — how the week moved

Writes `weekly/{iso-week}.json` and `.md`, from the daily briefs only. It never reads pages, except to count them per project.

## Steps

### 1. The week's dailies

Read every `daily/{date}.json` from Monday to Sunday. None: stop with `no-dailies-for-week`. Pass older shapes through as they are, but take no open actions from an older daily's `actions` or `action_intelligence`: most are fragments of page text. Name in the report any daily whose pages were re-read after it was written (`shared/state.md`): it may describe text that is no longer there, and needs `--reprocess` first. A week that has not ended needs `--partial`: cover the days up to today and set `partial: true` in the JSON (leave the field out otherwise).

If the weekly exists, stop unless `--reprocess`. If a daily in the week was generated after it, report it as `stale`.

In a daily, `parked` holds open items that were not raised lately. Read past it: they are in the action pool or in an earlier daily's list already, and they say nothing about this week.

### 2. The memory block

Read, all optional: the previous weekly (last week's, or the newest earlier one, noting the gap), `longitudinal/themes.json`, the last monthly's watchlist, verdicts up to the end of Sunday, and which days in the four weeks before Monday have a brief.

Build with code, in the shapes in `weekly-prompt.md`:

- **Scorecard skeleton:** one row per item in last week's `suggested_focus`, with `focus` verdicts given during this week applied.
- **Action pool:** last week's `action_items_open` that are `new` or `carried` (or have no status). `commitment` and `question` verdicts close items by the id of their text; the latest counts, if given on or after the item's `source_date`.
- **Theme vocabulary, silence numbers, pages per project** (pages dated in the week, without duplicates).

**Older weeklies** use other names:

| Needed | Older names |
|---|---|
| theme labels | `recurring_themes[]`, `top_themes[]`: labels to reuse, but they have no weight |
| summary | `executive_summary`, `summary` |

Older open actions (`top_actions`, `open_items`, `open_commitments`) are left out: many are loose fragments, and the commitments ledger has the real ones. The action pool is then empty.

When the previous weekly has no weighted `key_themes`, no theme has a history: `prior_weight` is null, `weeks_active` is 1 and `themes_dropped` is empty. With no `suggested_focus`, the scorecard is empty. When it has `key_themes` without `weeks_active`, count each as 1.

### 3. Write the brief

Use the system and user prompt in `weekly-prompt.md`. You are the model: read the briefs and write the JSON yourself, with no script guessing at the content. Corrections and additions to the prompt:

- A carried action keeps the pool's `source_date`, even though it lies before this week. Only new actions need a date from this week.
- A new action copies the daily's wording exactly. Verdicts, `resolved_today` and next week's pool all match on the text.
- **Open questions stay in the dailies**, which carry them from day to day. The weekly has no list for them: mention the ones that mattered in the summary, and do not turn them into actions.
- A `focus` verdict settles its scorecard row only. The actions behind it stay open until something closes them by name.
- An item is dropped only by a verdict, or when a daily marks it dropped.
- Labels from an older weekly go into the vocabulary with `source: "previous weekly"`. A theme that was in the previous weekly's `key_themes` keeps that exact label, so that its history is found. For any other label that means the same as one in `themes.json`, use the `themes.json` one.
- In `projects_progressed`, use the manifest slug when a project has one, and otherwise its name as the briefs write it. New work often has no slug yet, and leaving it out hides it. List only projects with real progress in the briefs, not ones that appear only in carried items.
- When a manifest keyword has filed a page under the wrong project (a proposal called PIC filed under `robson`, say), go by what the page is about.
- `longitudinal/themes.json` gives labels to reuse, never a `prior_weight`.

An action the dailies carried all week is `new` here if it is not in the action pool; its `source_date` is the first daily this week that has it. The dailies' own `carried_since` does not change `first_seen_week`.

### 4. Validate

Run the checks at the end of `weekly-prompt.md` with code, and these:

- Every action-pool item comes back once, as carried, resolved or dropped. Resolved needs a daily's `resolved_today` row with the same text, or a verdict.
- Every scorecard row with `happened` or `partial` has a date from this week and a quote found in that daily, unless `evidence` starts with `verdict:`.
- `pages_count` matches the counts you computed. For a project without a slug, count the pages the briefs cite for it.

Then set `generated_at` and work out `carried_actions` yourself: carried items open two weeks or more, oldest first. `weeks_open` is the number of weeks between the two Mondays, plus one. Do not subtract week numbers: that breaks across New Year.

### 5. Render and write

Render with `weekly-md-template.md`. An empty scorecard prints `_None._` and no count line. Days without a brief are called that, not days without pages. Link a carried action from an earlier week to the daily of its `source_date` if that file exists, otherwise leave the date plain. Then:

```
state log-synthesis {kind: synthesis.weekly, week, json, md,
  evidence: {days_with_briefs, themes_count, themes_dropped_count,
             focus_happened, focus_partial, focus_no_evidence, carried_actions_count}}
```

## Odd cases

| Case | Do |
|---|---|
| Some days have no brief | Go on; the gaps show in `days_missing_briefs` and the silence report |
| First weekly ever | `previous_week: null`, no scorecard, every theme new |
| A theme comes back under a new label | The checks on `themes_dropped` fail; the retry names the pair |
| Fewer than four earlier weeks | Use what there is and say "baseline: N weeks" |

`no_evidence` means the notebook does not show it, not that it did not happen. This stage does not write verdicts, themes or earlier briefs.
