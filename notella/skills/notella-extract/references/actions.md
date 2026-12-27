# Stage: actions — every task on the page

First-pass names the main few actions. This stage writes the complete list to `actions.json`: explicit tasks, implied ones, deferred decisions and promised follow-ups.

## Purpose

Capture the action surface of a page completely so the corpus can answer "what's open across all my pages from this week" without missing implicit work.

## Inputs and outputs

**Input:** Page at `phase=extracted` or later with `route_plan` containing `action_decision`. Reads `transcribe.json`, `first-pass.json`.

**Output:**
- `pages/{page-id}/actions.json`
- No phase advance (`notella-run` files the page later).

## How a run executes

### Step 1 — Read configuration & artifacts

```
manifest.yaml → model_defaults.actions
state get-page-artifact {page-id, artifact: transcribe}
state get-page-artifact {page-id, artifact: first-pass}
state get-page-artifact {page-id, artifact: classify}
```

Verify `first-pass.json` exists and `route_plan` includes `action_decision`. Skip cleanly if not.

### Step 2 — Acquire the page lock

### Step 3 — Build the prompt

Use the prompt in `actions-prompt.md` — the complete system and user prompt shipped with this plugin. It passes the transcript and the first-pass `action_intelligence` array as context (so this stage can be exhaustive without contradicting first-pass on the obvious ones), plus marginalia and emphasised spans:

```
## First-pass action_intelligence (for grounding)
{first-pass.json:action_intelligence as JSON}

## Transcript
{transcribe.json:cleanedTranscript}

## Marginalia (often carries actions)
{transcribe.json:marginalia[] formatted}
```

### Step 4 — Call the model

Runs on the model in `manifest.yaml` `model_defaults.actions` (currently `sonnet`, chosen by the 2026-11-08 eval: judgment over every page). When the orchestrator runs this stage it dispatches a subagent with that model; run directly, it uses the session model.

### Step 5 — Validate

```yaml
actions:
  - task: string                          # imperative sentence
    owner_candidates: [string]
    due_hint: string                      # optional
    dependencies: [string]
    blockers: [string]
    expected_outcome: string              # optional
    confidence: 0.0-1.0
total_actions: int
high_confidence_count: int
page_id, model, generated_at, schema_version   # model = your exact model ID; schema_version "0.1.0"
```

Sanity:
- `total_actions == len(actions)`
- `high_confidence_count == count(actions where confidence >= 0.7)`
- Every action's `task` starts with a verb

### Step 6 — Reconcile with first-pass

Mark actions that overlap with `first-pass.json:action_intelligence` so consumers don't double-count. Add a `source` field per action: `"first-pass"` (already there) or `"actions-extension"` (newly found by this stage).

Actions carried over from first-pass keep their owners and confidence; the 0.69 limit on implied actions applies only to new ones. Leave out `due_hint` when the page gives no timing.

### Step 7 — Write & release lock

```
state log-page-artifact {page-id, artifact: actions, payload}
state release-page-lock {page-id, actor: notella-extract}
```

## Idempotency

Standard.

## Failure modes

| Failure                                                | Behavior |
| ------------------------------------------------------ | -------- |
| Page contains 30+ actions (every line is a task)       | Expected for action-list document type; no special handling. |
| Owner candidates are ambiguous ("someone should...")   | Empty owner_candidates array; record in expected_outcome that ownership is unassigned. |
| Implicit actions only ("the database is too slow")     | Convert to explicit imperative ("Investigate database performance"); confidence ≤ 0.6 since it's implied. |

## What this stage does NOT do

- Does not modify first-pass.json — actions extension is additive, recorded separately.
- Does not assign owners autonomously — only proposes candidates.
- Does not produce a TODO list — `notella-brief` gathers actions across pages for that.

## Examples

### "Extract actions from page 2026-05-02-x7k2"

```json
{
  "actions": [
    {
      "task": "Confirm Alice's bandwidth for Project Sunshine in Q2",
      "owner_candidates": ["David"],
      "due_hint": "before Q2 starts",
      "dependencies": [],
      "blockers": [],
      "expected_outcome": "Clear yes/no on Alice having Q2 capacity",
      "confidence": 0.85,
      "source": "first-pass"
    },
    {
      "task": "Document workstream-3 in detail",
      "owner_candidates": [],
      "dependencies": ["Identify workstream-3 owner"],
      "blockers": [],
      "expected_outcome": "Workstream-3 has a written brief",
      "confidence": 0.55,
      "source": "actions-extension"
    }
  ],
  "total_actions": 2,
  "high_confidence_count": 1
}
```
