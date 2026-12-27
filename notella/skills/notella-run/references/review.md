# Review

A short list of things the notebook cannot settle. The person answers; Run writes the answers down. No model, and no guessing on their behalf.

```bash
run review [--date D] [--max N] [--kind KIND]     # the list, 15 items if not told otherwise
run review --find "words"                         # search everything open; prints kind:id
run review --report                               # also writes logs/review-pending.md; ask nothing
run verdict N WORD [--note "…"]                   # item N of the list last shown
run verdict model:three-tier-state promote --note "to: ready"      # by kind and id, without a list
```

Note the time first (`date -u +%Y-%m-%dT%H:%M:%SZ`); the logging at the end needs it.

Show the list as it is printed, with the section "For you to decide" under it. Accept answers in order or by number, with a note after a dash. No answer means skip: nothing is written, and the item comes back next time. If a word does not fit, say which do and ask once.

"Mark X done": use `run review --find`, which also searches the older commitments, then `run verdict kind:id`. If two could be meant, ask. The search does not change the numbers of the list the person is looking at.

## What the words mean

| Kind | done | drop | carry | wrong |
|---|---|---|---|---|
| `watch`, `question`, `commitment` | It happened, or is answered | It no longer matters | Still live | It was never so: a misreading |
| `focus` | Done | Will not happen | Suggest it again | Never made sense |
| `forecast` | It came true | Cannot be judged | Still open | It did not come true |
| `image` | It is the wrong way up, or poor | same as carry | Later | The photo is fine |
| `held_import` | It is a duplicate | same as done | Later | It is a new page |
| `page` (many first-pass warnings) | Looked at, fine | same as done | Later | The analysis is wrong |
| `principle`, `model` | Yes, mine | same as wrong | Keep as proposed | Not mine |

Principles also take `pin`. Models also take `pin`, `promote` and `demote` (note `to: <stage>`, else one step), `merge` (note `into: <id>`) and `borrowed-from` (note: the known model). `done` with `rename: <text>` gives a principle or model a new name.

A `carry` hides an item for a week. Any other word hides it for good. To change an answer, give a new one; the latest counts.

## Then

Only after the verdict is recorded:

| Verdict | Do |
|---|---|
| `image` done, with a suggested turn | `images fix --page ID --rotate R --flip F`, then start `notella-read`'s classify stage again for that page ("Classify again" in its `orientation.md`). If the page had been transcribed already, offer `--redo`. |
| `image` done, "needs a look" | Ask which way it should turn, then the same |
| `image` done, poor photo | Suggest a new photo. Change nothing. |
| `image` wrong | `images scan --pages ID --force` |
| `held_import` wrong | `images release NAME`. The next run reads it. |
| `page` wrong | Offer to redo first-pass, and say its actions get new ids |
| `commitment` | Rebuild the ledgers once, at the end: "Ledgers" in `run.md` |

`images` is `python3 "$CLAUDE_PLUGIN_ROOT/scripts/notella_images.py"`. The rest takes effect by itself: the next brief, weekly, monthly, principles or models run reads the verdicts.

Finish with how many were shown, answered and skipped, and what changed. A review on its own calls no model, but the conversation does: `notella_usage.py log --session --since <that time> --actor notella-run --task review`. Skip this inside a run: the run logs the session.
