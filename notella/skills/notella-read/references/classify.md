# Stage: classify

Decide what kind of page it is, which later stages it needs, and which way up it is. One vision call per page, two if the page has to be turned.

1. **Check the page:** at `read`, with `derived/page.jpg`. Take the lock.
2. **Call the model** with `classify-prompt.md` and `derived/page.jpg`. Look at the image yourself; do not judge from the stamp position in `quality.json`.
3. **Validate.** `doc_type` is one of the eight listed, `content_mix` values are 0 to 100, `confidence` is 0 to 1, `orientation` has `rotate`, `flip`, `confidence` and `evidence`. On invalid JSON, ask once more; then report an error and write nothing. If only the `orientation` block is invalid, drop it and carry on: the gate will send the page to an orientation check.
4. **Write `route_plan` as a list**, never as true/false values. Add `transcription`, `composition` and `tagging` if missing. Keep the other names the model gave, if they are in `route-plan-vocab.md` (the manifest may not list them).
5. **Turn the page if it needs it** (below), at most once.
6. **Write** `classify.json` with `state log-page-artifact`. Copy `content_mix` and `confidence` into `meta.yaml` with `state update-page-meta`.
7. **Log** a `page.classified` event; the phase stays `read`. Evidence: `doc_type`, `confidence`, `route_plan`, `content_mix`, `orientation`, `orientation_fixed`.
8. **Release the lock and scan again:** `images scan --pages {id} --force`. The gate reads the result, so do not skip this.

If `confidence` is under 0.60, use the model's `fallback_strategy` and add a note to `errors`.

## Turning the page

"Suggested" is `orientation.suggested` in the page's `quality.json`.

| Classify says | Do |
|---|---|
| Upright | Nothing. If the scan disagrees, the gate holds the page. |
| Not upright, confidence 0.7 or more | Turn it |
| Not upright, 0.4 or more, and it equals "suggested" | Turn it |
| Not upright, 0.4 to 0.7, "suggested" differs or is null | Do not turn it. Add to `errors`: `"orientation suspected (rotate R, flip F, confidence C): <evidence>"` |
| Not upright, under 0.4 | Nothing; the gate decides |

Never turn a page that already has `orientation_fix` in `meta.yaml`. The tool's turn counts from `raw/`, while the model saw the turned image, so the two do not add up. Add the `errors` note and leave it.

To turn it, release the lock and run `images fix --page {id} --rotate R --flip F` with exactly what the model gave. Take the lock again and repeat steps 2 to 4 on the new image. Write that second answer. If it is still not upright, add the `errors` note; the gate will hold the page.

If `fix` fails, write the first answer, add a note and carry on. The gate will hold the page.

After a turn, if `page_date_stamp` is null, the corners were read on a page that was not upright. Read them again (`intake.md`, step A3; model key `intake_page_metadata`, or your own model if you cannot switch) and update `page_date_stamp`, `page_date_year`, `page_number_daily`, `page_number_series` and `source_capture_time`. The page keeps its id and its entry.

Log a turn to `pipeline.ndjson`: `action: orientation-correction`, `rotate`, `flip`, `confidence`, `reclassified: true`.
