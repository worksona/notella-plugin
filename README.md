# notella-plugin

Claude Code plugin marketplace for **notella** — handwritten note intelligence, local-first.

```
/plugin marketplace add worksona/notella-plugin
/plugin install notella@notella-plugin
```

Then `/notella-run setup` to create `~/notella/`, drop page photos in `~/notella/inbox/`, and run `/notella-run`. For unattended runs: `NL_DIR=~/notella claude -p "/notella-run --auto" --dangerously-skip-permissions`.

There are seven skills.

| Skill | Stages | What it does |
| --- | --- | --- |
| `notella-run` | run, review, setup | Works out what is due with a script, starts the others in order, logs what each call used, then asks for verdicts on what only a person can settle. `--auto` for scheduled runs |
| `notella-read` | import, intake, image scan, classify, transcribe, metadata | From photo to words: holds duplicates, turns pages the right way up, dates them, transcribes the handwriting with margin notes and emphasis, and adds title, tags, projects and people |
| `notella-drawings` | diagram, sketch | Nodes, edges and purpose of diagrams; subject, intent and mood of freeform drawings |
| `notella-composition` | composition | Page-level spatial map: zones, flow, hierarchy, connections |
| `notella-extract` | first-pass, actions | What a page means, and every action on it with owners, due hints and blockers |
| `notella-brief` | daily, weekly | The day and the week: decisions, open questions, priorities, themes, focus |
| `notella-themes` | themes, principles, models, monthly | The long view: what recurs, rises and fades, the rules and frameworks David works by, and the month in review |

Ask for one stage by name: `/notella-read classify <page>`, `/notella-brief weekly 2026-W18`, `/notella-themes principles`. The rules every skill follows when it writes are in `notella/shared/state.md`.

### Names before 0.6

| Before | Now |
| --- | --- |
| intake, classify, transcribe, metadata, images, import | `notella-read` |
| diagram, sketch | `notella-drawings` |
| first-pass, actions | `notella-extract` |
| daily-synthesis, weekly-synthesis | `notella-brief` |
| themes, principles, models, monthly-synthesis | `notella-themes` |
| orchestrator, review | `notella-run` |
| state | `shared/state.md`, a file the skills read |
| project-synthesis | dropped; a project is a filter in the app, and briefs already written stay on disk |
| table, kanban | dropped; tables already extracted stay readable, and you open Notella.app like any other app |

A page has three phases, `read → extracted → filed`, and all settings are in `manifest.yaml`. Facilities from before 0.6 had seven phases and a separate `cost-controls.yaml`; both still work, and "migrate the facility" converts them.

The facility defaults to `~/notella`; set `NL_DIR` to point the skills (and the desktop app) at another folder.

The plugin bundles four tools. `notella/scripts/notella_run.py` (Python ≥ 3.9 standard library) works out what is due and does the steps that need no model: `plan`, `validate`, `review`, `migrate`, `selftest` and more. `notella/scripts/notella_usage.py` (Python ≥ 3.9 standard library) logs what every model call really used, read from Claude Code's session files: `now`, `log`, `check`, `selftest`. `notella/scripts/notella_brief.py` orders a daily brief, parks its old open items and renders it: `arrange`, `render`, `selftest`. The fourth is `notella/scripts/notella_images.py` (Python ≥ 3.9 standard library + macOS `sips`, no other dependencies): `scan`, `fix`, `mark-duplicate`, `audit`, `inbox-check`, `stage`, `hold`, `release`, `selftest`. Skills call it as `python3 "$CLAUDE_PLUGIN_ROOT/scripts/notella_images.py"`; `--help` documents every subcommand.

This repo is the canonical source of the notella skills — edit them here, under `notella/skills/`. The app that displays their output is [worksona/notella-desktop](https://github.com/worksona/notella-desktop).

## Models

Each stage runs on the model named in the facility's `manifest.yaml` `model_defaults` (aliases `haiku`, `sonnet`, `opus`, `fable`). `notella-run` enforces it by dispatching every model stage to a Claude Code subagent with that model; usage is logged with `notella_usage.py`. Current routing — haiku: composition, metadata; sonnet: classify (incl. orientation) and the orientation check for pages without a red stamp, transcribe, diagram, sketch, first-pass, actions, daily brief; opus: weekly, themes, principles, monthly. It was chosen by the evals in `evals/` (results: `evals/RESULTS-2026-11-08.md`); re-run them when a model ships before changing a stage.
