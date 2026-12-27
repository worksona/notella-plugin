---
name: notella-read
description: "Turn photos of notebook pages into read pages. Imports photos from a folder without doubling up, holds back duplicates, creates the page, checks image quality and which way up it is, classifies it, transcribes the handwriting and pulls out metadata (date, tags, projects, people, themes). Use whenever the user says 'drain the inbox', 'process my new photos', 'import photos from a folder', 'do I already have these pages', 'transcribe page X', 'classify page X', 'extract metadata for page X', 'is this page upside down', 'fix the orientation of page X', 'which pages are blurry', 'find duplicate pages', 'held imports' or 'release a held photo'. Runs before a page is drawn, composed and extracted."
---

# notella-read — from photo to read page

Everything later reads what this skill writes. Its two costly mistakes are creating a page twice and transcribing a page that is not upright. The rules below exist to stop both.

Read `$CLAUDE_PLUGIN_ROOT/shared/state.md` first. `state <operation>` below and in the stage files means an operation described there. `images <subcommand>` means:

```bash
python3 "$CLAUDE_PLUGIN_ROOT/scripts/notella_images.py" <subcommand>     # with NL_DIR set
```

## Stages, in order

| Stage | Follow | Needs | Writes | Model key in `manifest.yaml` |
|---|---|---|---|---|
| import | `references/import.md` | a folder of photos | copies in `inbox/`, `longitudinal/imports.ndjson` | none |
| intake | `references/intake.md` | photos in `inbox/` | the page folder, `quality.json`, `entries/`; page starts at `read` and stays there through these stages; duplicates go to `inbox/_held/` | `intake_page_metadata` |
| classify | `references/classify.md` | the page folder | `classify.json` | `classify` |
| orientation check | `references/orientation.md` | a classified page that the gate cannot decide | `orientation` in `classify.json` | `orientation_check` |
| transcribe | `references/transcribe.md` | a classified page that passes the gate | `transcribe.json` | `transcribe` |
| metadata | `references/metadata.md` | `transcribe.json` | `metadata.json` | `metadata` |

## Which stages to run

- **Asked for one stage** (by the user or by `notella-run`): run only that one, plus the orientation gate before any transcription.
- **"Drain the inbox" or "process my photos":** intake through metadata. Import runs only when the user names a folder.
- **A question about images** (blurry, upside down, duplicates) or a repair: `references/orientation.md`, and nothing else unless asked.
- **Several pages:** finish each stage for all of them before starting the next.

## Rules for every stage

1. **Hold duplicates before creating any page, and again before each one.** `images hold` compares the inbox with the pages that exist now. Running it again before each page is what catches two copies of one photo dropped together. If it cannot run, create nothing and say so.
2. **Never transcribe a page that is not known to be upright.** The gate in `references/orientation.md` decides. `--reprocess` does not get past it. `--ignore-orientation` does, only when a person has looked at the page and asked for it.
3. **One automatic turn per page.** If a page still does not look upright after it, stop and leave it for a person.
4. **`raw/` is never changed, and no photo is lost.** An inbox file goes only once its byte-identical copy is in `raw/`. Held files and source folders are never deleted.
5. **One prompt per stage.** Do not merge the model steps. That is a separate experiment.
6. **Skip what is done.** If the stage's file exists, skip the page unless `--reprocess` was given. Reprocessing overwrites the file, logs a `correction` and never moves the phase back.
7. **Locks.** Take the page lock for each stage. `images scan`, `fix` and `mark-duplicate` take it themselves, so release yours first and take it again after.
8. **Actor name:** `notella-read` for locks, events and logs, for every stage. The image tool signs its own work `notella-images`.
9. **Report per page:** done, skipped, held, blocked or error, with the reason, and your exact model ID.

## Logging the model use

Dispatched as a subagent: log nothing, whoever dispatched you does. Run directly: run `python3 "$CLAUDE_PLUGIN_ROOT/scripts/notella_usage.py" now` before each stage and log when it ends, as in `shared/state.md` → *Logging model calls*, with `--actor notella-read` and `--task` one of `import`, `intake-page-metadata`, `classify`, `orientation-check`, `transcribe`, `metadata`.

## Reference files

| File | What it is |
|---|---|
| `references/import.md`, `intake.md`, `classify.md`, `orientation.md`, `transcribe.md`, `metadata.md` | The steps for each stage |
| `references/corner-prompt.md` | The date and page-number prompt, unchanged |
| `references/exif-extraction.md`, `heic-conversion.md`, `page-id-derivation.md` | Capture time, decoding, page ids |
| `references/classify-prompt.md`, `route-plan-vocab.md` | The classify prompt and the route plan names |
| `references/transcribe-prompt.md`, `marginalia-rules.md`, `emphasis-rules.md` | The transcription prompt and its two rule files |
| `references/metadata-prompt.md`, `canonical-attribution.md`, `date-rules.md` | The metadata prompt, project and people matching, dates |
| `references/quality-thresholds.md`, `image-analysis.md` | How quality, duplicates and orientation are measured |

The prompt and rule files are exact copies, so they still use the old skill names. Where one names a step in "the SKILL.md", it means the stage file. **Where one disagrees with a stage file, the stage file wins.** Ignore any model named in a prompt file: `manifest.yaml` decides.
