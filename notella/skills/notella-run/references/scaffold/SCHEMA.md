# SCHEMA — `~/notella/`

**The contract every skill obeys.** If a file in `~/notella/` doesn't match this schema, `notella_run.py validate` will flag it.

## Directory layout

```
~/notella/
├── manifest.yaml                # the one settings file: identity, projects, people, budgets, models, thresholds
├── state.json                   # live counters, cursors, lock state
├── SCHEMA.md                    # this file
├── README.md                    # tour of the facility
├── CONCURRENCY.md               # write protocol, locking, conflict resolution
│
├── inbox/                       # photos drop here; notella-read drains it (depth 1 only)
│   └── _held/                   # duplicates held back from intake by notella-images `hold`
│       ├── IMG_4419.HEIC        #   the held photo
│       └── IMG_4419.HEIC.held.json   # why: decision, matched page, distance, sha256, dhash
│
├── pages/                       # the durable record per page (a folder per page)
│   └── {page-id}/
│       ├── meta.yaml            # phase, attributions, links
│       ├── raw/                 # immutable original photo
│       │   └── page.{ext}
│       ├── derived/
│       │   ├── page.jpg         # decoded at intake (EXIF applied); rebuilt from raw/ by notella-images fix
│       │   └── thumb.jpg
│       ├── quality.json         # image quality, perceptual hash, orientation verdict (notella-images)
│       ├── classify.json        # Layer 1 — diagnosis
│       ├── transcribe.json      # Layer 1 — text + marginalia + emphasis
│       ├── composition.json     # Layer 1 — page-level spatial map
│       ├── diagram.json         # Layer 1 — diagrams (conditional)
│       ├── sketch.json          # Layer 1 — sketches (conditional)
│       ├── table.json           # Layer 1 — tables (conditional)
│       ├── metadata.json        # Layer 2 — date, page-no., tags, refs
│       ├── first-pass.json      # Layer 2 — semantic integration (8 sections)
│       ├── actions.json         # Layer 2 — deeper actions (conditional)
│       └── revisions/           # human edits to transcripts, append-only
│
├── entries/                     # multi-page session records
│   └── {entry-id}/
│       └── meta.yaml
│
├── events/                      # atomic evidence — append-only, never edited
│   ├── 2026-05-02/
│   │   ├── page.intake-2026-05-02-a3f9c1.json
│   │   ├── page.classified-2026-05-02-7e2b04.json
│   │   └── ...
│   └── 2026-05-02.jsonl         # daily index — one line per event
│
├── daily/                       # daily intelligence reports
│   ├── 2026-05-02.md
│   └── 2026-05-02.json
│
├── weekly/
│   ├── 2026-W18.md
│   └── 2026-W18.json
│
├── monthly/                     # month-in-review briefs
│   ├── 2026-05.md
│   └── 2026-05.json
│
├── 2026-05-02.md
│       └── 2026-05-02.json
│
├── longitudinal/                # rolling intelligence (themes rebuilt monthly; ledgers after every daily)
│   ├── themes/                  # one snapshot per refresh — history, never edited
│   │   ├── 2026-05-09.json
│   │   └── 2026-06-01.json
│   ├── themes.json              # byte-identical copy of the latest snapshot (the path tools read)
│   ├── themes.md                # rendered from themes.json on every refresh
│   ├── trajectory.json
│   ├── patterns.json
│   ├── decisions.ndjson         # ledger — every daily new_decisions row (aggregator, rebuilt wholesale)
│   ├── commitments.ndjson       # ledger — every action with a state annotation (aggregator, rebuilt wholesale)
│   ├── people.ndjson            # ledger — one row per canonical person (aggregator, rebuilt wholesale)
│   ├── verdicts.ndjson          # ledger — human verdicts from notella-run (append-only)
│   ├── imports.ndjson           # ledger — every import decision: staged / skipped / held / released (append-only)
│   ├── principles.json          # guiding principles with evidence pages (notella-themes, monthly)
│   ├── principles.md            # rendered from principles.json
│   ├── principles-context.md    # ≤ 25 lines, paste-anywhere summary of the active principles
│   ├── models/                  # one snapshot per models refresh — history, never edited
│   │   └── 2026-11-08.json
│   ├── models.json              # mental models with computed lifecycle; copy of the latest snapshot
│   ├── models.md                # rendered from models.json
│   └── models-context.md        # ≤ 25 lines, the models in play
│
├── logs/
│   ├── activity.ndjson          # every state mutation
│   ├── pipeline.ndjson          # page-stage runs (was the queue page)
│   ├── llm-calls.ndjson         # full audit trail (was the history page)
│   ├── review-pending.md        # items awaiting a verdict, rendered by notella-run
│   ├── inventory-audit.json     # last source-folder audit vs the facility (notella-read `audit`)
│   └── inbox-check.json         # last inbox duplicate + quality check (notella-read `inbox-check`)
│
└── locks/
    ├── state.json.lock
    ├── manifest.yaml.lock
    └── pages/
        └── {page-id}.lock       # held only while a stage writes a page artifact
```

---

## Page id format

`{date}-{shortuuid4}` — example: `2026-05-02-x7k2`.

- `date`: ISO-8601 calendar date the page was *captured* (from EXIF if present, otherwise intake date).
- `shortuuid4`: 4 characters from the alphabet `abcdefghjkmnpqrstuvwxyz23456789` (Crockford-flavored, no `i/l/o/0/1` to avoid ambiguity). ~700K combinations per day.

Re-running intake on the same source file produces the same page-id (the hash is over EXIF capture-time + file-content-hash, not wall clock).

## Entry id format

`ent_{date}-{shortuuid4}` — same alphabet. Generated when intake decides to group multiple photos into one entry by EXIF capture-time window.

## Event id format

`{kind}-{date}-{hash}` — example: `page.transcribed-2026-05-02-a4b2c1`.

`hash` is the first 6 hex chars of `sha256(canonical_payload)` where canonical_payload is a sorted-keys JSON of the event's `evidence` plus `page_id`.

---

## Page record — `pages/{page-id}/meta.yaml`

```yaml
schema_version: "0.1.0"
id: 2026-05-02-x7k2
entry_id: ent_2026-05-02-aab1
phase: filed                              # one of: read | extracted | filed
phase_history:                            # a migrated page keeps its older entries too
  read: 2026-05-02T09:14:22Z
  extracted: 2026-05-02T09:15:48Z
  filed: 2026-05-02T09:16:21Z
# phase_before: archived                  # only on a migrated page: its phase before 0.6
source_filename: IMG_4421.HEIC
source_capture_time: 2026-05-02T09:13:51Z   # from EXIF, may be null
ingested_at: 2026-05-02T09:14:22Z
content_mix:                              # mirrored from classify.json for fast filter
  text: 60
  diagram: 25
  table: 0
  symbolic: 5
confidence: 0.86                          # mirrored from classify.json
tags: [project-atlas, q2-planning, strategy]
project_attributions: [project-atlas]
person_attributions: [alice, bob]
links_to: [2026-05-01-q4n9]               # other page-ids
errors: []                                # any pipeline errors that didn't recover
orientation_fix:                          # optional — set by notella-images fix; absent = derived is raw + EXIF
  rotate: 180                             # clockwise degrees applied after EXIF: 0 | 90 | 180 | 270
  flip: none                              # none | horizontal | vertical, applied after the rotation
  applied_at: 2026-11-08T20:19:52Z
  by: notella-images
duplicate_of: 2025-12-01-4794             # optional — this page's raw image duplicates that page; syntheses skip it
```

`orientation_fix` is the **absolute** transform from `raw/` (EXIF orientation applied first) to `derived/page.jpg`; it is replaced, never accumulated, and removed by `fix --reset`. `duplicate_of` names the original (never another duplicate) and comes with an `errors` note; the page keeps its phase.

## Image quality — `pages/{page-id}/quality.json`

Written by `notella-images` (`scripts/notella_images.py scan`, at intake, in orchestrator step 2, and after every `fix`). A measurement, not evidence: it is recomputed whenever `derived/page.jpg`, `classify.json`, `transcribe.json` or `meta.yaml` is newer. The desktop app reads it.

```yaml
schema_version: "0.1.0"
computed_at: ISO-8601
source: derived | raw                     # which file the pixel metrics describe
width: int                                # as displayed (EXIF applied)
height: int
megapixels: float                         # 2 decimals
exif_orientation: 1-8 | null              # of raw/
brightness: float                         # mean luminance 0-255, 1 decimal (512 px decode)
contrast: float                           # luminance std-dev, 1 decimal
sharpness: float                          # variance of the 4-neighbour Laplacian, 1 decimal
dark_fraction: float                      # share of pixels < 40, 3 decimals
bright_fraction: float                    # share of pixels > 245, 3 decimals
sha256_raw: hex | null
dhash: 16 hex                             # 64-bit difference hash of raw/ (9x8 grayscale)
grade: good | fair | poor                 # poor: >= 2 quality warnings; fair: 1
warnings: [blurry | dark | overexposed | low-contrast | low-resolution | exif-rotated]   # exif-rotated is informational
orientation:
  status: ok | suspected | fixed | unknown
  suggested: {rotate: 0|90|180|270, flip: none|horizontal|vertical} | null   # absolute transform for `fix`
  sources: [orientation-fix | classify | stamp-position | classify-legacy | exif | low-transcript-confidence | review-cleared]
```

`notella-read` (transcribe) refuses a page whose status is `suspected` with a non-null `suggested` (reason `orientation`) until it is fixed or cleared in review.

## Layer 1 artifacts

### `classify.json`

```yaml
schema_version: "0.1.0"
doc_type: handwritten_text | mixed_text_diagram | diagram | sketch | table | checklist | whiteboard | unknown
content_mix:
  text: 0-100
  diagram: 0-100
  table: 0-100
  symbolic: 0-100
orientation:                              # optional; what to do to the image to make the page upright
  rotate: 0 | 90 | 180 | 270              # clockwise
  flip: none | horizontal | vertical      # after the rotation
  confidence: 0.0-1.0
  evidence: string
                                          # legacy form still readable: orientation: "upright" | "rotated_180" | ...
route_plan:                               # subset of route_plan_vocab from manifest
  - transcription
  - composition
  - tagging
  - diagram_interpretation                # only if diagram + symbolic >= 15%
  - sketch_interpretation                 # only if sketch elements present
  - table_extraction                      # only if table doc_type or table content
  - action_decision                       # only if visible tasks/decisions
  - value_signal                          # only if hypotheses/insights present
confidence: 0.0-1.0
fallback_strategy: string | "none"
```

### `transcribe.json`

```yaml
schema_version: "0.1.0"
rawTranscript: string
cleanedTranscript: string                 # markdown
extractedDate: "YYYY-MM-DD" | null
extractedDateConfidence: 0.0-1.0
extractedPageNumber: string | null
extractedPageNumberSource: top-right | other | inferred | null
transcriptConfidence: 0.0-1.0
marginalia:
  - position: top | bottom | left | right | inline
    content: string
    target_span_id: string | null
    kind: annotation | callout | arrow-to | correction | aside
    bbox_pct: [x0, y0, x1, y1]
emphasis:
  - span_id: string
    span_text: string
    mark_type: underline | double-underline | circle | star | box | color | exclamation | arrow-to
    intensity: 1 | 2 | 3
```

### `composition.json` (page-level spatial map; always runs)

```yaml
schema_version: "0.1.0"
zones:
  - id: z1
    region: top | top-left | top-right | left | center | right | bottom | bottom-left | bottom-right | margin-top | margin-bottom | margin-left | margin-right | full-width
    bbox_pct: [x0, y0, x1, y1]
    content_summary: string
    dominant_kind: text | diagram | sketch | table | mixed | empty
    visual_element_ids: [ve_001, ve_002]
dominant_flow: top-down | left-right | right-left | bottom-up | radial | scattered | centered | none
reading_order: [z1, z2, z3]
visual_hierarchy:
  - zone_id: z1
    prominence: 1-5
    reasoning: string
cross_zone_connections:
  - from: z1
    to: z3
    kind: arrow | line | dotted-line | implicit | repeated-motif
    evidence_element_id: ve_017
whitespace_signal: dense | balanced | sparse | very-sparse
```

### `diagram.json` (conditional)

```yaml
schema_version: "0.1.0"
nodes:
  - id: n1
    label: string
    role: container | process | decision | flow | dependency | unknown
    description: string                   # optional
    visual_element_id: ve_004
edges:
  - from: n1
    to: n2
    label: string                         # optional
    relation_type: causal | flow | dependency | sequence | association
    visual_element_id: ve_005
layout_semantics: string
utility_statement: string
actionability_score: 0.0-1.0
ambiguities: [string]
diagram_count: int
```

### `sketch.json` (conditional)

```yaml
schema_version: "0.1.0"
sketches:
  - id: sk_001
    bbox_pct: [x0, y0, x1, y1]
    subject: string                       # "human face", "abstract scene", "process metaphor"
    technique: line | shading | cartoon | technical | mixed
    intent: decorative | illustrative | explanatory | exploratory | mnemonic
    elements:
      - kind: figure | shape | line | annotation
        bbox_pct: [...]
        label: string                     # optional
        visual_element_id: ve_011
    text_association:
      adjacent_to_zone: z2 | null
      relationship: explains | illustrates | decorates | unrelated
    affective_signal: calm | energetic | playful | serious | uncertain | frustrated
    confidence: 0.0-1.0
sketch_count: int
```

### `table.json` (conditional)

```yaml
schema_version: "0.1.0"
tables:
  - id: tb_001
    bbox_pct: [x0, y0, x1, y1]
    structural_type: comparison-matrix | decision-grid | eisenhower | 2x2 | data-table | unknown
    column_headers: [string]
    row_labels: [string]
    cells:
      - row: int
        col: int
        content: string
        visual_element_id: ve_023
    units: string | null
    interpretation: string
table_count: int
```

### Shared primitive: `visual_element`

Used inside `composition.json`, `diagram.json`, `sketch.json`, and `table.json` to refer to spatial regions consistently across artifacts.

```yaml
{
  id: "ve_001",                           # stable per page; sequential per artifact
  kind: "node" | "edge" | "figure" | "shape" | "line" | "symbol" | "text-block" | "cell",
  bbox_pct: [x0, y0, x1, y1],            # 0.0-1.0, top-left origin
  label: string                           # optional
}
```

## Layer 2 artifacts

### `metadata.json`

```yaml
schema_version: "0.1.0"
date: "YYYY-MM-DD" | null
pageNumber: string | null
title: string                             # 6-10 words, specific to content
summary: string                           # 2-4 sentences
tags: [string]                            # lowercase-hyphenated, 8-15
projects: [string]
themes: [string]
ideas: [string]
people: [string]
organisations: [string]
geography: [string]
actionItems: [string]
documentType: strategy-map | project-plan | meeting-notes | brainstorm | action-list | framework-diagram | ecosystem-map | business-development | research-notes | personal-reflection | mixed
cross_references:
  - kind: page-ref | date-ref | person-ref | project-ref | external-doc | url
    target: string
    evidence_span: string
```

### `first-pass.json`

Carries notella's existing 8-section schema:

```yaml
schema_version: "0.1.0"
content_summary: string                   # 3-5 sentences, signal-dense
structural_map:
  entities: [string]
  relationships:
    - "A → verb → B"
  clusters: [string]
diagram_semantics:                        # may reference diagram.json ids
  - diagram_id: string
    purpose: string
    representation_type: flowchart | mind-map | timeline | matrix | venn | sketch
    utility: string
    actionability: string
    ambiguity: string
action_intelligence:
  - task: string
    owner_candidates: [string]
    due_hint: string
    dependencies: [string]
    blockers: [string]
    expected_outcome: string
    confidence: 0.0-1.0
value_hypotheses:
  - hypothesis: string
    value_type: strategic | operational | technical | personal | financial | creative
    confidence: 0.0-1.0
tags:
  - name: string
    confidence: 0.0-1.0
    rationale: string
uncertainty_register:
  - span: string
    issue: string
    severity: low | medium | high
follow_up_queries: [string]
```

### `actions.json` (conditional)

```yaml
schema_version: "0.1.0"
actions:
  - task: string
    owner_candidates: [string]
    due_hint: string                      # optional
    dependencies: [string]
    blockers: [string]
    expected_outcome: string              # optional
    confidence: 0.0-1.0
total_actions: int
high_confidence_count: int
```

---

## Event envelope — `events/YYYY-MM-DD/{id}.json`

```json
{
  "schema_version": "0.1.0",
  "id": "page.transcribed-2026-05-02-a4b2c1",
  "kind": "page.transcribed",
  "timestamp": "2026-05-02T09:15:12Z",
  "page_id": "2026-05-02-x7k2",
  "entry_id": "ent_2026-05-02-aab1",
  "project_slug": null,
  "evidence": {
    "transcript_confidence": 0.86,
    "extracted_date": "2026-05-02",
    "char_count": 1842
  },
  "ingested_at": "2026-05-02T09:15:13Z",
  "harvester_version": "notella-read@0.6.2"
}
```

### Required fields

| Field               | Type     | Notes                                         |
| ------------------- | -------- | --------------------------------------------- |
| `id`                | string   | `{kind}-{date}-{hash}`. Deterministic.        |
| `kind`              | enum     | See "Event kinds" below.                      |
| `timestamp`         | ISO-8601 | When the event happened (not when ingested).  |
| `page_id`           | string?  | Required for all `page.*` kinds.              |
| `entry_id`          | string?  | Optional.                                     |
| `project_slug`      | string?  | Optional; one of `manifest.yaml:projects.*.slug`. |
| `evidence`          | object   | Kind-specific structured proof.               |
| `ingested_at`       | ISO-8601 | When the event was written.           |
| `harvester_version` | string   | Semver of the calling skill.                  |

### Event kinds

| Kind                    | Meaning                                          |
| ----------------------- | ------------------------------------------------ |
| `page.intake`           | New page minted from inbox.                      |
| `page.classified`       | classify.json written.                           |
| `page.transcribed`      | transcribe.json written.                         |
| `page.extracted`        | first-pass.json written; phase moved.            |
| `page.filed`            | Page finished, or a duplicate or stuck; phase moved. |
| `synthesis.daily`       | Daily intelligence written.                      |
| `synthesis.weekly`      | Weekly synthesis written.                        |
| `synthesis.monthly`     | Monthly synthesis (month in review) written.     |
| `themes.refreshed`      | Longitudinal themes rebuilt; evidence carries `snapshot_path`, `previous_snapshot`, `delta_counts`. |
| `principles.refreshed`  | `longitudinal/principles.json` rebuilt by `notella-themes` (principles); evidence carries counts. |
| `models.refreshed`      | `longitudinal/models.json` (+ snapshot, md, context) rebuilt by `notella-themes` (models); evidence carries counts by stage. |
| `inbox.drained`         | Intake processed the inbox.                      |
| `manifest.edited`       | Manifest updated.                                |
| `correction`            | Correction to an earlier event/artifact. `evidence.correction_type` distinguishes `reprocess` (a synthesis overwritten), `review-verdict` (a human verdict from `notella-run` (review), mirrored in `longitudinal/verdicts.ndjson`), `orientation-fix` (`derived/` rebuilt with `{rotate, flip, previous, reset}` by `notella-images fix`), `duplicate-raw-image` (`meta.yaml:duplicate_of` set by `notella-images mark-duplicate`; evidence `{duplicate_of, exact, distance, note}`), and others. |

---

## State.json

```json
{
  "schema_version": "0.1.0",
  "first_intake_at": null,
  "last_intake_at": null,
  "last_synthesis_at": {
    "daily": null,
    "weekly": null,
    "monthly": null
  },
  "last_longitudinal_at": null,
  "last_orchestrator_run": null,
  "counters": {
    "pages_total": 0,
    "pages_by_phase": { "read": 0, "extracted": 0, "filed": 0 },
    "entries_total": 0,
    "events_total": 0,
    "events_by_kind": {}
  },
  "active_locks": []
}
```

---

## Daily synthesis (`daily/YYYY-MM-DD.json`)

Carries notella's existing `DailyIntelligenceSchema`:

```yaml
schema_version: "0.1.0"
date: "2026-05-02"
generated_at: ISO-8601
pages_analyzed: int
new_decisions:
  - decision: string
    source_page_id: string
    confidence: 0.0-1.0
unresolved_questions:
  - question: string
    context: string
    source_page_id: string
top_priorities:
  - priority: string
    urgency: high | medium | low
    source_page_id: string
momentum_signals: [string]
key_entities_active:
  - name: string
    entity_type: person | project | organization | concept | place | task | decision
    activity_summary: string
synthesis_notes: string
parked:                                     # open items not raised in the last 7 days, same shapes
  top_priorities: [...]
  unresolved_questions: [...]
```

Carried items also have `status`, `carried_since` and `last_raised`.

The matching `daily/YYYY-MM-DD.md` is the human-readable narrative.

## Weekly synthesis (`weekly/YYYY-Www.json`)

Same shape as the existing notella weekly report: executive summary, key themes evolved, projects progressed, people and relationships, ideas and insights, action items, suggested focus for next week.

## Monthly synthesis (`monthly/YYYY-MM.json`)

Written by `notella-themes` (monthly) after the month closes (or with `--partial`). Counts, buckets, weights, directions, people lists and scorecard rows are pre-computed from data; the model writes notes, flags, outcomes, the watchlist and the narrative.

```yaml
schema_version: "0.1.0"
month: "YYYY-MM"
generated_at: ISO-8601
partial: bool
weeks_covered: ["YYYY-Www"]                 # weeklies read (ISO weeks overlapping the month)
weeks_missing: ["YYYY-Www"]
sources:
  previous_monthly: "monthly/YYYY-MM.json" | null
  themes_current: "longitudinal/themes/YYYY-MM-DD.json" | null
  themes_previous: "longitudinal/themes/YYYY-MM-DD.json" | null
  themes_current_stale: bool
  ledgers: { decisions: bool, commitments: bool, people: bool, verdicts: bool }
pages_total: int
pages_by_project: { slug: int }             # "(none)" for unattributed
pages_by_weekday: { Mon: int, Tue: int, Wed: int, Thu: int, Fri: int, Sat: int, Sun: int }
theme_arc:
  - theme: string
    start_weight: primary | secondary | emerging | fading | null
    end_weight: primary | secondary | emerging | fading | null
    direction: rising | held | fell | new | gone
    evidence_pages: [page-id]               # ≤ 5
    note: string
decisions_made:
  - { decision: string, date: "YYYY-MM-DD", page_id: string, revisited: bool, revisit_note: string }
commitments_aging:
  buckets: { "<7d": int, "7-30d": int, "30-90d": int, ">90d": int }
  oldest:                                   # ≤ 5
    - { task: string, source_date: "YYYY-MM-DD", state: proposed | owner_confirmed | in_progress }
  closed_this_month: int
  dropped_this_month: int
people_movement:
  new: [string]                             # first_seen in the month
  steady: [string]                          # mentioned this month and in ≥ 1 earlier month
  gone_quiet: [string]                      # mentioned in ≥ 2 earlier months, zero this month
forecast_scorecard:                         # one row per previous monthly watchlist item and per previous snapshot emergent_topic
  - { prediction: string,
      source: "monthly/YYYY-MM.json#next_month_watchlist[i]" | "longitudinal/themes/YYYY-MM-DD.json#emergent_topics[i]",
      outcome: held | partial | missed | unknown, evidence: string }
next_month_watchlist:                       # 3–5, each falsifiable; verdicts key on hash(prediction) and source_ref
  - { id: "YYYY-MM-w1", prediction: string, signal_to_watch: string, falsified_if: string }
narrative: string                           # 3–6 paragraphs
suggested_focus_next_month: [string]        # 3–5
notes: [string]
```

The matching `monthly/YYYY-MM.md` is titled "Month in review — {Month YYYY}" with sections Narrative, Theme arc, Forecast scorecard, Decisions, Commitments aging, People movement, Watchlist for next month, Suggested focus.

## Old project briefs (`projects/{slug}/{date}.json`)

Written until 0.6, by a skill that is gone. A folder that has them keeps them; nothing reads or adds to them.

## Themes snapshot (`longitudinal/themes/YYYY-MM-DD.json`, copied to `longitudinal/themes.json`)

Written by `notella-themes`, one file per refresh day. `longitudinal/themes.json` is always a byte-identical copy of the newest snapshot; `longitudinal/themes.md` is rendered from it on the same run. Snapshots are never edited or deleted.

```yaml
schema_version: "0.2.0"
generated_at: ISO-8601
corpus_summary:
  pages_total: int
  date_range: { since: "YYYY-MM-DD", until: "YYYY-MM-DD" }   # since = earliest page's authoritative date unless --since narrowed it
  top_projects: [string]
delta:                                      # deterministic; computed against the previous snapshot before the model runs
  previous_snapshot: "longitudinal/themes/YYYY-MM-DD.json" | null
  pages_added_since: int
  themes_new: [string]
  themes_gone: [string]
  weight_changes: [{ theme: string, from: weight, to: weight }]
  trajectory_changes: [{ theme: string, from: trajectory, to: trajectory }]
  emergent_promoted: [string]               # emergent_topics last time, themes now
  emergent_dropped: [string]
delta_notes: string                         # model's explanation of any disagreement with the delta; empty when none
themes:
  - { name, description, weight: primary | secondary | emerging | fading, first_seen, last_seen, pages_count,
      trajectory: rising | steady | declining | episodic, evidence_pages: [page-id], related_themes: [string] }
emergent_topics:
  - { name, first_seen, pages_count, why_notable }
fading_topics:
  - { name, last_substantive_mention, prior_weight, why_fading_might_matter }
persistent_open_questions:
  - { question, first_raised, times_raised, latest_page }
conceptual_evolution:
  - { concept, evolution_summary, key_pages: [page-id] }
momentum_summary: string
```

## Ledgers (`longitudinal/*.ndjson`)

One JSON object per line, each line < 4 KB. `decisions`, `commitments` and `people` are rebuilt wholesale (tmp + rename) by the desktop aggregator after daily synthesis; `verdicts` is append-only, written by `notella-run` (review) through `state append-ledger`. All four are read by `notella-themes` (monthly). `imports` is append-only, written by `scripts/notella_images.py` (`stage`, `hold`, `release`).

| File | Row shape | Writer |
| ---- | --------- | ------ |
| `decisions.ndjson` | `{ date, page_id, description, source }` | aggregator |
| `commitments.ndjson` | `{ task_id, task, date, page_id, owner_candidates, priority, state: proposed \| owner_confirmed \| in_progress \| done \| abandoned, source }` — `task_id = hash(task)` (FNV-1a 32-bit over the normalised text, as defined in `notella-run` (review)); older rows carry `description` in place of `task` and no `task_id` | aggregator |
| `people.ndjson` | `{ name, canonical, first_seen, last_seen, mentions_total, mentions_by_month: {"YYYY-MM": n}, projects: [], pages_sample: [] }` | aggregator |
| `verdicts.ndjson` | `{ ts, target_kind: commitment \| question \| focus \| watch \| forecast \| image \| held_import \| principle \| model, target_id, target_text, verdict: done \| drop \| carry \| wrong \| pin \| promote \| demote \| merge \| borrowed-from, note, source_ref }` (`pin` for principles and models; the last four for models only) | `notella-run` (review) (append-only) |
| `imports.ndjson` | `{ ts, source_path, sha256, dhash, decision: staged \| skipped_exact \| skipped_near \| skipped_quality \| skipped_within_source \| skipped_missing \| skipped_changed \| held_exact \| held_near \| released, matched_page, distance, quality_grade, inbox_name, held_name? }` | `notella_images.py` (append-only) |

Every verdict row is also emitted as a `correction` event with `evidence.correction_type: "review-verdict"`. `target_id` is `hash(target_text)` for `watch | question | focus | forecast` and the ledger's `task_id` for `commitment`; `source_ref` points at the item (`monthly/{YYYY-MM}.json#next_month_watchlist[i]` for a forecast). A later verdict on the same `target_id` supersedes an earlier one.

`target_id` for the newer kinds: `image` → the page id; `held_import` → the first 16 hex of the held file's sha256; `principle` → the principle id.

`logs/review-pending.md` is the human-readable queue of items awaiting a verdict, rendered by `notella-run` (review); it is regenerated, not appended.

## Principles (`longitudinal/principles.json`, `principles.md`, `principles-context.md`)

Written by `notella-themes` (principles) (monthly, after themes; orchestrator step 7): the principles the owner states and re-states, each with `id`, `statement`, `paraphrases`, `domain`, `first_seen`, `last_asserted`, `times_asserted`, `evidence_pages`, `evidence_quotes`, `status: active | dormant | contested | retired`, `confirmed`, `pinned`, `tensions`, `implied_actions`. The full shape lives in that skill. All three files are rewritten together (tmp + rename) on each refresh, which emits `principles.refreshed`.

## Import and inbox reports (`logs/inventory-audit.json`, `logs/inbox-check.json`)

Views, overwritten on each run (tmp + rename), written by `scripts/notella_images.py`:

- `inventory-audit.json` — `{schema_version, generated_at, sources[], summary{counts}, files[{path, size_bytes, sha256, dhash, status: in_facility_exact | near_duplicate | duplicate_within_source | new | skipped | error, page_id, distance, quality_grade, ...}], facility_duplicates{exact[[a,b]], near[{a,b,distance,marked}]}}`
- `inbox-check.json` — `{generated_at, files[{name, sha256, dhash, status: new | in_facility_exact | near_duplicate | duplicate_within_inbox, page_id, distance, quality{grade, warnings, ...}, exif_orientation}]}`

## Activity log entry

```json
{"ts": "2026-05-02T09:15:13Z", "actor": "notella-read", "event": "events.batch.ingested", "kind": "page.transcribed", "count": 1, "summary": "Transcribed page 2026-05-02-x7k2"}
```

## Pipeline log entry

```json
{"ts": "2026-05-02T09:15:12Z", "actor": "notella-read", "page_id": "2026-05-02-x7k2", "artifact": "transcribe", "status": "written", "duration_ms": 4823}
```

## LLM call log entry

```json
{"ts": "2026-05-02T09:15:08Z", "actor": "notella-read", "page_id": "2026-05-02-x7k2", "task": "transcribe", "provider": "anthropic", "model": "claude-sonnet-4-6", "tokens": {"input": 1842, "output": 2103}, "latency_ms": 4391, "status": "complete"}
```

---

## Ground rules

1. **Evidence is immutable.** Once a page artifact or event file is written, it is never edited. Corrections go in via a new event with `kind: "correction"` referencing the original. `raw/` is never modified by anything. Two page files are regenerable views rather than evidence: `derived/` (rebuilt from `raw/` by `notella-images fix`, which records an `orientation-fix` correction) and `quality.json` (recomputed by every scan).
2. **All writes follow the plugin's `shared/state.md`.** No skill changes `~/notella/` any other way, except the two bundled tools that follow the same discipline (per-page lock, tmp + rename, single-line appends): `scripts/notella_images.py` (quality.json, derived/, `orientation_fix` / `duplicate_of` in meta.yaml, inbox/_held/, imports.ndjson, the two import reports, its correction events) and the desktop ledger aggregator.
3. **Per-day directories.** Events are filed under `events/YYYY-MM-DD/` to keep directories from getting absurdly large.
4. **Daily JSONL is regenerable.** If `events/2026-05-02.jsonl` is lost, `state rebuild-events-index 2026-05-02` recreates it from the per-event JSONs.
5. **Schema versions are explicit.** Every file declares its `schema_version`. Migrations are versioned.
6. **Pages are the durable record.** Synthesis layers may be deleted and rebuilt from page records without loss — with one exception: `longitudinal/verdicts.ndjson` holds human judgements that exist nowhere else. Treat it like `pages/`.
7. **Snapshots and ledgers are append-only.** A themes snapshot is written once; a ledger row is never edited. Supersede, don't rewrite.

## What this schema does NOT cover

- **Theme inference rules** — that's `notella-themes`'s job.
- **Project attribution rules** — the state rules accept whatever the caller decided; corrections via `correction` events.
- **Privacy / redaction policy** — covered separately. Default: nothing leaves `~/notella/` unless an export skill does so explicitly.
- **KG materialization** — deferred. The data exists in `first-pass.json:structural_map`; a future `notella-kg` will materialize.

## Models (`longitudinal/models.json`, `models/{date}.json`, `models.md`, `models-context.md`)

Written by `notella-themes` (models) (monthly, after principles): the named thinking structures in the notebook — frameworks, matrices, hierarchies, loops, pipelines, maps, stacks, lenses, metaphors, principle sets. Each record carries `id`, `name`, `aliases`, `kind`, `domain`, `provenance: borrowed | adapted | original`, `borrowed_from`, `statement`, a computed `stage: glimpse | forming | functional | ready | deployed` with a dated `stage_history`, `status: active | dormant | contested | retired`, `assertion_pages` (drawn or named), `evidence_pages` (≤ 8), `evidence_quotes`, `canonical_shape` (a subgraph of one page's `diagram.json`), `shape_stability`, `vocabulary`, `applied_to`, `decisions_informed`, `commitments_generated`, `people_shared_with`, `deployments`, an eight-item `readiness` checklist, `next_step`, `tensions`, `related_models`, `lineage`, `confirmed`, `pinned`, `verdict_stage`. The stage and status rules and the full shape live in that skill; the desktop contract is `notella-desktop/src/lib/models-types.ts` (`GET /api/models`). Each refresh writes a dated snapshot, then the md files, then `models.json` (tmp + rename), and emits `models.refreshed`.
