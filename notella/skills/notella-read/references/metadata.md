# Stage: metadata

Pull the title, summary, tags, projects, people, themes and references out of the transcript. Text only: do not open the image. One call per page.

1. **Check the page:** `transcribe.json` exists. Take the lock.
2. **Call the model** with `metadata-prompt.md`. Fill in the transcript, the margin notes, the projects and people from `manifest.yaml`, and the date stamp and year from `meta.yaml`. In the manifest a person's main name is under `canonical` (some files say `name`).
3. **Match projects and people** against the manifest: `canonical-attribution.md`. Match only the names the model gave, not every word of the transcript: keywords like `flow`, `sales` and `skills` would tag the wrong projects.
4. **Set the date:** `date-rules.md`, both parts. It ends as `YYYY-MM-DD` or null, never as written. Keep the model's own value in `date_raw`.
5. **Validate** against the shape in `metadata-prompt.md`, plus `date_raw` and `schema_version: "0.1.0"`. On failure, ask once more, then report an error and write nothing.
6. **Write** `metadata.json` with `state log-page-artifact`.
7. **Copy into `meta.yaml`** with `state update-page-meta`: `tags`, `project_attributions` (matched slugs only) and `person_attributions` (matched names only). Names that did not match stay in `metadata.json`. Release the lock.

The phase does not change. Do not read `composition.json`: it does not exist yet at this point. Never add a project or person to the manifest; list the ones that did not match in your report.
