# Stage: themes — what recurs, rises and fades

Writes a dated snapshot, copies it to `longitudinal/themes.json`, and renders `themes.md`.

Options: `--since YYYY-MM-DD` narrows the window (default: all pages). `--dry-run` stops after step 3 and prints the delta.

## Steps

### 1. Read

- Every page that counts at `filed`, in the window: `metadata`, `first-pass`, `transcribe` emphasis, `sketch` if present, and `meta.yaml`.
- Every daily and weekly **written after its pages were last read**. Leave out a daily if any of its pages was re-read since (`shared/state.md` → *Re-read pages*), and a weekly if any page dated in its week was. Give the number left out in `delta_notes`. Older weeklies have `recurring_themes` or `top_themes` with no weight: use the names with weight null, and skip prose fields.
- **The previous snapshot: the newest one in `longitudinal/themes/` dated before today.** Do not use `get-themes-snapshot previous` here. Before this run writes, that returns the second newest and skips the last refresh. If the folder is empty but `longitudinal/themes.json` exists, first copy it to `longitudinal/themes/{its date}.json`, then use that copy. Its date is `generated_at` in the facility's timezone.
- `theme` rows with verdict `wrong` in `verdicts.ndjson`, if any: pass those names to the model as disputed, to be justified or dropped.

### 2. Count the signals

Follow `signal-aggregation.md` sections 1 to 5 with code. One change: **ignore `value_hypotheses`**, also in 4c. First-pass no longer writes it, so it would favour the few old pages that have it.

### 3. Measure the change

Follow section 6 with code. Compute footprint, measured weight and measured trajectory for **every** theme in the previous snapshot, not only those that changed. Three changes:

- **If half or more of the previous snapshot's evidence pages were re-read since, do not compare.** The change would measure the new reading, not the notebook. Treat the run as a first run (`previous_snapshot: null`, empty lists) and begin `delta_notes` with: "Not compared with {file}: {n} of its {m} evidence pages were re-read after it was written." Give the model the old theme names as reference: it keeps a name when the pages still support that theme. With fewer, leave the re-read pages out of the old footprints.
- A theme's footprint also includes every page tagged with one of its `series_keys` (step 4). Names alone rarely match a tag, so without this a theme with a descriptive name looks gone at the next refresh.
- `themes_new` leaves out keys already in a previous theme's `series_keys`, dates, and tags that describe the page rather than its subject (such as `handwritten`). Keep the 20 largest. When none of the four weight rules fits, the theme keeps its previous weight and that is not a change.

### 4. Write the report

Use the system and user prompt in `themes-prompt.md`. Next to the delta, give the measured weight and trajectory of every previous theme: the prompt asks the model to match them, but the delta lists only the changes. Also give each theme `series_keys`: the exact theme and tag keys from the signals that it merges, at least one. Use `delta_notes` for anything that makes a measured change misleading, also when you agree with it. You are the model: read the signals and write the JSON yourself.

### 5. Validate

With code:

- **Pages:** every `evidence_pages`, `key_pages` and `latest_page` id is in the page index of the signals, and `first_seen` is not after `last_seen`.
- **Window:** `date_range.since` is the date you worked out.
- **Continuing themes:** weight and trajectory equal the measured ones, or `delta_notes` names the theme. The same goes for a theme in `themes_gone` that is kept, and a topic in `emergent_promoted` that is not a theme.
- **Series keys:** every key in `series_keys` is in the signals.
- **New themes:** work out the weight with the 6b rules over the pages of its `series_keys`, or `emerging` when none fits, then lower it if it fails the "weights are earned" table in `grounding-rules.md`. That table is not for continuing themes.
- **Counts:** `pages_count` is at most the number of different pages behind the signals the theme merges. Lower it and say so if not.

Report the soft checks in `grounding-rules.md` as warnings.

Set `schema_version: "0.2.0"`, `generated_at` and the measured `delta` yourself.

### 6. Render and write

Render with `themes-md-template.md`. Its delta table uses other field names: before and after are `from` and `to` in `weight_changes` and `trajectory_changes`; where a theme changed in only one, show its current value on both sides of the other. Leave "Pages added" as `—`, since the JSON does not hold it. Always print `delta_notes` when there are any, also without a previous snapshot, and then write "Not compared" instead of "First snapshot".

Add the `pipeline.ndjson` line from section 7 of `signal-aggregation.md`. `state log-longitudinal {kind: themes, json, md}` with evidence `{pages_total, date_range, themes_count, emergent_count, fading_count, snapshot_path, previous_snapshot, delta_counts, model}`.

## Odd cases

| Case | Do |
|---|---|
| No previous snapshot at all | `previous_snapshot: null`, empty lists, `pages_added_since` = all pages |
| The previous snapshot cannot be read | Go on without it and say so in `delta_notes` |
| No pages added since the last one | Allowed; the delta says 0 |
| Second run on the same day | Overwrites today's snapshot; still compares with the newest one before today |

This stage does not change pages, briefs or `manifest.yaml`.
