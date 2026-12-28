# Two-pass reading for old pages (experiment, 2026-12-27)

One upright check (Haiku), one photo pass (Sonnet), one text pass (Sonnet) in place of the nine
per-page stages. Writes the same artifact files except composition.json. Not a live skill.

    python3 two_pass.py --src ~/Documents/notella --out <copy> --pages ids.json --max-usd 2
    python3 compare.py --src ~/Documents/notella --reference <facility>/evals/2026-11-08/transcription/fable <copy>

20 pages: 16 from evals/transcription/cases.json (with Fable 5.1 transcripts) plus 4 from February 2026.

| | Existing | Two-pass, low effort | Two-pass, medium effort |
|---|---|---|---|
| Words vs Fable (16 pages) | .803 | .824 | .824 |
| Names and numbers vs Fable | .956 | .968 | .970 |
| Dates same as existing | | 20/20 | 20/20 |
| Pages with a diagram | 14 | 10 | 10 |
| Diagram nodes | 146 | 98 | 89 |
| Actions | 62 | 39 | 38 |
| List price per page, API | | $0.042 | $0.050 |

The text pass on Haiku costs $0.001 a page instead of $0.017, but it scored this week's written goals as
weak implied actions and added a project that is not on the page. Sonnet at low effort is the choice.

Limits: Fable is a strong model's reading, not a human's. The prompt was changed once (known names added)
after seeing page 2026-02-09-vr1w. All pages are Dec 2025 - Apr 2026; no 2024 page was tried. A page's
year comes from its stamp, else from meta.yaml. There is no intake step for new photos and no Batch API backend yet.

## Old photos (2026-12-27)

`stage.py` copied 20 random photos from Documents/NOM/notes (16 from 2024, 4 from 2025, seed 7).
20 of 20 finished in 60 s, no retries, $0.046 a page in Claude Code, $0.038 at API list price.
17 dates read, all in the month of their folder; 3 pages from Feb-Apr 2024 had no readable date (two have no
stamp, one is cut by a punch hole). All 20 red stamps were read and all name the folder's month.
Eight pages were read against their photos by Claude, not by a person. Faults seen: headings such as "Red sticky note 1" that are not
on the page; one arrow set drawn from the first word instead of a shared bar; one doubtful column heading.
None of the 20 photos needed turning, so old upside-down photos are still untested.

## Importing a month (`import_old.py`)

```bash
python3 import_old.py --photos ~/Documents/NOM/notes/2024/02-24 --facility ~/Documents/notella-import-test --work <folder> --max-usd 4
```

Bypasses `inbox/`, skips photos notella has, files the pages without owing daily briefs, and can be run again safely.
`--dry-run` only sorts the photos. The real notella needs `--real`. Tests: `python3 test_import.py`.

Dates: a stamp counts only if it is in the folder's month and fits the order of the red page numbers. Other pages get the
earliest possible date, with the range in `meta.yaml` under `date_inferred`, and no date in `metadata.json`.

February 2024, into a copy (2026-12-27): 47 of 47 pages, $2.21 at list price, about 2 minutes. 12 dates from stamps, 35 by
position (ranges of 1 to 4 days). A second run added nothing; `notella_run.py validate` found no new problems.
Old to-dos stay on their page (First-Pass tab, and `old_actions` in `actions.json`) and out of the open lists;
`--open-todos` lists them as open. Composition is a stub.

### March 2024 (2026-12-27, real notella)

75 pages, $3.66; 5 of the 80 photos were already there. 53 dates from stamps, 15 exact from page numbers, 7 with a range.
Punch holes sit on the date in this month. Rules added for it: pages whose red number minus circled number is equal share
a day, and dates that break the page order do not count. `--read-only` reads and dates without importing: look at
`<work>/plan.json` first. `--dates FILE` takes dates a person read off the photos, as `{"photo.jpg": "YYYY-MM-DD"}`.

### April 2024 to November 2025 (2026-12-27, real notella)

1,775 pages in 20 months, $86.67, none failed; read in parallel in about 20 minutes, imported in about 11. 56 pages have a date
range instead of a day. Rehearsed on a copy first. Rules added: day-first stamps (`05/04/24`), a slip in the year, pages
found in the wrong month's folder (stamp and red number agree), and a day's pages follow the circled numbers when each page
has its own. `--keep PHOTO` lets in a page wrongly taken for a near copy (red sticky notes look alike to the hash).
Circled numbers also settle doubtful dates: a page circled 7 belongs to the day that has 1 to 6.
Three rescans got past the near-copy check because the second scan was tilted or shifted: 2025-02-25-xhu3, 2025-02-26-hk7s and
2024-04-05-4znv. Comparing the words of the transcripts found them; that check is not in the importer yet.
The three were moved to `~/Documents/notella-removed-2026-12-27`. Running those months again would bring them back.
