# Stage: first-pass — what the page means

Reads every Layer-1 file for one page and writes `first-pass.json`.

## Purpose

Take all of Layer 1 — transcribe, composition, diagram, sketch, table, metadata — and produce a coherent semantic picture. The six sections are the input shape that downstream synthesis (daily, project, weekly, themes) consumes; they're how a single page's meaning becomes queryable across the corpus.

## Inputs and outputs

**Input:** Page at `phase=read` with all required Layer-1 artifacts present (transcribe + composition + metadata always; diagram when `route_plan` asks for it). Sketch and table files are used when present, never required.

**Output:**
- `pages/{page-id}/first-pass.json` with the six sections below
- Page advanced to `phase=extracted`
- `page.extracted` event

## How a run executes

### Step 1 — Read configuration & all Layer-1 artifacts

```
manifest.yaml → model_defaults.first_pass
state get-page-artifact {page-id, artifact: transcribe}
state get-page-artifact {page-id, artifact: composition}
state get-page-artifact {page-id, artifact: metadata}
state get-page-artifact {page-id, artifact: diagram}     # optional
state get-page-artifact {page-id, artifact: sketch}      # when present
state get-page-artifact {page-id, artifact: table}       # older pages only
state get-page-artifact {page-id, artifact: classify}
```

Verify the required files are there: transcribe, composition and metadata always, diagram when `route_plan` asks for it (an empty stub counts as present). Sketch and table are never required. If a required file is missing, abort with `{status: "blocked", missing: [...]}`.

### Step 2 — Acquire the page lock

### Step 3 — Build the prompt

Use the prompt in `first-pass-prompt.md` — the complete system prompt, doc-type emphasis table and user prompt shipped with this plugin. Its user turn carries every Layer-1 artifact, not just the transcript:

```
## Classification context
{classify.json:doc_type}, content_mix={...}, route_plan={...}

## Transcript (cleaned)
{transcribe.json:cleanedTranscript}

## Marginalia
{transcribe.json:marginalia[] formatted as bullet list}

## Emphasis
{transcribe.json:emphasis[] formatted as "<span_text>: <mark_type> (intensity N)"}

## Page composition
zones: {composition.json:zones short labels}
dominant_flow: {composition.json:dominant_flow}
visual_hierarchy: {composition.json:visual_hierarchy top 3 prominent zones}

## Diagram structure                              ← only if diagram.json present
{diagram.json:layout_semantics}
nodes: {N nodes labeled}
edges: {M edges labeled}
utility: {utility_statement}

## Sketches                                        ← only if sketch.json present
{sketch.json:sketches[].subject + intent + affective_signal}

## Tables                                          ← only if table.json present
{table.json:tables[].interpretation}

## Metadata
title: {metadata.json:title}
summary: {metadata.json:summary}
projects: {metadata.json:projects}
people: {metadata.json:people}
documentType: {metadata.json:documentType}
cross_references: {N refs}
```

The first-pass model reads all of this and produces a coherent semantic integration.

### Step 4 — Call the model

Runs on the model in `manifest.yaml` `model_defaults.first_pass` (currently `sonnet`, chosen by the 2026-11-08 eval: the meaning layer every synthesis reads). When the orchestrator runs this stage it dispatches a subagent with that model; run directly, it uses the session model.

### Step 5 — Validate against the focused six-section schema

```yaml
content_summary: string                 # 3-5 sentences — primary surface for kanban cards & daily synthesis
structural_map:
  entities: [string]                    # consumed by themes; drives entity recurrence detection
  clusters: [string]                    # high-level groupings inside the page
  # NOTE: relationships removed — were "A → verb → B" strings with no graph store consuming them.
diagram_semantics:                      # may reference diagram.json ids; only required if diagram.json present and non-empty
  - diagram_id, purpose, representation_type, utility, actionability, ambiguity
action_intelligence:
  - task, owner_candidates, due_hint, dependencies, blockers, expected_outcome, confidence
tags:
  - name, confidence, rationale         # confidence threshold 0.7 for new tags
follow_up_queries: [string]             # 0-3 max; at least 1 when the page is mostly empty
page_id, model, generated_at, schema_version   # model = your exact model ID; schema_version "0.1.0"
```

**Removed sections** (rationale: produced but never consumed downstream):
- `value_hypotheses` — speculative; never resurfaced in synthesis. Use the synthesis layer's interpretation instead.
- `uncertainty_register` — useful for QA; if needed, log to pipeline.ndjson as warnings instead of polluting the artifact.

Output drops from ~1500 → ~1000 tokens per page (~33% savings on output spend).

Refuse to write if any required section is missing. Optional sections (diagram_semantics, action_intelligence) may be empty arrays when their inputs are absent.

### Step 5a — Doc-type-specific emphasis

Fill the prompt's `{{emphasis_block}}` from the table in `first-pass-prompt.md`, chosen by `metadata.json:documentType`. An unknown or missing type means no emphasis. Never use `classify.json:doc_type` for this: it mostly holds layout types such as `mixed_text_diagram`.

### Step 6 — Cross-validate against Layer 1

Sanity checks that catch hallucination:

- Every entity in `structural_map.entities` appears either in transcribe.json's transcript text or in metadata.json's projects/people/organisations/geography.
- Every diagram referenced in `diagram_semantics` has a matching `diagram_id` in `diagram.json` (if present).
- Every action in `action_intelligence` is grounded in transcript text or marginalia.
- Tags are a subset of metadata.json:tags ∪ a small number of newly-discovered tags (confidence > 0.7 required for new ones).

If a sanity check fails, log a warning to pipeline.ndjson (one row per warning: `artifact: "first-pass"`, `status: "warning"`, `message`) but do not refuse the write — first-pass occasionally surfaces inferences that aren't literally in Layer 1, and that's part of its job. Hard refusal only on schema violations.

### Step 7 — Write the artifact

```
state log-page-artifact {page-id, artifact: first-pass, payload: <validated>}
```

### Step 8 — Advance phase

```
state advance-phase {page-id, to-phase: extracted, by-actor: notella-extract}
```

With `--reprocess` on a page already past `read`, leave the phase alone. Otherwise this emits the `page.extracted` event:

```yaml
evidence:
  entities_count: 12
  clusters_count: 4
  actions_count: 5
  tags_count: 6
  follow_up_queries_count: 3
  doc_type_emphasis: "meeting-notes"      # which prompt branch was taken
```

### Step 9 — Release the page lock

## Idempotency

Standard. With `--reprocess`: overwrite, emit `correction`, downstream synthesis layers may need re-run if their inputs changed materially.

## Failure modes

| Failure                                                  | Behavior |
| -------------------------------------------------------- | -------- |
| Required Layer-1 artifact missing                        | Abort with status=blocked, list missing artifacts. Orchestrator re-runs the missing specialist. |
| A required section is missing                            | Refuse the write; surface the gap; one retry; on second failure, log error. |
| Hallucinated entity (not in Layer 1)                     | Logged as a warning, not refused; the entity may still be a legitimate inference. |
| Page is mostly empty (e.g. a single sketch)              | All six sections may be sparse; minimums are: content_summary present, tags >= 1, follow_up_queries >= 1. |

## What this stage does NOT do

- Does not run on multi-page or daily scopes — that's the synthesis layer.
- Does not write to the KG (deferred).
- Does not change Layer-1 artifacts. If first-pass disagrees with a Layer-1 specialist, it logs a warning to `pipeline.ndjson` rather than overwriting.

## Examples

### "First-pass page 2026-05-02-x7k2"

```json
{
  "content_summary": "A Q2 prioritization grid (2x2 of effort vs value) covering five workstreams in the sovereign infrastructure roadmap. Three workstreams are categorized as quick wins, one as 'avoid'. The page raises explicit concerns about resource overlap with Project Sunshine and asks whether Alice has bandwidth.",
  "structural_map": {
    "entities": ["Project Sunshine", "Alice", "sovereign infrastructure roadmap", "Q2"],
    "clusters": ["prioritization workstreams", "open questions"]
  },
  "action_intelligence": [
    {
      "task": "Confirm Alice's bandwidth for Project Sunshine in Q2",
      "owner_candidates": ["David"],
      "due_hint": "before Q2 starts",
      "confidence": 0.85
    }
  ],
  "follow_up_queries": [
    "What is Alice's actual capacity for Q2?",
    "Where is workstream-3 documented in detail?"
  ],
  "...": "..."
}
```
