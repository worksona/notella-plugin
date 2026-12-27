#!/usr/bin/env python3
"""Log what every notella model call really used. Stdlib only, Python 3.9+.

Claude Code writes each request's usage (input, output, cache writes, cache reads)
to its own session files. This script adds up a whole run from there and appends
one row per model to logs/llm-calls.ndjson. The token total in a subagent's
completion report is only the size of its last request, so it is not used.

Subcommands
  now                       print a timestamp; pass it later as --since
  log --agent ID ...        log one subagent run (ID = the agent id its launch returned)
  log --session --since TS  log work done directly in this session since TS
  log --unmeasured --model M   record a call whose usage cannot be read: no tokens
  check [--session-id ID]   list this session's subagent runs that have no row
  selftest                  run the tests on temporary files

Logging the same run twice adds nothing; a run that was continued adds only the
new part. Rows never contain prompt or page text.
"""
import argparse, collections, contextlib, datetime as dt, fcntl, glob, json, os, re, sys, tempfile

VERSION = "notella-usage@0.1.0"
KEYS = (("input", "input_tokens"), ("output", "output_tokens"),
        ("cache_creation", "cache_creation_input_tokens"), ("cache_read", "cache_read_input_tokens"))
# Haiku 5.5 prompts above this size are priced higher, so they are counted apart.
LONG_PROMPT = {"claude-haiku-5-5": 100_000}
MAX_LINE = 4000


class UsageError(Exception):
    pass


def facility():
    env = os.environ.get("NL_DIR")
    for d in [env] if env else ["~/notella", "~/Documents/notella"]:
        d = os.path.expanduser(d)
        if os.path.isfile(os.path.join(d, "manifest.yaml")):
            return d
    raise UsageError(f"no notella folder at {env or '~/notella'}; set NL_DIR")


def projects_dir():
    return os.path.join(os.path.expanduser(os.environ.get("CLAUDE_CONFIG_DIR", "~/.claude")), "projects")


def now_iso():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def parse_ts(s):
    try:
        t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        raise UsageError(f"not a timestamp: {s}")
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def read_rows(path):
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                try:
                    row = json.loads(line)
                except ValueError:      # a line still being written, or a damaged one
                    continue
                if isinstance(row, dict):
                    yield row
    except FileNotFoundError:
        return


def requests_in(path):
    """One entry per model request. A request spans several lines (one per content
    block) that repeat its usage, so lines are joined on the message id."""
    out = {}
    for row in read_rows(path):
        msg = row.get("message")
        if row.get("type") != "assistant" or not isinstance(msg, dict) or not msg.get("usage"):
            continue
        model = msg.get("model") or "unknown"
        if model == "<synthetic>" or not row.get("timestamp"):   # Claude Code's own notices
            continue
        mid = msg.get("id") or row.get("uuid")
        prev = out.get(mid)
        u = msg["usage"]
        tok = {k: u.get(src) or 0 for k, src in KEYS}
        tok["cache_creation_1h"] = (u.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
        if prev:
            prev["tokens"] = {k: max(v, prev["tokens"][k]) for k, v in tok.items()}
            prev["end"] = row["timestamp"]
        else:
            out[mid] = {"model": model, "start": row["timestamp"], "end": row["timestamp"], "tokens": tok}
    return sorted(out.values(), key=lambda r: parse_ts(r["start"]))


def totals(reqs):
    """model → summed tokens, request count and time span."""
    by = {}
    for r in reqs:
        b = by.setdefault(r["model"], {"tokens": collections.Counter(), "long": collections.Counter(),
                                       "requests": 0, "start": r["start"]})
        b["tokens"].update(r["tokens"])
        limit = LONG_PROMPT.get(r["model"])
        if limit and sum(r["tokens"][k] for k in ("input", "cache_creation", "cache_read")) > limit:
            b["long"].update(r["tokens"])
        b["requests"] += 1
        b["end"] = r["end"]
    return by


def one(paths, what):
    if len(paths) != 1:
        raise UsageError(f"{len(paths)} session files found for {what}; expected one")
    return paths[0]


def agent_file(agent):
    if not agent.replace("-", "").replace("_", "").isalnum():
        raise UsageError(f"not an agent id: {agent}")
    agent = agent[6:] if agent.startswith("agent-") else agent
    return agent, one(glob.glob(os.path.join(projects_dir(), "*", "*", "subagents", "**", f"agent-{agent}.jsonl"),
                                recursive=True), f"agent {agent}")


def session_id(given):
    sid = given or os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not sid or not sid.replace("-", "").isalnum():
        raise UsageError("no session id; pass --session-id")
    return sid


def session_file(sid):
    return one(glob.glob(os.path.join(projects_dir(), "*", f"{sid}.jsonl")), f"session {sid}")


def unlogged(reqs, rows, run_id, since=None):
    """The requests no row covers yet. A row covers its span from `from` to `through`,
    so a stage logged inside a longer run leaves the requests on either side of it."""
    spans = [(parse_ts(r["from"]), parse_ts(r["through"])) for r in rows
             if r.get("run_id") == run_id and r.get("from") and r.get("through")]
    since = parse_ts(since) if since else None
    out = []
    for r in reqs:
        t = parse_ts(r["start"])
        if (since is None or t > since) and not any(a <= t <= b for a, b in spans):
            out.append(r)
    return out


def ms(a, b):
    return max(0, round((parse_ts(b) - parse_ts(a)).total_seconds() * 1000))


def nonzero(c):
    """The four standard counts always; the special-price ones only when used."""
    return {k: c[k] for k in [k for k, _ in KEYS] + ["cache_creation_1h"] if k != "cache_creation_1h" or c[k]}


def append(log, build):
    """Append build(existing rows) under a lock, so two writers cannot log one run twice."""
    os.makedirs(os.path.dirname(log), exist_ok=True)
    with open(log, "a+", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        rows = build(list(read_rows(log)))
        lines = []
        for r in rows:
            s = json.dumps(r, ensure_ascii=False)
            if len(s.encode()) > MAX_LINE and "pages" in r:
                r = {**r, "page_count": len(r["pages"])}
                del r["pages"]
                s = json.dumps(r, ensure_ascii=False)
            lines.append(s + "\n")
        if lines:
            fh.seek(0, os.SEEK_END)
            if fh.tell():
                with open(log, "rb") as b:
                    b.seek(-1, os.SEEK_END)
                    if b.read(1) != b"\n":
                        lines.insert(0, "\n")
            fh.write("".join(lines))
            fh.flush()
    return rows


def cmd_log(a):
    log = os.path.join(facility(), "logs", "llm-calls.ndjson")
    base = {"actor": a.actor, "task": a.task}
    for k in ("alias", "date", "project_slug", "run"):
        if getattr(a, k):
            base[k] = getattr(a, k)
    pages = [p for p in (a.pages or "").split(",") if p]
    if pages:
        base["pages"] = pages
    if a.date and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a.date):
        raise UsageError("--date must be YYYY-MM-DD (for a week or month, its first day)")
    tail = {"status": a.status, "client": "claude-code", "logged_by": VERSION}

    if a.unmeasured:
        if not a.model:
            raise UsageError("--unmeasured needs --model")
        return append(log, lambda _: [{"logged_at": now_iso(), **base, "model": a.model,
                                       "measured": False, "source": "none", **tail}])

    if a.agent:
        agent, path = agent_file(a.agent)
        run_id = f"agent:{agent}"
        meta = {}
        with contextlib.suppress(OSError, ValueError):
            with open(path[:-len(".jsonl")] + ".meta.json", encoding="utf-8") as fh:
                meta = json.load(fh)
        if meta.get("model") and meta["model"] != "inherit":
            base.setdefault("alias", meta["model"])
    else:
        if not a.since:
            raise UsageError("--session needs --since (take it from `now` before the work starts)")
        sid = session_id(a.session_id)
        path, run_id = session_file(sid), f"session:{sid}"
    reqs = requests_in(path)
    if not reqs:
        raise UsageError(f"no usage recorded in {path}")

    def build(existing):
        new = unlogged(reqs, existing, run_id, a.since)
        rows = []
        for model, t in totals(new).items():
            tokens = nonzero(t["tokens"])
            if t["long"]:
                tokens["long_prompt"] = nonzero(t["long"])
            rows.append({"logged_at": now_iso(), **base, "model": model, "tokens": tokens,
                         "requests": t["requests"], "duration_ms": ms(t["start"], t["end"]),
                         "measured": True, "source": "session-file", "run_id": run_id,
                         "from": new[0]["start"], "through": new[-1]["start"], **tail})
        return rows
    return append(log, build)


def cmd_check(a):
    sid = session_id(a.session_id)
    rows = list(read_rows(os.path.join(facility(), "logs", "llm-calls.ndjson")))
    missing = []
    for path in sorted(glob.glob(os.path.join(projects_dir(), "*", sid, "subagents", "**", "agent-*.jsonl"), recursive=True)):
        agent = os.path.basename(path)[len("agent-"):-len(".jsonl")]
        reqs = unlogged(requests_in(path), rows, f"agent:{agent}", a.since)
        if not reqs:
            continue
        desc = None
        with contextlib.suppress(OSError, ValueError):
            with open(path[:-len(".jsonl")] + ".meta.json", encoding="utf-8") as fh:
                desc = json.load(fh).get("description")
        missing.append({"agent": agent, "description": desc, "models": sorted({r["model"] for r in reqs}),
                        "requests": len(reqs)})
    return missing


# ---------------------------------------------------------------- selftest

def line(mid, ts, model="claude-sonnet-5-6", inp=1, out=10, cw=100, cr=1000, h1=0):
    return json.dumps({"type": "assistant", "timestamp": ts, "message": {"id": mid, "model": model, "usage": {
        "input_tokens": inp, "output_tokens": out, "cache_creation_input_tokens": cw, "cache_read_input_tokens": cr,
        "cache_creation": {"ephemeral_1h_input_tokens": h1}}}}) + "\n"


def cmd_selftest(_):
    T = "2026-01-01T00:00:{:02d}.000Z".format
    saved = {k: os.environ.get(k) for k in ("NL_DIR", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_SESSION_ID")}
    with tempfile.TemporaryDirectory() as tmp:
        nl, cc = os.path.join(tmp, "nl"), os.path.join(tmp, "cc")
        sub = os.path.join(cc, "projects", "p", "s1", "subagents")
        os.makedirs(sub)
        os.makedirs(os.path.join(nl, "logs"))
        open(os.path.join(nl, "manifest.yaml"), "w").close()
        os.environ.update(NL_DIR=nl, CLAUDE_CONFIG_DIR=cc, CLAUDE_CODE_SESSION_ID="s1")
        log = os.path.join(nl, "logs", "llm-calls.ndjson")

        def write(path, text, mode="w"):
            with open(path, mode, encoding="utf-8") as fh:
                fh.write(text)

        def run(*argv):
            return main_rows(["log", "--actor", "x", "--task", "t", *argv])

        def fails(*argv):
            try:
                run(*argv)
            except UsageError:
                return True
            return False

        try:
            a1 = os.path.join(sub, "agent-a1.jsonl")
            write(os.path.join(sub, "agent-a1.meta.json"), '{"model": "sonnet", "description": "d"}')
            # m1 spans two lines; m3 is another model; a notice and a half-written line are ignored
            write(a1, line("m1", T(1)) + line("m1", T(2)) + line("m2", T(3), out=20, h1=40)
                  + line("m3", T(4), model="claude-opus-5-6") + line("n", T(5), model="<synthetic>") + '{"type": "assis')
            write(log, '{"actor": "old", "tokens": {"total": 5}}')      # no newline at the end
            assert [m["requests"] for m in cmd_check(argparse.Namespace(session_id=None, since=None))] == [3]
            rows = run("--agent", "a1", "--pages", "p1,p2")
            assert len(rows) == 2, rows
            assert rows[0]["tokens"] == {"input": 2, "output": 30, "cache_creation": 200, "cache_read": 2000, "cache_creation_1h": 40}
            assert (rows[0]["requests"], rows[0]["alias"], rows[0]["pages"], rows[0]["duration_ms"]) == (2, "sonnet", ["p1", "p2"], 2000)
            assert run("--agent", "a1") == [], "logged twice"
            assert len(list(read_rows(log))) == 3, "existing row damaged"
            assert cmd_check(argparse.Namespace(session_id=None, since=None)) == []
            write(a1, "\n" + line("m4", T(9), out=7), "a")              # the run was continued
            assert [r["tokens"]["output"] for r in run("--agent", "a1")] == [7]

            write(os.path.join(sub, "agent-h.jsonl"), line("h1", T(1), "claude-haiku-5-5", cr=99_000)
                  + line("h2", T(2), "claude-haiku-5-5", cr=100_000))
            t = run("--agent", "h")[0]["tokens"]
            assert t["cache_read"] == 199_000 and t["long_prompt"]["cache_read"] == 100_000, t

            s1 = os.path.join(cc, "projects", "p", "s1.jsonl")
            write(s1, line("a", T(1)) + line("b", T(5), out=3) + line("c", T(7), out=4))
            assert fails("--session"), "session needs --since"
            assert run("--session", "--since", T(4))[0]["tokens"]["output"] == 7
            write(s1, line("d", T(20), out=9), "a")
            assert run("--session", "--since", T(4))[0]["tokens"]["output"] == 9, "counted a request twice"

            # a stage logged inside a longer run: the outer row takes what is on either side
            write(os.path.join(cc, "projects", "p", "s2.jsonl"), "".join(line(f"r{i}", T(i), out=10 ** i) for i in range(1, 5)))
            assert run("--session", "--session-id", "s2", "--since", T(2))[0]["tokens"]["output"] == 11000
            assert run("--session", "--session-id", "s2", "--since", T(0))[0]["tokens"]["output"] == 110
            assert run("--session", "--session-id", "s2", "--since", T(0)) == []
            assert fails("--unmeasured", "--model", "m", "--date", "2026-W07")

            r = run("--unmeasured", "--model", "m")[0]
            assert r["measured"] is False and "tokens" not in r
            assert fails("--agent", "nope") and fails("--agent", "../x")
            many = ",".join(f"2026-01-01-{i:04d}" for i in range(400))
            r = run("--unmeasured", "--model", "m", "--pages", many)
            assert list(read_rows(log))[-1]["page_count"] == 400
            os.environ["NL_DIR"] = tmp
            assert fails("--agent", "a1"), "wrote outside a notella folder"
        finally:
            for k, v in saved.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    return "selftest ok"


def parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("now").set_defaults(fn=lambda a: now_iso())
    q = sub.add_parser("log")
    q.set_defaults(fn=cmd_log)
    how = q.add_mutually_exclusive_group(required=True)
    how.add_argument("--agent", help="subagent id")
    how.add_argument("--session", action="store_true", help="work done directly in this session")
    how.add_argument("--unmeasured", action="store_true", help="usage cannot be read")
    q.add_argument("--actor", required=True, help="the skill, e.g. notella-transcribe")
    q.add_argument("--task", required=True, help="the stage, e.g. transcribe")
    q.add_argument("--pages", help="comma-separated page ids")
    q.add_argument("--date", help="YYYY-MM-DD a synthesis covers; for a week or month, its first day")
    q.add_argument("--project-slug")
    q.add_argument("--run", help="free label for a batch")
    q.add_argument("--alias", help="model alias asked for")
    q.add_argument("--model", help="only with --unmeasured")
    q.add_argument("--since", help="ignore requests before this time")
    q.add_argument("--session-id")
    q.add_argument("--status", default="complete", choices=["complete", "error"])
    q = sub.add_parser("check")
    q.set_defaults(fn=cmd_check)
    q.add_argument("--session-id")
    q.add_argument("--since")
    sub.add_parser("selftest").set_defaults(fn=cmd_selftest)
    return p


def main_rows(argv):
    a = parser().parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    try:
        res = main_rows(sys.argv[1:])
    except UsageError as e:
        sys.exit(f"notella_usage: {e}")
    if isinstance(res, str):
        print(res)
    else:
        for r in res:
            print(json.dumps(r, ensure_ascii=False))
        if not res:
            print("nothing to log" if sys.argv[1] == "log" else "every subagent run is logged", file=sys.stderr)
