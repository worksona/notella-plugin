# Stage: transcribe

Turn the handwriting into text, keeping structure, margin notes and emphasis. One vision call per page.

1. **Check the page:** `classify.json` exists. Every page is transcribed; older route plans do not list `transcription`, so do not look for it.
2. **Run the gate** in `orientation.md`. If the page is blocked, stop here for this page.
3. **Take the lock** and call the model with `transcribe-prompt.md` and `derived/page.jpg`, with the classification hint. Unclear margin note or emphasis mark: `marginalia-rules.md`, `emphasis-rules.md`.
4. **Validate.** All fields in the prompt's response format are there. `extractedDate` is `YYYY-MM-DD` or null; if the year is not written on the page, it is null and `extractedDateRaw` has the text as written. Confidences are 0 to 1. Each `span_id` exists in `cleanedTranscript`. `marginalia` and `emphasis` are lists, empty if there are none. On failure, ask once more, then report an error and write nothing.
5. **Write** `transcribe.json` with `state log-page-artifact`. Add `transcribed_at`, the time now: it is how a brief is known to be older than the text it was written from.
6. **Log** a `page.transcribed` event; the phase stays `read`. Evidence: `transcriptConfidence`, `extractedDate`, `extractedPageNumber`, `char_count` (of `rawTranscript`), `marginalia_count`, `emphasis_count`. Release the lock.

- **Confidence under 0.50:** write it anyway and report it.
- **The image turns out not to be upright after all:** write nothing, record what you saw in `orientation` in `classify.json`, and report the page as blocked.
- Copy only what is on the page. Write a diagram's labels and what connects to what, as the prompt asks, but do not say what it means. Do not guess projects or people. Mark a doubtful word `[probably: word]`.
