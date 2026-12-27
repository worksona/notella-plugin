---
name: notella-drawings
description: "Interpret what is drawn on a notella page. Two stages: diagram (nodes, edges, layout, purpose, actionability → `diagram.json`) and sketch (freeform drawings: subject, intent, mood → `sketch.json`). Use whenever the user says 'analyze the diagram on page X', 'extract the flowchart', 'what does this flowchart mean', 'parse the mind-map', 'what's drawn on page X', 'analyze the sketch' or 'interpret this drawing'. Runs after a page is transcribed and before composition, on pages whose route plan asks for it. Value tables are not extracted."
---

# notella-drawings — what is drawn on a page

A diagram's meaning is in its connections: flowcharts, mind-maps, networks, swim-lanes. A sketch's meaning is in what it depicts and how it was drawn: a face, a scene, a mock-up. Browse, composition, extract, models and Pulse read the results.

Read `$CLAUDE_PLUGIN_ROOT/shared/state.md` first. `state <operation>` below means an operation described there.

## Stages, in order

| Stage | Prompt | Writes | `route_plan` name | Threshold in `manifest.yaml` `skip_rules` | Keys in `model_defaults` and `skill_toggles` |
|---|---|---|---|---|---|
| diagram | `references/diagram-prompt.md` | `diagram.json` | `diagram_interpretation` | `content_mix.diagram` at least `diagram.min_content_mix_diagram` (15 if unset) | `diagram` |
| sketch, best-effort | `references/sketch-prompt.md` | `sketch.json` | `sketch_interpretation` | `content_mix.diagram` + `content_mix.symbolic` at least `sketch.min_content_mix_diagram_plus_symbolic` (10 if unset) | `sketch` |

Count a missing `content_mix` value as 0. No stage changes the page's phase.

**Best-effort** means sketch never holds a page up. If it fails, write nothing, report it and carry on: extract does not wait for `sketch.json`, and with no file there a later run can try again. A sketch failure never undoes or blocks the diagram.

**No tables.** Table extraction was dropped on 2026-12-26. Never write `table.json`, not even as a stub, whatever `route_plan` says. Never delete or change one that already exists: the app and extract still read it.

## Which stages to run

- **Asked for one stage** (by the user or by `notella-run`): only that one.
- **Asked for the drawings on a page:** diagram, then sketch, each decided on its own by the table below. Look at the page image once, but answer each prompt separately. Do not merge the two.

If `classify.json`, `transcribe.json` or `derived/page.jpg` is missing, change nothing and report `blocked`, with what is missing. Otherwise take the first row that matches, for each stage:

| Case | Do |
|---|---|
| The stage's file exists, no `--reprocess` | Skip |
| `route_plan` does not ask for the stage | Skip. Write nothing. |
| The stage is switched off, or the page is below its threshold | If the file already exists, leave it and skip. Otherwise write the stub, without calling a model. |
| Anything else | Run the steps below |

The user naming one page and asking what is drawn on it overrides the route plan and the threshold, but not a missing file.

**Stubs** always carry their empty lists, because the app and later stages expect them:

```json
{ "schema_version": "0.1.0", "diagram_count": 0, "nodes": [], "edges": [],
  "layout_semantics": "<one line saying why it was skipped>", "utility_statement": "",
  "actionability_score": 0, "ambiguities": [],
  "stub": true, "page_id": "<page-id>", "model": null, "generated_at": "<ISO time>" }
```

```json
{ "schema_version": "0.1.0", "sketch_count": 0, "sketches": [],
  "ambiguities": ["<one line saying why it was skipped>"],
  "stub": true, "page_id": "<page-id>", "model": null, "generated_at": "<ISO time>" }
```

## Steps, for each stage

1. **Lock the page:** `state acquire-page-lock`, actor `notella-drawings`. A stub needs only this step, then steps 6 and 7. One lock can cover both stages of a page. In a batch, lock one page at a time. If you studied the images before locking, check again under the lock that the file is still not there.
2. **Build the prompt** from the stage's prompt file, with the transcript text and `derived/page.jpg`.
   - Diagram: choose roles and relations by `node-role-rules.md` and `edge-relation-rules.md`.
   - Sketch: decide what counts by `sketch-vs-diagram.md` and read the mood by `affective-signal-rules.md`. Composition runs later, so `{{zones_status}}` is "not yet available" and `adjacent_to_zone` is null, unless `composition.json` already exists.
3. **Call the model** named by `manifest.yaml` `model_defaults`. Dispatched, you already are that model; run directly, it is the session's model.
4. **Clean up** as the prompt file's "Post-processing" section says.
5. **Check the shape:** the fields in the prompt file's "Expected response shape", plus `page_id`, `model` (your exact model ID), `generated_at` and `schema_version: "0.1.0"`. If a field is missing, retry once, then report `error` and write nothing.
6. **Write it:** `state log-page-artifact {page-id, artifact: diagram | sketch}`. With `--reprocess`, overwrite and log a `correction`.
7. **Release the lock**, also after an error.

Report per page **and stage**: done, stub, skipped, blocked or error, with node and edge or sketch counts, and your exact model ID.

## When the page is not what the route plan said

| Case | Do |
|---|---|
| Nothing of that kind on the page | Count 0 and empty lists. Say why in `utility_statement` (diagram) or `ambiguities` (sketch). This is a correct result, without `stub`. |
| One drawing could be either | Prefer diagram. Sketch leaves it out and names it in its `ambiguities`. |
| Diagram leaves a freeform drawing out, but the page is not routed to sketch | Name the drawing in the diagram's `ambiguities` and in your report. Do not run sketch. The same goes the other way round. |
| Only a table of values | Neither. The transcript already holds the words. |
| The diagram runs off the page | Capture what is visible and add "diagram appears truncated at <edge>" to `ambiguities` |
| A label cannot be read | `[label uncertain: best guess]`, and list it in `ambiguities` |

## Logging the model use

Dispatched as a subagent: log nothing, whoever dispatched you does. Run directly: run `python3 "$CLAUDE_PLUGIN_ROOT/scripts/notella_usage.py" now` before each stage and log when it ends, as in `shared/state.md` → *Logging model calls*, with `--actor notella-drawings` and `--task diagram` or `--task sketch`. Stubs call no model, so there is nothing to log.

## Reference files

Ignore what a prompt file says about where the model is set (`manifest.yaml` decides), and anything it says about table extraction, which was dropped.
