# Setting up, checking, and bringing up to date

## Set up (`init`)

1. The place is `$NL_DIR`, else `~/notella`. Say which it will be, and ask for the owner's name and the timezone (for example `America/Vancouver`).
2. `run init --owner "…" --timezone …`. It refuses a folder that is not empty.
3. Say what to do next: add projects to `manifest.yaml`, put photos in `inbox/`, say "run notella". If `NL_DIR` is not the default, it must be set for scheduled runs too.

## Check (`validate`)

`run validate` reads every file and fixes nothing. Explain what it finds in plain words, worst first:

| Found | What to offer |
|---|---|
| No original photo; unreadable JSON | Look together. Never guess a repair. |
| File missing for its phase | `--redo` for those pages |
| Same photo on two pages | `images mark-duplicate`, after looking at both |
| Events and their index differ | `state rebuild-events-index` for those days. In old facilities, thousands are normal. |
| Counts in `state.json` are off | `state rebuild-state-counters` |
| Lock older than an hour | If no run is active, remove that lock file |
| Old phase names, or settings in a file of their own | "Bring up to date" below |
| Project not in the manifest | Add it, or leave it |

Repair only what the user says yes to.

## Bring up to date (`migrate`)

Before 0.6 a facility had seven phases and two config files. Everything still reads the old form, so this can wait.

1. `run migrate` says what would change and changes nothing. Show it.
2. On a yes, `run migrate --apply`. It copies every file it touches to `backup/` first, then gives each page one of the three phases, moves `cost-controls.yaml` into `manifest.yaml`, and updates `SCHEMA.md` and `CONCURRENCY.md`. It calls no model.
3. `run plan --dry-run` should list the same work as before.

**Do not migrate while anything still runs an older plugin on this folder:** versions before 0.6 do not know the new phases. Never with `--auto`. To undo it before anything else has run, copy the backup folder's contents back over the facility.
