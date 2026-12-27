---
name: notella-extract
description: "Work out what a notella page means and what it asks for. Two stages: first-pass (summary, entities, clusters, diagram meaning, main actions, tags, follow-up questions → `first-pass.json`) and actions (every task, commitment and deferred decision with owner, due hint, blockers and confidence → `actions.json`). Use whenever the user says 'analyze page X', 'first-pass on page X', 'what does this page mean', 'extract actions from page X', 'what are the tasks on page X', 'pull out commitments' or 'find action items'. Runs after a page is read, composed and drawn."
---

# notella-extract — what the page means

Turns what is on a page into meaning and work. Daily briefs, themes, models, the decisions timeline and the commitments ledger all read its two files.

Read `$CLAUDE_PLUGIN_ROOT/shared/state.md` first. `state <operation>` below and in the stage files means an operation described there.

## Stages, in order

| Stage | Follow | Needs | Writes | Model key in `manifest.yaml` |
|---|---|---|---|---|
| first-pass | `references/first-pass.md` | page at `read`, every required file present | `first-pass.json`; page moves to `extracted` | `first_pass` |
| actions | `references/actions.md` | page at `extracted` or later, `route_plan` has `action_decision` | `actions.json`; no phase change | `actions` |

## Which stages to run

- **Asked for one stage** (by the user or by `notella-run`): run only that one. "Extract the actions" on a page with no `first-pass.json` means first-pass, then actions.
- **Asked for the whole page:** run first-pass. Then run actions only if `route_plan` has `action_decision` **and** first-pass found at least two actions. With fewer, first-pass already has them.
- **Several pages:** finish first-pass for all of them before starting actions.

## Rules for both stages

1. **Never start first-pass with a file missing.** `transcribe.json`, `composition.json` and `metadata.json` are always required, and `diagram.json` when `route_plan` asks for `diagram_interpretation` (it can be a list or true/false values: see `shared/state.md`). `sketch.json` and `table.json` are never required, whatever `route_plan` says; use them if they are there. An empty stub counts as present. If one is missing, change nothing and report the page as blocked, with the list.
2. **One prompt per stage.** Do not merge the two model steps. That is a separate experiment.
3. **Skip what is done.** If the stage's file exists, skip the page unless `--reprocess` was given. Reprocessing overwrites the file and logs a `correction`.
4. **Watch for reworded actions.** A commitment's id comes from its wording, so reprocessing a page can orphan verdicts already recorded on it. Say so before reprocessing pages that have verdicts in `longitudinal/verdicts.ndjson`.
5. **Actor name:** `notella-extract` for locks, events and logs, for both stages.
6. **Report per page:** done, skipped, blocked or error, and your exact model ID.

## Logging the model use

Dispatched as a subagent: log nothing, whoever dispatched you does. Run directly: run `python3 "$CLAUDE_PLUGIN_ROOT/scripts/notella_usage.py" now` before each stage and log when it ends, as in `shared/state.md` → *Logging model calls*, with `--actor notella-extract` and `--task first-pass` or `--task actions`.

## Reference files

| File | What it is |
|---|---|
| `references/first-pass.md` | Steps, checks and output shape for first-pass |
| `references/first-pass-prompt.md` | The first-pass prompt |
| `references/sanity-check-rules.md` | Invention or fair inference: how first-pass output is checked |
| `references/actions.md` | Steps, checks and output shape for actions |
| `references/actions-prompt.md` | The actions prompt |
| `references/implicit-action-rules.md` | When a stated problem becomes an action |

Where a prompt or rule file says "the SKILL.md", it means the stage file. Ignore any model named in a prompt file: `manifest.yaml` decides.
