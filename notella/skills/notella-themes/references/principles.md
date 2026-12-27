# Stage: principles — the rules David writes for himself

Writes `longitudinal/principles.json`, `principles.md` and `principles-context.md`.

Options: `--dry-run` (step 2 only, prints the stats and the top 40), `--today` (prints the three for today), `--context` (prints the context file).

For `--today`: pinned first, then active, contested or confirmed principles, sorted by `times_asserted` (highest first) and id. Take three in a row starting at `(days since 1970-01-01 × 3) mod n`.

## Steps

### 1. Read

The previous `principles.json`, `principle` verdicts, and open commitments (`proposed`, `owner_confirmed`, `in_progress`, without a `done`, `drop` or `wrong` verdict). Then: `until` = the newest page date, `dormant_cutoff` = 90 days before it, `tension_since` = 60 days before it.

**Check the previous record against the present transcripts.** For every page re-read since (`shared/state.md`), look for each quote again:

- A quote no longer on its page is removed, and a page that no longer says it stops counting as an assertion.
- A principle with no assertion left is dropped and named in `notes`. If a person confirmed or pinned it, keep it with empty evidence, `status: dormant`, and a note that its pages no longer say it.
- A retired principle keeps its old counts, without the lost quotes.

### 2. Candidates

```bash
python3 "$CLAUDE_PLUGIN_ROOT/skills/notella-themes/scripts/extract_candidates.py" --nl-dir "$NL_DIR" --out "$TMPDIR/principles-candidates.json"
```

What it does is in `candidate-extraction.md`.

Shortlist every cluster with two or more pages, or `statement_like`, or intensity 3, or a star or double underline, or from a weekly or themes. Add the title and the first 300 characters of the summary of its pages.

### 3. Write the principles

Follow `principles-prompt.md`. You are the model. Search the transcripts for the same idea in other words: a principle is often marked once and repeated in plain text. Never propose a retired one again (statement or paraphrase with a word overlap of 0.6 or more).

### 4. Compute

From all assertion pages, not only the eight shown:

| Field | Rule |
|---|---|
| `times_asserted`, `first_seen`, `last_asserted` | count, earliest and latest page |
| `status` | `retired` if the latest verdict is `wrong` or `drop`; else `dormant` if last asserted before `dormant_cutoff`; else `contested` if not asserted since `tension_since` and tensions cite three or more pages; else `active` |
| `confirmed` | a `done` verdict and no later `wrong`. A note `rename: <text>` replaces the statement; the old one becomes a paraphrase. |
| `pinned` | a `pin` verdict and no later `wrong` |

Retired principles stay in the file.

### 5. Validate

With code: evidence pages exist, count, and are at most eight; every quote is at most 15 words and is found on its page (ignore case, spacing and markdown); tension pages are dated `tension_since` or later; every commitment id is open and its text matches; ids are unique; `domain` is `product`, `company`, `personal` or `method`.

A commitment that fails is dropped from the principle. Anything else means a retry.

### 6. Render and write

Render both files with `principles-md-template.md`; the context file has at most 25 lines and leaves out dormant and retired principles. `count` in the event includes retired ones. The JSON has `schema_version: "0.1.0"`, `generated_at`, `corpus {pages, since, until}`, `rules {dormant_days, tension_days, dormant_cutoff, tension_since}`, `prepass` (the script's stats), `principles` and `notes`. Each principle has `id, statement, paraphrases, domain, first_seen, last_asserted, times_asserted, evidence_pages, evidence_quotes, status, confirmed, pinned, tensions, implied_actions`.

`state log-longitudinal {kind: principles, json, md, context_md}`. The event id is `principles.refreshed-{date}-{first 6 of sha256("{generated_at}|{count}|{active}")}`, with evidence `{count, active, path}`.

This stage never invents a principle from tone, and never records verdicts.
