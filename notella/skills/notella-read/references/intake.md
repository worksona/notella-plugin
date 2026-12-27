# Stage: intake

Turn each inbox photo into a page at `phase: read`. Pages are created one at a time.

## Settings

From `manifest.yaml` → `intake`. The section may be missing, so use these defaults: `entry_grouping_window_minutes` 15, `thumbnail_max_dim_px` 800, thumbnails on, originals kept.

## A. Prepare the batch

1. **Hold duplicates:** `images hold`. Exact copies of a page, and near copies (re-encoded, resized, turned, mirrored), move to `inbox/_held/`. Files a person released stay. If the command fails, stop here and create nothing.
2. **List** the `jpg, jpeg, heic, heif, png` files directly in `inbox/`. Leave anything else, PDFs included, where it is and report it: it cannot be checked for duplicates.
3. For each file:
   - **Capture time:** `exif-extraction.md`. EXIF, then `mdls`, then the file's modified time. `mdls` gives the date the file was copied when the photo has no camera date, so ignore its answer when it is within a minute of the file's own creation time (`stat -f %B`).
   - **Decode to a temp folder** as in "Decoding" below.
   - **Read the corners:** one call with `corner-prompt.md` on the decoded image. If it fails or a field cannot be read, use null and carry on.
   - **Page upside down or sideways?** Then the stamp is in another corner. When the writing is not upright, turn a temporary copy (`sips -r 180`, or 90 or 270), and read the corners from that. Do this before giving up on a date: a page without one is filed under the wrong day. Do not turn the page itself.
   - **Check the odd one out:** when a stamp does not fit its neighbours in the batch (one page dated a day before a run of others, or a page number twice on one day), look at that corner again, enlarged.
   - **Date:** with a stamp, `{year}-{MM}-{DD}T00:00:00Z`, year from the capture time, or the previous year when the stamp falls more than 14 days after the capture date. This replaces the capture time, **including in `meta.yaml`**: the app dates pages by it. Without a stamp, use the capture time as read.
4. **Sort** by date, then capture or modified time, then filename.
5. **Group into entries.** Use the date from step 3 for stamped files, so pages stamped with the same day go together. Start a new entry when the gap to the previous file is over the window. A file with neither a stamp nor a capture time gets its own entry. The entry id is in `page-id-derivation.md`; its capture time is the date from step 3.

## B. Create each page

In sorted order, for each file:

1. **Hold again:** `images hold`. If this file moved, it is a copy of a page created moments ago. Count it as held and go to the next.
2. **Page id:** `page-id-derivation.md`, from the date and the bytes of the inbox file. If `pages/{id}/` exists:
   - it was left unfinished by an earlier run (same bytes in `raw/`, no `page.intake` event): finish it;
   - otherwise use the five-character id. The hold has already dealt with real duplicates, so what is left is a clash or a copy a person released. For a released copy, the user asked for a second page: create it and say so.
3. **Take the page lock.** If it is held, skip the file and report it.
4. **Write the files:** `raw/page.{ext}` as a byte-for-byte copy, then `derived/page.jpg` and `derived/thumb.jpg`.
5. **Write `meta.yaml`** (shape below), then the entry file, adding this page to its `page_order`. Every entry gets a file, even with one page.
6. **Log the event** `page.intake` with `state log-event`. Evidence: `source_filename`, `source_capture_time`, `size_bytes`, `width_px`, `height_px`, `decoded_to_jpg` (false only when a JPEG was copied as is), `thumb_dim_px`.
7. **Check the copy, then clear the inbox file:** remove it only if its sha256 equals that of `raw/page.{ext}`. If anything failed, leave it.
8. **Release the lock**, then `images scan --pages {id}`. If the grade is `poor`, add to `errors`: `"low image quality (poor: <warnings>) — consider re-photographing"`. If the scan fails, report it and go on to the next file: transcription will wait until a scan succeeds. Write nothing about orientation here; classify deals with it.

## C. Finish

- `state finalize-batch {actor, kind: page.intake, count, max_timestamp}`. `count` is the pages created; `inbox.drained` is not counted.
- One `inbox.drained` event with `page_id: null`. Evidence: `files_seen`, `pages_created`, `files_held_exact`, `files_held_near`, `files_left` (with reasons), `pages_poor_quality`, `entries_created`, `errors`. Id: `inbox.drained-{date}-{first 6 hex of sha256(timestamp)}`.

With an empty inbox, or nothing left after the hold, create no page and no `page.intake` event. Still write `inbox.drained` if files were held.

## Decoding

```bash
sips -s format bmp SOURCE --out "$tmp/full.bmp"                                  # applies the camera's orientation
sips -s format jpeg -s formatOptions 92 "$tmp/full.bmp" --out derived/page.jpg
sips -s format jpeg -s formatOptions 85 -Z 800 derived/page.jpg --out derived/thumb.jpg
```

A JPEG with no orientation tag, or tag 1, may be copied as is. Never copy one with another tag: the models would see it sideways. More in `heic-conversion.md`, whose size cap and colour steps apply only if ImageMagick is installed.

## `meta.yaml`

```yaml
schema_version: "0.1.0"
id: 2026-05-02-x7k2
entry_id: ent_2026-05-02-aab1
phase: read
phase_history:
  read: 2026-05-02T09:14:22Z
source_filename: IMG_4421.HEIC
source_capture_time: 2026-05-02T00:00:00Z   # the stamp's date if there is a stamp; else the photo's capture time; null only if neither exists
ingested_at: 2026-05-02T09:14:22Z
page_date_stamp: "05-02"          # as written, MM-DD; null if not read
page_date_year: 2026              # null without a stamp
page_number_daily: 3              # top right; null if not read
page_number_series: 47            # bottom right; null if not read
content_mix: null
confidence: null
tags: []
project_attributions: []
person_attributions: []
links_to: []
errors: []
```

## Entry file

```yaml
schema_version: "0.1.0"
id: ent_2026-05-02-aab1
created_at: 2026-05-02T09:14:22Z
page_order:
  - 2026-05-02-x7k2
title: null
summary: null
tags: []
project_attributions: []
```

## `--redecode {page-id}`

Rebuild `derived/` from `raw/`, touching no other file but `quality.json`. If `meta.yaml` has `orientation_fix`, run `images fix` with the same `rotate` and `flip`. If not, decode as above and scan with `--force`. Log one `pipeline.ndjson` line with `action: redecode`.

Intake never turns a page beyond the camera's own orientation tag. That is classify's job.
