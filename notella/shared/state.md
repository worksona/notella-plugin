# State — how every notella skill reads and writes the facility

This is a set of rules, not a skill. The seven notella skills (read, composition, drawings, extract, brief, themes, run) read it before touching the facility, and never write facility files any other way.

In the skills, `state <operation>` means: carry out that operation as described here. Page stages need Schema, Event envelope, `get-page-artifact`, `log-page-artifact`, `advance-phase`, `log-event`, the page locks and Logging model calls. The rest is for brief, themes and run.

## Finding the facility

`$NL_DIR` if it is set, otherwise `~/notella`. Below, `~/notella/` stands for that folder. There is one per machine.

```bash
NOTELLA="${NL_DIR:-$HOME/notella}"
test -f "$NOTELLA/manifest.yaml" || echo "Not initialized"
```

If it is not initialized, say so and stop. Never create a facility from here: setting one up (`init`) and checking one (`validate`) belong to `notella-run`.

## Schema

The canonical schema lives in `~/notella/SCHEMA.md`. Validate against that file, except where a stage file gives an output shape: the stage file wins. (SCHEMA.md still describes first-pass with eight sections; it now has six.) The two primary record kinds are **pages** (folders under `pages/{page-id}/`) and **events** (one JSON per file under `events/YYYY-MM-DD/`).

### Page record (folder)

A page folder always contains:

- `meta.yaml` — id, entry_id, phase, phase_history, source_filename, ingested_at, content_mix, confidence, tags, project_attributions, person_attributions, links_to[], errors[]; optionally `orientation_fix: {rotate, flip, applied_at, by}` (the absolute transform `notella_images.py fix` applied to raw) and `duplicate_of: {page-id}` (this page's raw duplicates that page; syntheses skip it)
- `raw/page.{ext}` — immutable original photo
- `derived/page.jpg` — converted JPG (decoded at intake with EXIF orientation applied; rebuilt from raw by `notella_images.py fix`)
- `derived/thumb.jpg` — thumbnail

Plus `quality.json` (image metrics, `sha256_raw`, `dhash`, grade, warnings, orientation verdict — written by `scripts/notella_images.py scan`; a recomputable measurement, see SCHEMA.md "Image quality"), zero or more Layer-1 artifacts (`classify.json`, `transcribe.json`, `composition.json`, `diagram.json`, `sketch.json`, `table.json`) and zero or more Layer-2 artifacts (`metadata.json`, `first-pass.json`, `actions.json`).

`sketch.json` is best-effort: read it when present, never require it. `table.json` is only on older pages. Nothing writes it since 2026-12-26; read it when present, never require it, never delete it.

**`route_plan` in `classify.json` has two shapes.** Some pages have a list of names, others an object of true/false. A plan "asks for" or "has" a step when the list contains it or the object has it set to **true**. A key set to false means no. Ignore `table_extraction`.

The `phase` field in `meta.yaml` is the durable state. Allowed values, in order:

| Phase | The page | Moved there by |
|---|---|---|
| `read` | is being read: every stage up to and including composition | intake, when it creates the page |
| `extracted` | has its first-pass | `notella-extract` |
| `filed` | is finished, or given up on (a duplicate, or stuck) | `notella-run` |

Inside `read`, which stage comes next follows from the files the page has. Whether a filed page is in its day's brief follows from the brief's `page_ids`. Pages from before 0.6 may still have an old name: `intake`, `classified` and `transcribed` mean `read`; `first-pass-done` and `enriched` mean `extracted`; `indexed` and `archived` mean `filed`. Never write an old name. `phase_before` is the old name of a page that was migrated; leave it.

### Settings

`manifest.yaml` holds the owner, projects and people, and also the settings: `budgets`, `model_defaults`, `skill_toggles`, `per_task_caps`, `doc_type_intensity`, `skip_rules`. A facility from before 0.6 may have these in `cost-controls.yaml`. Look there only for a section the manifest does not have.

### Event envelope

Every event is a JSON object with this shape:

```json
{
  "id": "page.transcribed-2026-05-02-a4b2c1",
  "kind": "page.transcribed",
  "timestamp": "2026-05-02T09:15:12Z",
  "page_id": "2026-05-02-x7k2",
  "entry_id": "ent_2026-05-02-aab1",
  "project_slug": null,
  "evidence": { "...": "kind-specific" },
  "ingested_at": "2026-05-02T09:15:13Z",
  "harvester_version": "notella-read@0.1.0"
}
```

Required envelope fields:

| Field               | Type     | Notes |
| ------------------- | -------- | ----- |
| `id`                | string   | `{kind}-{date}-{hash}`. Deterministic. For page events the hash is the first 6 characters of sha256 of `page_id\|kind\|date`, unless the skill gives its own recipe. |
| `kind`              | enum     | See "Event kinds" below. |
| `timestamp`         | ISO-8601 | When the event happened (not when ingested). |
| `page_id`           | string?  | Required for all `page.*` kinds. |
| `entry_id`          | string?  | Optional. |
| `project_slug`      | string?  | Optional; one of `manifest.yaml:projects.*.slug` or null. |
| `evidence`          | object   | Kind-specific structured proof. |
| `ingested_at`       | ISO-8601 | When the event was written. |
| `harvester_version` | string   | `{skill}@{plugin version}`, e.g. `notella-extract@0.6.1`. |

Refuse to write any event missing required fields.

### Event kinds

| Kind                   | Meaning                                         |
| ---------------------- | ----------------------------------------------- |
| `page.intake`          | A new page was minted from `inbox/`.            |
| `page.classified`      | classify.json written; route_plan determined.   |
| `page.transcribed`     | transcribe.json written.                        |
| `page.extracted`       | first-pass.json written; phase moved.           |
| `page.filed`           | Every required file is there, or the page is a duplicate or stuck; phase moved. |
| `synthesis.daily`      | A daily intelligence report was written.        |
| `synthesis.weekly`     | A weekly synthesis was written.                 |
| `synthesis.monthly`    | A monthly synthesis (month in review) was written. |
| `themes.refreshed`     | Longitudinal themes were rebuilt (a new snapshot under `longitudinal/themes/`). |
| `principles.refreshed` | `longitudinal/principles.json` (+ `.md`, `principles-context.md`) was rebuilt by `notella-themes`. |
| `models.refreshed`     | `longitudinal/models.json` (+ a dated snapshot under `longitudinal/models/`, `models.md`, `models-context.md`) was rebuilt by `notella-themes`. |
| `inbox.drained`        | The intake skill processed the inbox.           |
| `manifest.edited`      | The manifest was updated.                       |
| `correction`           | A correction to an earlier event/artifact. `evidence.correction_type` says which kind: `reprocess` (a synthesis overwritten with `--reprocess`), `review-verdict` (a human verdict recorded by `notella-run`; the same row is appended to `longitudinal/verdicts.ndjson`), `orientation-fix` (`derived/` rebuilt with `{rotate, flip, previous, reset}` by `notella-read`; id `correction-{date}-{sha256(page\|rotate\|flip\|date)[:6]}`), `duplicate-raw-image` (`meta.yaml:duplicate_of` set by `notella_images.py mark-duplicate`), or others defined by the emitting skill. |

## Rules shared by the syntheses

**A page's date** is the first ISO date found in `metadata.json:date`, `transcribe.json:extractedDate`, `meta.yaml:source_capture_time`, `meta.yaml:ingested_at`. A plain date, or a timestamp at exactly midnight UTC, is that date. Other timestamps are read in the facility's timezone: `facility.timezone` in `manifest.yaml` (some files call it `identity.timezone`). `list-pages` with `since` and `until` filters on this date.

**Which pages count.** Briefs, themes, principles, models and monthly skip every page with `duplicate_of` set, in lists and in counts.

**Re-read pages.** A page can be transcribed again, and the new text can differ completely. A page counts as re-read for a brief, snapshot or record when the latest of `generated_at`, `transcribed_at` and `reprocessed_at` in its `transcribe.json` is later than that file's `generated_at` (older files: `synthesized_at`). What the older file says about the page may no longer be true, so check it against the present transcript before using it.

**Verdict ids.** `target_id` in `verdicts.ndjson` is the id of the item's text, the same one the ledger uses for `task_id`. Exceptions: monthly watchlist items use `YYYY-MM-w{n}`, and principles and models use their own ids.

```python
def text_id(text):
    import re
    norm = re.sub(r'[^a-z0-9]+', ' ', text.lower()).strip()
    h = 0x811c9dc5
    for c in norm.encode('utf-8'): h = ((h ^ c) * 16777619) % 2**32
    return format(h, '08x')
```

**Synthesis events.** The id is `{kind}-{run date}-{first 6 of sha256("{kind}|{target}|{generated_at}")}`, where target is the date, week or month written, and the file goes in the run date's folder. The run date is UTC. The same recipe serves `longitudinal` events, with target `longitudinal`, and `correction` events for a reprocessed brief. The activity line has `ts`, `actor`, `event` (the name in the write-events table below) and the target. Add the target to the evidence (`date`, `week` or `month`). Counters in `state.json` are not touched by a synthesis; `rebuild-state-counters` does that.

**Ledger fields.** Decisions: `date`, `decision`, `confidence`, `source_page_id`. Commitments: `task_id`, `task`, `source_page_id`, `source_date`, `state`. Some prompt and rule files use `description`, `page_id` and `date` for these: use the real names.

## Operations

### Read operations (no locking needed)

**get-manifest** → return parsed `manifest.yaml`.

**get-state** → return parsed `state.json`.

**get-page** `page-id` → return parsed `meta.yaml` plus a manifest of which artifacts exist (`{classify: true, transcribe: true, ...}`).

**get-page-artifact** `page-id` `artifact` → return parsed JSON for one of `classify | transcribe | composition | diagram | sketch | table | metadata | first-pass | actions | quality`. Returns `null` if absent. For `classify`, an `orientation` given as a legacy string (`"upright"`, `"rotated_180"`) is returned as written; callers map it (`"upright"` = `{rotate: 0, flip: none}`).

**list-pages** with optional filters: `phase`, `since`, `until`, `entry_id`, `project_slug`, `tag`, `limit`. Walks `pages/` and reads each `meta.yaml`; filters in memory; returns array.

**count-pages** with same filters as list-pages. Returns `{total, by_phase, by_project, by_entry}`.

**get-event** `id` → look up by id. The id encodes the date, so the file is at `events/YYYY-MM-DD/{id}.json`.

**list-events** with filters: `since`, `until`, `kind`, `page_id`, `project_slug`, `limit`.

**count-events** with same filters as list-events. Returns `{total, by_kind}`.

**get-entry** `entry-id` → return parsed `entries/{entry-id}/meta.yaml` plus the page list.

**get-daily** `date` → parsed `daily/YYYY-MM-DD.json` if it exists.

**list-dailies** → all dates with daily synthesis written.

**list-weeklies** → all ISO weeks with weekly synthesis written.

**get-weekly** `iso-week` → parsed `weekly/YYYY-Www.json` if it exists, else `null`.

**get-monthly** `YYYY-MM` → parsed `monthly/YYYY-MM.json` if it exists, else `null`.

**list-monthlies** → all `YYYY-MM` months with monthly synthesis written, ascending.

**get-longitudinal** `kind` → parsed `longitudinal/{kind}.json` (themes | trajectory | patterns | principles | models). For `models`, dated history lives in `longitudinal/models/{YYYY-MM-DD}.json`. For `themes` this is the latest copy; use `get-themes-snapshot` to reach history.

**get-themes-snapshot** `date | latest | previous` → parsed snapshot from `longitudinal/themes/`, plus its `path`:

| Argument     | Returns |
| ------------ | ------- |
| `YYYY-MM-DD` | `longitudinal/themes/{date}.json`, or `null`. |
| `latest`     | The newest file in `longitudinal/themes/` (by filename date). |
| `previous`   | The newest file whose date is strictly before `latest`'s — i.e. the snapshot before the current one. `null` if only one exists. |

Migration: if `longitudinal/themes/` is empty or absent but a legacy `longitudinal/themes.json` exists, copy it to `longitudinal/themes/{its generated_at date}.json` first (atomic), then answer. `latest` then returns that file and `previous` returns `null`. Snapshots are never modified or deleted by any operation.

**read-ledger** `{file, since?, until?, kind?, limit?}` → parsed rows of `longitudinal/{file}.ndjson` where `file ∈ decisions | commitments | people | verdicts | imports`. Rows are returned in file order; `since`/`until` filter on the row's `date` (decisions, commitments) or `ts` (verdicts, imports); `kind` filters verdicts on `target_kind` and imports on `decision`; `people` ignores them. Returns `{status: "absent", rows: []}` rather than an error when the file does not exist, so callers can skip a section cleanly. Unparseable lines are skipped and counted in `skipped_lines`. `get-longitudinal {commitments | decisions | people | verdicts}` is accepted as a synonym and returns the rows.

**list-verdicts** `{since?, until?, kind?}` → `read-ledger {file: verdicts, ...}`. The name the synthesis skills and `notella-run` use. Consumers take the latest row per `target_id`.

**tail-activity** `n=50` → last n lines of `logs/activity.ndjson`, parsed.

**tail-pipeline** `n=50` → last n lines of `logs/pipeline.ndjson` (the old "queue page"), parsed.

**tail-llm-calls** `n=50` → last n lines of `logs/llm-calls.ndjson` (the old "history page"), parsed.

### Write operations

**log-event** `event` (the highest-volume operation; uses optimistic per-event path)

```
1. Validate the event has all required envelope fields. Refuse if not.
2. Compute target path: events/YYYY-MM-DD/{id}.json from the event's timestamp.
3. If the target file already exists, return {status: "duplicate", id} silently. (Idempotent.)
4. Atomic write: write to {target}.tmp, fsync, rename to {target}.
5. Append the event to events/YYYY-MM-DD.jsonl (single-line JSON, < 4 KB).
6. Return {status: "written", id, path}.
```

Counters are NOT updated here — that's the batch-finalize step.

**log-page-artifact** `{page-id, artifact, payload}` — write a Layer-1 or Layer-2 artifact to `pages/{page-id}/{artifact}.json`.

```
1. Acquire page lock: locks/pages/{page-id}.lock with TTL 5 min.
2. Validate the page folder exists and meta.yaml is parseable.
3. Validate payload against the artifact's schema (artifact-specific validator).
4. Atomic write: pages/{page-id}/{artifact}.json.
5. Append a line to logs/pipeline.ndjson:
   {ts, actor, page_id, artifact, status: "written"}.
6. Release page lock.
7. Return {status: "written", path}.
```

**advance-phase** `{page-id, to-phase, by-actor}` — move a page from its current phase to `to-phase`, validating preconditions.

```
1. Acquire page lock.
2. Read meta.yaml.
3. Verify current phase is the immediate predecessor of to-phase. One exception: `notella-run` may file a
   page from any phase when it is a duplicate, or failed three times over more than a week.
4. Verify all artifacts required by to-phase are present.
5. Update meta.yaml: phase = to-phase; phase_history[to-phase] = now.
6. Atomic write meta.yaml.
7. log-event with kind = page.{to-phase}.
8. Release page lock.
```

If preconditions fail, return `{status: "blocked", missing: [...]}` without mutating.

**update-page-meta** `{page-id, fields}`: change a few fields of `meta.yaml` under the page lock (use the one you hold). Allowed: `content_mix`, `confidence`, `tags`, `project_attributions`, `person_attributions`, `page_date_stamp`, `page_date_year`, `page_number_daily`, `page_number_series`, `source_capture_time`, and adding to `errors`. Every other line stays exactly as it was, unknown fields included. Lists are replaced, except `errors`, which is only added to. Write to a temporary file, then rename. No event. `phase` changes only through `advance-phase`; `orientation_fix` and `duplicate_of` only through `notella_images.py`.

**log-revision** `{page-id, content, author}` — append a transcript-edit revision to `pages/{page-id}/revisions/{ts}-{author}.json`. Append-only; revisions are immutable.

**log-pipeline-run** `{actor, page_id, artifact, status, duration_ms, error?}` — append to `logs/pipeline.ndjson`. A warning about the result is its own row, with `status: "warning"` and `message`: review counts them.

**log-llm-call** — append model usage to `logs/llm-calls.ndjson` with `scripts/notella_usage.py`. Never write these lines by hand.

#### Logging model calls

Every model call gets a row, whether it finished or failed. The script reads the real usage from Claude Code's own session files and adds up the whole run: input, output, cache writes and cache reads, one row per model.

```bash
U="$CLAUDE_PLUGIN_ROOT/scripts/notella_usage.py"
# a subagent you dispatched, once it has returned (its id is in the launch result)
python3 "$U" log --agent <agent id> --actor notella-read --task transcribe --pages id1,id2
# work done directly in this session: take the time first, log at the end
python3 "$U" now
python3 "$U" log --session --since <that time> --actor notella-brief --task daily --date 2026-05-05
# the usage cannot be read: the call is still counted, with no tokens
python3 "$U" log --unmeasured --model <model id> --actor notella-drawings --task diagram
# subagent runs of this session that have no row yet
python3 "$U" check
```

- **Who logs.** A subagent never logs itself; whoever dispatched it does. Otherwise it would be charged to the parent session.
- `--actor` is the skill and `--task` the stage. Use `--pages` for page stages, `--date` for a synthesis (`YYYY-MM-DD`; for a week or month, its first day), `--status error` for a failed run.
- Logging a run twice adds nothing. A run that was continued adds only the new part.
- **Never log the token total from a subagent's completion report.** It is the size of the run's last request, not of the run. The 158 rows of 2026-11-08 and 2026-11-09 (`source: "subagent-usage"`) were logged that way, at about 1/13 of the real tokens. They were corrected on 2026-12-26 (`corrected.logged_total` keeps the old figure). Rows from May 2026 carry fixed per-task estimates. Never invent counts.
- A direct run's last few requests, after the `log` command, are not counted.
- Readers (budget check, Costs screen) treat `measured: true` as real usage.

**log-skill-run** `{skill, args, outcome, duration_ms}` — append to `logs/skills.ndjson`. No lock needed.

**finalize-batch** `{actor, kind, count, max_timestamp}` (called by intake/orchestrator at end of run)

Under the `state.json` lock:

```
1. Bump counters.events_total by count.
2. Bump counters.events_by_kind[kind] by count.
3. If kind == "page.intake" and count > 0: update last_intake_at to max_timestamp.
4. If first_intake_at is null: set to now.
5. Append to logs/activity.ndjson:
   {ts, actor, event: "events.batch.ingested", kind, count, max_timestamp}.
```

**log-synthesis** `{kind, date|week|month|project, json, md, evidence?, reprocess?}` — write the json + md pair to the appropriate location. `evidence` (optional object) is merged into the emitted `synthesis.*` event's `evidence`; the synthesis skills pass their counts (resolved/carried/new, focus outcomes, …) here:

| kind                | Path                                          |
| ------------------- | --------------------------------------------- |
| `synthesis.daily`   | `daily/{date}.{json,md}`                      |
| `synthesis.weekly`  | `weekly/{iso-week}.{json,md}`                 |
| `synthesis.monthly` | `monthly/{YYYY-MM}.{json,md}`                 |

Update `state.json:last_synthesis_at.{daily,weekly,monthly}` under the lock. Emit a corresponding event via `log-event`. If the target json already exists, refuse unless the caller passes `reprocess: true`, in which case overwrite both files and also emit a `correction` event (`evidence.correction_type: "reprocess"`, `evidence.target: <path>`).

**log-longitudinal** `{kind, json, md?}` — for `kind: themes`:

```
1. date = json.generated_at as a calendar date in identity.timezone
2. Atomic write longitudinal/themes/{date}.json         (tmp + rename; same-day rerun overwrites that day's file only)
3. Atomic copy  → longitudinal/themes.json              (the latest pointer; byte-identical to step 2)
4. Atomic write longitudinal/themes.md from md          (required for themes; refuse the whole write if md is missing so the md can never lag the json)
5. Update state.json:last_longitudinal_at under the lock
6. Emit themes.refreshed (evidence as passed by the caller: counts, snapshot_path, previous_snapshot, delta_counts)
```

For `kind: trajectory | patterns` the behaviour is unchanged: write `longitudinal/{kind}.json`, update `last_longitudinal_at`, emit `themes.refreshed`. Earlier snapshots under `longitudinal/themes/` are never touched.

For `kind: models` (caller `notella-themes`, which writes through its own `finalize --write`): `longitudinal/models/{date}.json` snapshot, `models.md`, `models-context.md`, then `models.json` last (each tmp + rename), one `models.refreshed` line in `activity.ndjson` and the `models.refreshed` event. Snapshots are never modified.

For `kind: principles` (caller `notella-themes`): `{json, md, context_md}` are all required; write `longitudinal/principles.json`, `principles.md` and `principles-context.md` (each tmp + rename, json last so a reader never sees a json newer than its md), append `principles.refreshed` to `activity.ndjson`, and emit the `principles.refreshed` event the caller passes. There are no dated snapshots; the event log keeps the history.

**append-ledger** `{file, row}` — append one JSON row to `longitudinal/{file}.ndjson`, `file ∈ decisions | commitments | people | verdicts | imports`.

```
1. Validate row is a JSON object and serialises to a single line < 4 KB. Refuse otherwise.
2. Open with O_WRONLY | O_APPEND | O_CREAT; write the line + "\n"; close. No lock (POSIX atomic append, as for the logs).
3. Return {status: "appended", path, line_no}.
```

Append-only: there is no edit or delete operation for ledger rows. A row that supersedes an earlier one is a new row (for `verdicts`, a later verdict on the same `target_id` wins). The desktop aggregator rebuilds `decisions`, `commitments` and `people` wholesale with tmp + rename; `append-ledger` is for incremental writers such as `notella-run` on `verdicts`.

**log-verdict** `{row}` → `append-ledger {file: verdicts, row}` after checking the row has `ts, target_kind, target_id, target_text, verdict`. Does not emit the `correction` event — the caller (`notella-run`) logs that itself via `log-event` with `evidence.correction_type: "review-verdict"`, so a duplicate verdict is caught by the event id before the ledger is touched.

**update-manifest** `{add_projects?: [{slug, name, description, keywords}], add_people_aliases?: [{canonical, aliases}], set?: {facility.owner|facility.timezone: value}}` — the only sanctioned manifest write. Takes `locks/manifest.yaml.lock`, validates slug format `^[a-z0-9][a-z0-9-]{1,40}$` and uniqueness, never removes or renames existing entries, writes tmp + rename, appends `manifest.edited` to `activity.ndjson` with the fields changed and a `manifest.yaml.bak-{date}` backup path. Callers (orchestrator project discovery, notella-run) must hold an explicit user confirmation before calling it.

**write-log** `{path, content}` — overwrite a rendered view under `logs/` (`logs/review-pending.md`; the image tool writes `logs/inventory-audit.json` and `logs/inbox-check.json` itself with the same tmp + rename) with tmp + rename. `path` must be inside `logs/` and must not be one of the append-only `.ndjson` files; refuse otherwise. Views are not evidence and are not logged to `activity.ndjson`.

**rebuild-events-index** `date` — read every JSON file in `events/YYYY-MM-DD/`, regenerate `events/YYYY-MM-DD.jsonl`. Use when the index is missing or corrupted.

**rebuild-state-counters** — walk every page and every event, recompute counters from scratch, write `state.json`. Use when the file is corrupted or counters drift. Slow; not a daily operation.

**rebuild-page-index** — re-derive `state.json:counters.pages_by_phase` by walking `pages/*/meta.yaml`.

### Page-lock operations

**acquire-page-lock** `{page-id, actor}` → atomic create `locks/pages/{page-id}.lock` with `{actor, acquired, ttl_seconds: 300}`. Returns `{status: "acquired"}` or `{status: "held", actor, expires_at}`.

A stage that acquired the lock keeps it to the end: `log-page-artifact` and `advance-phase` use a lock already held by the same actor instead of taking and releasing their own.

**release-page-lock** `{page-id, actor}` → delete `locks/pages/{page-id}.lock` if `actor` matches. Returns `{status: "released"}` or `{status: "not-held"}`.

### Canonical write events (logged to activity.ndjson)

| Operation                            | Event name                       |
| ------------------------------------ | -------------------------------- |
| Facility initialized                 | `facility.initialized`           |
| Single event written                 | (not logged individually)        |
| Page artifact written                | (not logged individually)        |
| Phase advanced                       | (the page.{phase} event covers it) |
| Batch ingested                       | `events.batch.ingested`          |
| Synthesis written                    | `synthesis.{daily,weekly,monthly,project}.generated` |
| Themes rebuilt                       | `longitudinal.{kind}.rebuilt` (evidence carries `snapshot_path`) |
| Principles or models rebuilt         | `principles.refreshed`, `models.refreshed` |
| Ledger row appended                  | (not logged individually)        |
| Validation run                       | `state.validated`                |
| Index rebuilt                        | `index.rebuilt`                  |
| State counters rebuilt               | `state.counters.rebuilt`         |
| Manifest edited                      | `manifest.edited`                |

## Concurrency discipline (enforced from CONCURRENCY.md)

- **Per-event writes are lock-free** — deterministic ids + atomic file creation = idempotent, safe, parallel.
- **state.json and manifest.yaml writes use advisory lockfiles** — `locks/state.json.lock`, `locks/manifest.yaml.lock`, 5-minute TTL.
- **Per-page writes use a per-page lock** — `locks/pages/{page-id}.lock`, 5-minute TTL. Held for one stage's duration.
- **Append-only logs and ledgers use O_APPEND** — `logs/*.ndjson`, `events/*.jsonl`, and `longitudinal/{decisions,commitments,people,verdicts,imports}.ndjson`; single-line writes < 4 KB are atomic per POSIX.
- **The bundled image tool follows the same rules** — `scripts/notella_images.py` takes the per-page lock for `quality.json`, `derived/` and `meta.yaml` edits, writes tmp + rename, appends single lines, and never touches `raw/`. It is the one writer besides these operations (and the desktop ledger aggregator) allowed to write facility files directly, because its work is pixel processing, not state logic.
- **Atomic renames for singletons** — `tmp + rename`, never overwrite in place. This includes `longitudinal/themes.json` (copied from the dated snapshot) and the aggregator's wholesale ledger rebuilds.
- **Snapshots are immutable** — files under `longitudinal/themes/` are written once per refresh day and never edited or removed.
- **Idempotency is mandatory** — every operation must be safe to retry.

## What these operations never do

- **Does not run any AI prompt** or write reports itself. The skills do that.
- **Does not judge.** Review verdicts are decided by the user in `notella-run`; `log-verdict` only appends the row and the `correction` event.
- **Does not classify, attribute, or rename projects.** Accepts whatever the caller passes; reattribution comes via correction events.
- **Does not delete pages or events.** Evidence is immutable. Period.
- **Does not measure or repair images.** Quality, orientation, duplicates and imports are `notella-read` (`scripts/notella_images.py`).
- **Does not advance a page's phase autonomously.** The caller (a pipeline skill or the orchestrator) requests the advance after writing the required artifact.

## Examples

### "Log a transcribe.json for page 2026-05-02-x7k2"

Caller (`notella-read`) calls `log-page-artifact` with the validated payload. The operation acquires the page lock, writes the artifact, appends to pipeline.ndjson, releases the lock.

### "Advance page 2026-05-02-x7k2 to phase=extracted"

Caller calls `advance-phase` with `to-phase: "extracted"`. The operation checks: current phase is `read`, `first-pass.json` and the files it is made from exist. If all green, updates meta.yaml and emits the `page.extracted` event.

### "What pages are stuck in classified?"

```
list-pages --phase=read
```

The orchestrator uses this to find pages that need `notella-read` to run.

### "How many pages did I capture this week broken down by project?"

```
count-pages --since=2026-04-26 --until=2026-05-03 → {total, by_phase, by_project, by_entry}
```

### "Get the previous themes snapshot"

```
get-themes-snapshot previous → {path: "longitudinal/themes/2026-05-09.json", json: {...}}
```

`notella-themes` measures its delta against this, and its monthly stage uses it for `theme_arc` start weights.

### "Record a verdict"

Caller (`notella-run`) calls `log-event` with `kind: correction`, `evidence.correction_type: "review-verdict"` and the row as evidence; when that returns `written` (not `duplicate`) it calls `log-verdict {row: {ts, target_kind, target_id, target_text, verdict, note, source_ref}}`, which appends to `longitudinal/verdicts.ndjson`.
