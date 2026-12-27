# Orientation, image quality and duplicate pages

## The gate

Run it before every transcription. Read `quality.json` and `orientation` in `classify.json`. If `quality.json` is missing, or older than `classify.json` or `derived/page.jpg`, run `images scan --pages {id} --force` first.

Take the first row that fits:

| Page | Gate |
|---|---|
| Status `ok` with source `review-cleared` | **Pass.** A person said it is upright. |
| `classify.json` says not upright, confidence 0.4 or more | **Block** |
| Status `ok` | **Pass** |
| Status `suspected` with a `suggested` turn | **Block** |
| Status `fixed`, and classify saw the turned image and says upright at 0.7 or more | **Pass** |
| Anything else: `unknown`, `suspected` with no suggestion, `fixed` but not confirmed, or no `quality.json` | **Orientation check**, below |

`fixed` only means the page was turned once, not that it was turned the right way. That is why classify's answer counts too.

An `orientation` written as plain text (`"upright"`, `"rotated_180"`) is from an older classifier that was often wrong. Treat it as no answer.

**Blocked** means: no model call, no `transcribe.json`, one `pipeline.ndjson` line with `artifact: transcribe, status: blocked, reason: orientation`, and the page, its suggested turn and the sources in your report. There are two ways out, both a person's decision:

- **Turn it:** `images fix`, then "Classify again" below, then the gate.
- **Say it is upright:** `notella-run` records a `wrong` image verdict, then `images scan --pages {id} --force`.

**Which turn to suggest.** A suggestion from the red stamp, or from classify on a page never turned, can be used as it is. Classify and the check describe the image as it is now, but `fix` counts from `raw/`. On a page with no `orientation_fix` they are the same. On a page turned before, add the two turns: 180 now on top of an earlier 180 is 0, so suggest `--reset`. If either has a flip, do not work it out: say what you see and let the person choose.

**Classify again** means `classify.md` steps 2 to 4, 6 and 8 on the current image, replacing `classify.json`. Log a `correction` event (`correction_type: reprocess`, `evidence.artifact: classify`) and the `orientation-correction` line from `classify.md`. The phase does not change. Without it the old answer, about the old image, keeps the page blocked. Ignore the scan's suggestion between the fix and this step: it still comes from the old answer.

## Orientation check

For pages the gate cannot decide. One look, on the `orientation_check` model.

1. Look at `derived/page.jpg`. On an upright page the date stamp is top right, the small red series stamp is bottom right, the page is landscape, and the writing reads left to right and top to bottom, not mirrored.
2. Write `{rotate, flip, confidence, evidence, checked_by, checked_at}` to `orientation` in `classify.json`. Leave the rest of the file alone. Use 0.85 or more only when two signs agree.
3. Then:
   - upright at 0.7 or more → passes, whatever the scan says;
   - not upright at 0.7 or more, and never turned before → `images fix`, then "Classify again" above, then the gate again;
   - anything else → blocked.
4. `images scan --pages {id} --force`.

One check per page per run. If the gate would send it here again, block it.

## Scan

`images scan` measures pages whose `quality.json` is missing or out of date. It calls no model and takes about 10 seconds for 400 pages. It prints counts by grade and orientation, and every suspected page. For "which pages are blurry", show the `poor` ones first with their warnings and suggest taking the photo again.

## Fix

- `images fix --page ID --rotate R --flip F`. Degrees are clockwise, the flip comes after the turn, and both count from `raw/`, not from the current image. `--reset` undoes it. Check with `--dry-run` first.
- **Many pages:** `images fix --all-suggested --dry-run`, show the list and how many are already transcribed, and go on only on a yes. Each of those has to be read again.
- **After fixing a page that was already transcribed,** redo it with `--reprocess`: classify, transcribe and metadata here, then drawings, composition, extract and that day's brief. Say what it involves and let the user decide.

## Duplicate pages

`images mark-duplicate --page COPY --of ORIGINAL` records it, and the briefs and themes then skip the copy. It deletes nothing. It refuses pages that do not look alike; look at both before using `--force`. `images audit` lists pairs that are not marked yet.
