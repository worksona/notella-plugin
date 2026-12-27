# Date rules

Cut unchanged from `notella-read` (metadata) Steps 5a and 6. "Step 5a" is the first part below, "Step 6" the second. Log errors with actor `notella-read`.

### Step 5a — Date normalization (required before validation)

`date` must be ISO `YYYY-MM-DD` or `null`. Nothing else passes validation. The facility has 412 `metadata.json` files whose `date` values mix ISO with handwriting forms such as `"Feb 10/26"`, `"03-02"` and `"'2026-03-0"`, which break the authoritative-date chain daily synthesis depends on. The model is asked for ISO in the prompt, but the skill normalizes deterministically anyway, in this order:

1. **Already ISO** (`^\d{4}-\d{2}-\d{2}$`) and a valid calendar date → keep.
2. **Strip noise**: leading/trailing quotes, apostrophes, whitespace, trailing `.`; `/` and `.` between numeric fields become `-`.
3. **Resolve the year** when the form has none. Year source, in order: `meta.yaml:page_date_year`; the year of `meta.yaml:source_capture_time`; the year of `meta.yaml:ingested_at`. If the resolved month-day is more than 14 days after the capture date, use the previous year (a December page photographed in January).
4. **Recognized forms** (month names match English full or 3-letter abbreviations, case-insensitive):

   | Written | Parse as | Example → result |
   | --- | --- | --- |
   | `MM-DD`, `MM/DD`, `M-D`, `M/D` | month, day; year resolved | `03-02` → `2026-03-02`; `2/10` → `2026-02-10` |
   | `Mon D/YY`, `Mon D/YYYY`, `Mon D, YYYY` | month name, day, year | `Feb 10/26` → `2026-02-10` |
   | `Mon D`, `D Mon`, `Mon DD`, `DD Mon` | month name, day; year resolved | `10 Feb` → `2026-02-10` |
   | `YYYY-MM-D`, `YYYY-M-D` | zero-pad | `2026-3-2` → `2026-03-02` |
   | `YY-MM-DD` with `YY` in 24–29 | expand century | `26-02-10` → `2026-02-10` |
   | `DD-MM-YYYY`, `DD/MM/YYYY`, `MM/DD/YYYY` | resolve by which field exceeds 12; if both ≤ 12, prefer the order that matches `page_date_stamp` | `10/02/2026` → `2026-02-10` when the stamp is `02-10` |

5. **Truncated or impossible** (`'2026-03-0`, `02-30`, `13-45`, a bare year, a weekday name) → normalization fails.
6. **Cross-check**: when `meta.yaml:page_date_stamp` is present and the normalized date's `MM-DD` differs from it, keep the normalized date but log `{"kind": "date-stamp-mismatch", ...}` to `meta.yaml:errors`.

**On failure**: do not write the artifact with the unparsed string. Set `date: null`, append `{"actor": "notella-read", "kind": "date-normalization-failed", "raw": "<as returned>", "at": <timestamp>}` to `meta.yaml:errors`, and continue — a null date falls through the authoritative-date chain (`transcribe.extractedDate` → `source_capture_time` → `ingested_at`) rather than poisoning it. Apply the same normalization to `transcribe.json:extractedDate` when reading it in Step 6; a non-ISO value there is treated as absent.

Record the pre-normalization string as `date_raw` in `metadata.json` so a reprocess can audit the conversion.

### Step 6 — Reconcile date

If `metadata.date` is non-null AND differs from `transcribe.json:extractedDate` (both normalized per Step 5a):
- If both are confident, prefer the metadata extraction's date but log the disagreement to `meta.yaml:errors` for review.
- If transcribe date had higher confidence, prefer that one.
- If only one is a valid ISO date, use it.

