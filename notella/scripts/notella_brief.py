#!/usr/bin/env python3
"""Arrange and render a daily brief. No model call; standard library only.

  notella_brief.py arrange FILE [--previous FILE]   order the items, park the old ones
  notella_brief.py render FILE [--previous-date D]  write the .md beside the .json
  notella_brief.py selftest

A brief shows its new items first, then the carried items raised in the last
WINDOW days, up to a limit. The other open items move to `parked` in the same
file: still open, still carried, not shown. `arrange` stops, and writes nothing,
when an item the previous brief left open is missing.
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notella_run import text_id  # noqa: E402

WINDOW = 7
LISTS = {"top_priorities": ("priority", 10), "unresolved_questions": ("question", 5)}
URGENCY = {"high": 0, "medium": 1, "low": 2}
CLOSED = ("resolved", "dropped")
DAY = re.compile(r"\d{4}-\d\d-\d\d$")


def die(msg):
    sys.exit("notella_brief: " + msg)


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        die("cannot read %s: %s" % (path, e))


def save(path, text):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def previous_of(path):
    here = os.path.basename(path)
    older = [p for p in glob.glob(os.path.join(os.path.dirname(os.path.abspath(path)), "*.json"))
             if DAY.match(os.path.basename(p)[:-5]) and os.path.basename(p) < here]
    return max(older) if older else None


def rows_of(brief, name):
    """Shown and parked items of one list; older briefs can hold plain strings."""
    parked = brief.get("parked") or {}
    return [x for x in (brief.get(name) or []) + (parked.get(name) or []) if isinstance(x, dict)]


def days_between(a, b):
    return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a[:10])).days


def removed_ids(path):
    """Items a person marked `wrong` leave the pool without a trace."""
    f = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(path))), "longitudinal", "verdicts.ndjson")
    out = set()
    if os.path.exists(f):
        with open(f, encoding="utf-8") as h:
            for line in h:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("verdict") == "wrong":
                    out.add(str(r.get("target_id")))
    return out


def arrange(brief, previous=None, removed=()):
    date = brief["date"]
    parked, missing = {}, []
    for name, (field, limit) in LISTS.items():
        before = {x[field]: x for x in rows_of(previous or {}, name)
                  if x.get(field) and x.get("status") not in CLOSED}
        items = rows_of(brief, name)
        have = {x.get(field) for x in items}
        missing += [t for t in before if t not in have and text_id(t) not in removed]
        for x in items:
            if x.get("status") == "carried" and not x.get("last_raised"):
                old = before.get(x[field], {})
                x["last_raised"] = old.get("last_raised") or x.get("carried_since") or date
        new = [x for x in items if x.get("status") not in CLOSED + ("carried",)]
        closed = [x for x in items if x.get("status") in CLOSED]
        carried = [x for x in items if x.get("status") == "carried"]
        # raised today first, then by urgency, latest first; sort is stable, so ties keep their order
        carried.sort(key=lambda x: x["last_raised"], reverse=True)
        carried.sort(key=lambda x: (x["last_raised"] != date, URGENCY.get(x.get("urgency"), 1)))
        new.sort(key=lambda x: URGENCY.get(x.get("urgency"), 1))
        recent = [x for x in carried if days_between(x["last_raised"], date) <= WINDOW][:limit]
        ids = {id(x) for x in recent}
        brief[name] = new + recent + closed
        parked[name] = [x for x in carried if id(x) not in ids]
    brief["parked"] = parked
    return missing


def counts(brief):
    every = [x for n in ("new_decisions",) + tuple(LISTS) for x in brief.get(n) or [] if isinstance(x, dict)]
    n = {s: sum(x.get("status") == s for x in every) for s in ("new", "carried")}
    n["resolved"] = len(brief.get("resolved_today") or [])
    n["parked"] = sum(len(v) for v in (brief.get("parked") or {}).values())
    return n


def link(pid):
    return "[%s](../pages/%s/)" % (pid, pid) if pid else "—"


def suffix(x):
    return {"carried": " (carried since %s)" % x.get("carried_since"),
            "resolved": " _(resolved today)_"}.get(x.get("status"), "")


TYPES = [("project", "Projects"), ("person", "People"), ("organization", "Organizations"), ("concept", "Concepts"),
         ("decision", "Decisions"), ("task", "Tasks"), ("place", "Places")]


def render(b, previous_date=None):
    n = counts(b)
    day = dt.date.fromisoformat(b["date"]).strftime("%A")
    out = ["# Daily Intelligence — %s (%s)" % (b["date"], day), "",
           "**Theme of the day:** " + str(b.get("theme_of_day") or "—"), "",
           "**%d page%s analyzed** · %d resolved · %d carried · %d new%s" % (
               b.get("pages_analyzed") or 0, "" if b.get("pages_analyzed") == 1 else "s", n["resolved"], n["carried"], n["new"],
               " · %d more open, not shown" % n["parked"] if n["parked"] else ""), ""]

    def section(title, lines):
        out.extend(["## " + title, ""] + (lines or ["_None._"]) + [""])
    shown = lambda k: [x for x in b.get(k) or [] if x.get("status") != "dropped"]
    section("Synthesis Notes", [b.get("synthesis_notes") or "—"])
    done = []
    for r in sorted(b.get("resolved_today") or [], key=lambda r: (str(r.get("origin_date")), r["item"])):
        ev = r.get("evidence") or ""
        if ev.startswith("verdict:") and " — " in ev:
            ev = ev.split(" — ", 1)[1]
        done.append("- ✓ %s — open since %s; %s (%s)" % (
            r["item"], r.get("origin_date"), ev, link(r["evidence_page_id"]) if r.get("evidence_page_id") else "review verdict"))
    gone = sorted((x.get("carried_since") or "", x.get(f) or "") for k, f in
                  (("new_decisions", "decision"), ("unresolved_questions", "question"), ("top_priorities", "priority"))
                  for x in b.get(k) or [] if x.get("status") == "dropped")
    section("Resolved today", done + ([""] if done and gone else []) + ["Dropped: %s (since %s)" % (t, s) for s, t in gone])
    mark = {"high": "[!!]", "medium": "[!]", "low": "[ ]"}
    section("Top Priorities", ["- %s %s — %s%s" % (mark.get(x.get("urgency"), "[!]"), x["priority"],
                               link(x.get("source_page_id")), suffix(x)) for x in shown("top_priorities")])
    section("New Decisions", ["- %s _(confidence %d%%)_ — %s%s" % (x["decision"], round((x.get("confidence") or 0) * 100),
            link(x.get("source_page_id")), suffix(x))
            for x in sorted(shown("new_decisions"), key=lambda x: -(x.get("confidence") or 0))])
    section("Unresolved Questions", ["- **%s**%s\n  %s — %s" % (x["question"], suffix(x), x.get("context") or "—",
            link(x.get("source_page_id"))) for x in shown("unresolved_questions")])
    section("Momentum Signals", ["- " + s for s in b.get("momentum_signals") or []])
    ents = []
    for kind, label in TYPES:
        group = sorted((e for e in b.get("key_entities_active") or [] if e.get("entity_type") == kind),
                       key=lambda e: e["name"].lower())
        if group:
            ents += ([""] if ents else []) + ["### " + label, ""] + [
                "- **%s** — %s" % (e["name"], e.get("activity_summary") or "—") for e in group]
    section("Key Entities Active", ents)
    section("Watch tomorrow", ["- [ ] " + s for s in b.get("watch_tomorrow") or []])
    out += ["---", "*Generated %s by notella-brief from pages %s; predecessor %s.*" % (
        b.get("generated_at"), ", ".join(link(p) for p in b.get("page_ids") or []) or "—",
        "[%s](./%s.md)" % (previous_date, previous_date) if previous_date else "none"), ""]
    return "\n".join(out)


def selftest():
    p = lambda t, st, **k: dict(priority=t, status=st, urgency=k.pop("u", "medium"), source_page_id=None, **k)
    prev = {"date": "2026-01-10", "top_priorities": [p("old", "carried", carried_since="2026-01-01"),
            p("again", "carried", carried_since="2026-01-01"), p("fresh", "new"), p("shut", "resolved")],
            "parked": {"unresolved_questions": [{"question": "why?", "status": "carried", "carried_since": "2025-12-01",
                                                 "last_raised": "2026-01-08"}]}}
    now = {"date": "2026-01-11", "pages_analyzed": 1, "top_priorities": [
        p("old", "carried", u="high", carried_since="2026-01-01"),
        p("again", "carried", carried_since="2026-01-01", last_raised="2026-01-11"),
        p("fresh", "carried", carried_since="2026-01-10"), p("today", "new", u="low")],
        "unresolved_questions": [{"question": "why?", "status": "carried", "carried_since": "2025-12-01"}]}
    full = json.loads(json.dumps(now))
    assert arrange(now, prev) == []
    assert [x["priority"] for x in now["top_priorities"]] == ["today", "again", "fresh"]     # new first, latest next
    assert [x["priority"] for x in now["parked"]["top_priorities"]] == ["old"]               # old, though high
    assert now["unresolved_questions"][0]["last_raised"] == "2026-01-08"                     # known from the parked list
    once = json.dumps(now)
    assert arrange(now, prev) == [] and json.dumps(now) == once                              # twice changes nothing
    del full["unresolved_questions"]
    assert arrange(json.loads(json.dumps(full)), prev) == ["why?"]                           # a parked item cannot vanish
    assert arrange(full, prev, {text_id("why?")}) == []
    many = {"date": "2026-01-11", "top_priorities": [p("n%02d" % i, "carried", carried_since="2026-01-%02d" % (4 + i % 8))
                                                     for i in range(30)]}
    arrange(many)
    assert len(many["top_priorities"]) == 10 and len(many["parked"]["top_priorities"]) == 20
    assert {x["last_raised"] for x in many["top_priorities"]} == {"2026-01-11", "2026-01-10", "2026-01-09"}
    many["top_priorities"][-1].update(urgency="low", last_raised="2026-01-11")
    arrange(many)
    assert [x["urgency"] for x in many["top_priorities"][:5]] == ["medium"] * 3 + ["low", "medium"]  # raised today, then the rest
    md = render(now, "2026-01-10")
    assert "**1 page analyzed**" in md
    assert "· 3 carried · 1 new · 1 more open, not shown" in md and "- [ ] today — —\n- [!] again" in md
    assert "old" not in md and md.endswith("predecessor [2026-01-10](./2026-01-10.md).*\n")
    print("selftest ok")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("arrange")
    a.add_argument("file")
    a.add_argument("--previous", help="the brief before it; found beside the file when left out")
    r = sub.add_parser("render")
    r.add_argument("file")
    r.add_argument("--previous-date")
    sub.add_parser("selftest")
    o = ap.parse_args()
    if o.cmd == "selftest":
        return selftest()
    b = load(o.file)
    if o.cmd == "arrange":
        prev = o.previous or previous_of(o.file)
        missing = arrange(b, load(prev) if prev else None, removed_ids(o.file))
        if missing:
            die("%d open items of %s are missing, nothing written:\n  %s" % (len(missing), prev, "\n  ".join(missing)))
        save(o.file, json.dumps(b, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps(counts(b)))
    else:
        prev = o.previous_date or os.path.basename(previous_of(o.file) or "")[:-5] or None
        save(o.file[:-5] + ".md", render(b, prev))


if __name__ == "__main__":
    main()
