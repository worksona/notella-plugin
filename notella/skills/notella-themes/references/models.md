# Stage: models — the structures David thinks with

Writes `longitudinal/models.json`, a dated copy in `longitudinal/models/`, `models.md` and `models-context.md`. One script does all the counting, checking and writing; you do one reasoning step.

```bash
S="$CLAUDE_PLUGIN_ROOT/skills/notella-themes/scripts/notella_models.py"
W="$TMPDIR/notella-models-$(date +%F)"; mkdir -p "$W"
```

## Refresh

1. **Find candidates:** `python3 -I "$S" --nl-dir "$NL_DIR" prepass --out "$W/candidates.json"`
2. **Bundle:** `python3 -I "$S" --nl-dir "$NL_DIR" bundle --candidates "$W/candidates.json" --out "$W/bundle.md"`
3. **Reason.** Follow `models-prompt.md` over the bundle and write `$W/proposal.json`. If you already run on the model set for `models`, or you are a subagent, do this yourself. Otherwise dispatch one general-purpose subagent on that model with the facility path, the bundle, the prompt file and the output path, and log it when it returns.
   Check every model from the previous record against the present pages first. A page re-read since (`shared/state.md`) may no longer show it: leave that page out, and do not propose a model with no page left. Do propose a model with a new `wrong` verdict, so the script can retire it.
4. **Check:** `python3 -I "$S" --nl-dir "$NL_DIR" finalize --proposal "$W/proposal.json" --report "$W/report.json" --dump "$W/record.json"`. It drops anything without evidence and lists each drop as a warning. A hard error means one retry of step 3 with the errors quoted.
5. **Write:** the same command with `--write` in place of `--report` and `--dump`. It writes every file, the activity line and the event. Write nothing by hand.

Report the number of models per stage and status, and the warnings. The script does not warn when a model drops to a lower stage or disappears, so compare with the previous record and list those yourself, each with its reason.

The script decides each model's stage (glimpse, forming, functional, ready, deployed), status, readiness and dates. Only a person's verdict overrides it. A pinned model that is dormant does not show in `--today` or the context file; say so if there is one.

## Other requests

| Asked | Do |
|---|---|
| `--dry-run` | Step 1 only; print the stats and the top 40. Writes nothing in the facility. |
| `--today` | `python3 -I "$S" --nl-dir "$NL_DIR" today` |
| `--context` | `python3 -I "$S" --nl-dir "$NL_DIR" context` |
| `export <id> --onepager` | `python3 -I "$S" --nl-dir "$NL_DIR" export <id>` writes `drafts/<id>.md` |
| `apply <id> --project <slug>` | Read the model and the project's open commitments and last 30 days of decisions. Place each item in the model's structure with one line of reasoning, say which did not fit, and write `drafts/models-apply-<id>-<slug>-<date>.md`. The record does not change. |

`models.json` that cannot be read counts as a first run; verdicts still apply by id. This stage never invents a model that no page draws or names.
