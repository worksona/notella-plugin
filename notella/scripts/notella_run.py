#!/usr/bin/env python3
"""What notella-run decides by rule. Calls no model. Stdlib only, Python 3.9+.

  start                    take the run lock, print the run's start time
  plan [flags]             what to do next, read from the files (writes nothing)
  stubs --pages A,B        empty drawing files for pages below the threshold
  advance [--pages A,B]    extracted, filed; duplicates and long-stuck pages are filed too
  fail --page ID --stage S --reason R    record a failed page stage
  review [--report]        the list of things only a person can settle
  verdict N WORD [--note]  record a person's answer to item N of that list
  finish                   record the run, release the lock
  init --owner --timezone  create an empty facility
  migrate [--apply]        bring an older facility to three phases and one config file
  validate                 check every file against the schema; fixes nothing
  selftest                 run the tests on a temporary facility

The facility is $NL_DIR, else ~/notella.
"""
import argparse, collections, datetime as dt, glob, hashlib, json, os, re, shutil, sys, tempfile
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import notella_images as img

ACTOR = "notella-run"
HARVESTER = ACTOR + "@0.1.0"
PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PHASES = ["read", "extracted", "filed"]      # being read; meaning and tasks taken out; finished
OLD_PHASES = {"intake": "read", "classified": "read", "transcribed": "read", "first-pass-done": "extracted",
              "enriched": "extracted", "indexed": "filed", "archived": "filed"}          # before 0.6
# The settings part of manifest.yaml. Before 0.6 it was a file of its own, cost-controls.yaml.
SETTINGS = ["budgets", "model_defaults", "skill_toggles", "per_task_caps", "doc_type_intensity", "skip_rules"]
OLD_SETTINGS = "cost-controls.yaml"
STEPS = ["read", "draw", "extract", "brief", "themes", "close"]
PHOTO = (".jpg", ".jpeg", ".heic", ".heif", ".png")
LOCK_MINUTES = 120
STUCK_HOURS, STUCK_ERRORS = 168, 3
REFRESH_DAYS, MIN_PAGES = 30, 10
COMMIT_MIN_DAYS, COMMIT_MAX_DAYS = 14, 90    # older than 90 is a backlog, as in the app
# stage: (step, skill, model key, rough list price per unit from the December trials)
# A subagent costs about this much however little it is given (measured 2026-12-27).
START_UP = {"sonnet": .40, "haiku": .15}

STAGES = {
    "intake": ("read", "notella-read", "intake_page_metadata", .03),
    "classify": ("read", "notella-read", "classify", .08),
    "orientation-check": ("read", "notella-read", "orientation_check", .05),
    "transcribe": ("read", "notella-read", "transcribe", .13),
    "metadata": ("read", "notella-read", "metadata", .02),
    "diagram": ("draw", "notella-drawings", "diagram", .11),
    "sketch": ("draw", "notella-drawings", "sketch", .11),
    "diagram+sketch": ("draw", "notella-drawings", "diagram", .13),
    "composition": ("draw", "notella-composition", "composition", .02),
    "first-pass": ("extract", "notella-extract", "first_pass", .20),
    "actions": ("extract", "notella-extract", "actions", .09),
    "daily": ("brief", "notella-brief", "daily_synthesis", .55),
    "weekly": ("brief", "notella-brief", "weekly_synthesis", 1.35),
    "themes": ("themes", "notella-themes", "themes", 2.0),
    "principles": ("themes", "notella-themes", "principles", 1.6),
    "models": ("themes", "notella-themes", "models", 2.5),
    "monthly": ("themes", "notella-themes", "monthly_synthesis", 2.0),
}
# per million tokens: input, output, cache read. Rough check only; the app's Status screen has the exact table.
PRICE = {"haiku": (.1, .5, .01), "sonnet": (2, 10, .1), "opus": (4, 20, .2), "fable": (8, 40, .2)}
WORDS = ["done", "drop", "carry", "wrong"]
EXTRA = {"principle": ["pin"], "model": ["pin", "promote", "demote", "merge", "borrowed-from"]}


class RunError(Exception):
    pass


# ---------------------------------------------------------------- small helpers
def now():
    return dt.datetime.now(dt.timezone.utc)


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def when(v):
    """A timestamp or a plain date, as an aware datetime. None if it is neither."""
    if not isinstance(v, str):
        return None
    try:
        t = dt.datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def text_id(text):
    norm = re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    h = 0x811c9dc5
    for c in norm.encode("utf-8"):
        h = ((h ^ c) * 16777619) % 2**32
    return format(h, "08x")


def rows(path):
    return img.read_ndjson(path) if os.path.isfile(path) else []


def dicts(v):
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def simple_yaml(text):
    """Nested `key: value` maps by indentation: all that the settings use."""
    root, stack = {}, []
    stack.append((-1, root))
    for line in (text or "").splitlines():
        line = re.sub(r"(^|\s)#.*$", "", line).rstrip()
        m = re.match(r"^( *)([\w.-]+):\s*(.*)$", line)
        if not m:
            continue
        depth, key, val = len(m.group(1)), m.group(2), m.group(3).strip("\"' ")
        while stack[-1][0] >= depth:
            stack.pop()
        if val == "":
            child = {}
            stack[-1][1][key] = child
            stack.append((depth, child))
        else:
            stack[-1][1][key] = val
    return root


def num(v, default):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def generated(d):
    return when((d or {}).get("generated_at")) or when((d or {}).get("synthesized_at"))


def week_of(d):
    y, w, _ = d.isocalendar()
    return "%04d-W%02d" % (y, w)


def week_days(week):
    monday = dt.date.fromisocalendar(int(week[:4]), int(week[6:]), 1)
    return monday, monday + dt.timedelta(days=6)


def month_end(month):
    y, m = int(month[:4]), int(month[5:7])
    return dt.date(y + m // 12, m % 12 + 1, 1) - dt.timedelta(days=1)


# ---------------------------------------------------------------- the facility
class Page:
    def __init__(self, fac, pid):
        self.fac, self.id = fac, pid
        self.dir = os.path.join(fac.root, "pages", pid)
        self.meta = img.read_text(os.path.join(self.dir, "meta.yaml")) or ""
        self.raw_phase = img.meta_field(self.meta, "phase")          # as written: may be an old name
        self.phase = OLD_PHASES.get(self.raw_phase, self.raw_phase)
        self.dup = img.meta_field(self.meta, "duplicate_of")
        self._j = {}

    def json(self, name):
        if name not in self._j:
            d = img.read_json(os.path.join(self.dir, name + ".json"))
            self._j[name] = d if isinstance(d, dict) else None
        return self._j[name]

    def has(self, name, since=None):
        p = os.path.join(self.dir, name + ".json")
        return os.path.isfile(p) and (since is None or os.path.getmtime(p) >= since.timestamp())

    def at_least(self, phase):
        return self.phase in PHASES and PHASES.index(self.phase) >= PHASES.index(phase)

    def asks(self, step):
        rp = (self.json("classify") or {}).get("route_plan")
        return step in rp if isinstance(rp, list) else bool(isinstance(rp, dict) and rp.get(step) is True)

    def mix(self, *keys):
        m = (self.json("classify") or {}).get("content_mix")
        return sum(num(m.get(k), 0) for k in keys) if isinstance(m, dict) else 0

    def date(self):
        cands = [(self.json("metadata") or {}).get("date"), (self.json("transcribe") or {}).get("extractedDate"),
                 img.meta_field(self.meta, "source_capture_time"), img.meta_field(self.meta, "ingested_at")]
        for v in cands:
            t = when(v)
            if t is None:
                continue
            if re.fullmatch(r"\d{4}-\d\d-\d\d", v.strip()) or t.time() == dt.time(0):
                return t.date()
            return t.astimezone(self.fac.tz).date()
        return None

    def projects(self):
        blk = img.meta_block(self.meta, "project_attributions")
        body = self.meta[blk[0]:blk[1]].split(":", 1)[1] if blk else ""
        items = re.findall(r"^\s*-\s+(.+?)\s*$", body, re.M) or re.split(r"[,\[\]\n]", body)
        return [x.strip(" \"'") for x in items if x.strip(" \"'[]")]

    def read_at(self):
        t = self.json("transcribe") or {}
        return max([x for x in (when(t.get(k)) for k in ("generated_at", "transcribed_at", "reprocessed_at")) if x],
                   default=None)

    def phase_stamp(self):
        """When it reached its phase, as written in phase_history, or None."""
        blk = img.meta_block(self.meta, "phase_history")
        m = re.search(r"^\s+%s:\s*[\"']?(\d{4}-\d\d-\d\d(?:[T ]\d\d:\d\d\S*?)?)[\"']?(\s|$)" % re.escape(self.raw_phase or "?"),
                      self.meta[blk[0]:blk[1]], re.M) if blk else None
        return m.group(1) if m else None

    def phase_since(self):
        stamp = self.phase_stamp()
        return when(stamp) if stamp else None

    def closed(self):
        """Its day was briefed before 0.6, when that was a phase (`archived`)."""
        return "archived" in (self.raw_phase, img.meta_field(self.meta, "phase_before"))

    def owed(self, daily):
        """Is this filed page missing from its day's brief (None if there is no brief)?"""
        if self.closed() or self.dup or self.phase != "filed" or not self.has("first-pass"):
            return False
        if daily is None:
            return True
        listed = daily.get("page_ids")
        if isinstance(listed, list) and self.id in listed:
            return False
        filed, made = self.phase_since(), generated(daily)
        return bool(filed and made and filed > made)

    def wants_actions(self):
        fp = self.json("first-pass") or {}
        n = len(fp.get("action_intelligence") or [])
        return (self.asks("action_decision") and self.fac.on("actions")
                and n >= num(self.fac.rule("actions", "min_first_pass_actions"), 2))

    def required(self):
        return ["transcribe", "composition", "metadata"] + (["diagram"] if self.asks("diagram_interpretation") else [])


class Facility:
    def __init__(self, root=None):
        self.root = os.path.abspath(os.path.expanduser(root or os.environ.get("NL_DIR") or "~/notella"))
        self.manifest = img.read_text(os.path.join(self.root, "manifest.yaml"))
        if self.manifest is None:
            raise RunError("no notella folder at %s; set NL_DIR, or run init" % self.root)
        m = re.search(r"^\s+timezone:\s*[\"']?([\w/+-]+)", self.manifest, re.M)
        try:
            self.tz = ZoneInfo(m.group(1)) if m else dt.timezone.utc
        except Exception:
            raise RunError("unknown timezone in manifest.yaml: %s" % m.group(1))
        old, new = simple_yaml(img.read_text(self.p(OLD_SETTINGS))), simple_yaml(self.manifest)
        self.costs = {k: new[k] if k in new else old.get(k, {}) for k in SETTINGS}
        self.state = img.read_json(self.p("state.json")) or {}
        self.pages = [Page(self, i) for i in img.list_page_ids(self.root)]

    def p(self, *a):
        return os.path.join(self.root, *a)

    def today(self):
        return now().astimezone(self.tz).date()

    def rule(self, a, b):
        return ((self.costs.get("skip_rules") or {}).get(a) or {}).get(b)

    def on(self, stage):
        return str((self.costs.get("skill_toggles") or {}).get(stage, "true")).lower() != "false"

    def model(self, key, over):
        m = over.get(key) or (self.costs.get("model_defaults") or {}).get(key)
        return m if m in PRICE else "sonnet"

    def files(self, folder, pat):
        """{name: json} for the dated files of a folder, oldest first."""
        out = {}
        for f in sorted(glob.glob(self.p(folder, "*.json"))):
            name = os.path.basename(f)[:-5]
            d = img.read_json(f)
            if re.fullmatch(pat, name) and isinstance(d, dict):
                out[name] = d
        return out

    def inbox(self):
        d = self.p("inbox")
        return sorted(f for f in os.listdir(d) if f.lower().endswith(PHOTO)) if os.path.isdir(d) else []

    def errors(self):
        """{(page, stage): [times]} from the pipeline log."""
        out = collections.defaultdict(list)
        for r in rows(self.p("logs", "pipeline.ndjson")):
            t = when(r.get("ts"))
            if r.get("status") == "error" and r.get("page_id") and t:
                out[(r["page_id"], r.get("artifact"))].append(t)
        return out

    def item_errors(self, since):
        """{(stage, item)} that failed in this run and are not pages."""
        return {(r.get("artifact"), r["item"]) for r in rows(self.p("logs", "pipeline.ndjson"))
                if r.get("status") == "error" and r.get("item") and since and (when(r.get("ts")) or since) > since}

    def snapshot(self):
        """Newest themes snapshot: (date, json)."""
        s = self.files("longitudinal/themes", r"\d{4}-\d\d-\d\d")
        if s:
            k = max(s)
            return dt.date.fromisoformat(k), s[k]
        d = img.read_json(self.p("longitudinal", "themes.json"))
        t = generated(d) if isinstance(d, dict) else None
        return (t.astimezone(self.tz).date(), d) if t else (None, None)

    def spent(self):
        day = month = 0.0
        today = self.today()
        for r in rows(self.p("logs", "llm-calls.ndjson")):
            t = when(r.get("through") or r.get("logged_at") or r.get("ts"))
            fam = next((f for f in PRICE if f in str(r.get("model"))), None)
            k = r.get("tokens")
            if not t or not fam or not isinstance(k, dict):
                continue
            d = t.astimezone(self.tz).date()
            if (d.year, d.month) != (today.year, today.month):
                continue
            i, o, c = PRICE[fam]

            def cost(x):
                hour = num(x.get("cache_creation_1h"), 0)
                return (num(x.get("input"), 0) * i + num(x.get("output"), 0) * o + num(x.get("cache_read"), 0) * c
                        + (num(x.get("cache_creation"), 0) - hour) * i * 1.25 + hour * i * 2) / 1e6
            usd = cost(k) + (4 * cost(k["long_prompt"]) if isinstance(k.get("long_prompt"), dict) else 0)
            month += usd
            day += usd if d == today else 0
        return day, month


# ---------------------------------------------------------------- one page's next stage
def gate(page):
    """pass, block, check or scan: the table in notella-read's orientation.md."""
    if img.needs_scan(page.fac.root, page.id):
        return "scan"
    q = (page.json("quality") or {}).get("orientation") or {}
    c = (page.json("classify") or {}).get("orientation")
    c = c if isinstance(c, dict) else {}
    conf = num(c.get("confidence"), 0)
    turned = bool(num(c.get("rotate"), 0)) or c.get("flip", "none") not in ("none", None)
    status = q.get("status")
    if status == "ok" and "review-cleared" in str(q.get("sources")):
        return "pass"
    if c and turned and conf >= .4:
        return "block"
    if c.get("checked_by"):
        return "pass" if conf >= .7 else "block"
    if status == "ok":
        return "pass"
    if status == "suspected" and q.get("suggested"):
        return "block"
    if status == "fixed" and c and conf >= .7:
        fixed = img.parse_orientation_fix(page.meta) or {}
        t = when(fixed.get("applied_at"))
        if t and os.path.getmtime(os.path.join(page.dir, "classify.json")) >= t.timestamp():
            return "pass"
    return "check"


def drawings(page, fresh):
    """(stages to run, stubs to write)."""
    run, stub = [], []
    for kind, step, val, limit in (
            ("diagram", "diagram_interpretation", page.mix("diagram"),
             num(page.fac.rule("diagram", "min_content_mix_diagram"), 15)),
            ("sketch", "sketch_interpretation", page.mix("diagram", "symbolic"),
             num(page.fac.rule("sketch", "min_content_mix_diagram_plus_symbolic"), 10))):
        if not page.asks(step) or page.has(kind, fresh):
            continue
        if page.fac.on(kind) and val >= limit:
            run.append(kind)
        elif not page.has(kind):
            stub.append(kind)
    return run, stub


def next_stage(page, redo, failed):
    """The one stage this page needs now, from the files it has. Stages of a page never run side by
    side: each holds the page lock. `failed` is the set of stages that failed in this run."""
    if page.dup:
        return "file-duplicate" if page.phase != "filed" else None

    def todo(name):
        return not page.has(name, redo)
    if page.phase == "read" or (redo and page.phase in PHASES):
        if todo("classify"):
            return "classify"
        if todo("transcribe"):
            return {"pass": "transcribe", "scan": "scan", "check": "orientation-check", "block": "blocked"}[gate(page)]
        if todo("metadata"):
            return "metadata"
        run, stub = drawings(page, redo)
        if "sketch" in run and "sketch" in failed:      # best-effort: never holds a page up
            run.remove("sketch")
        if stub:
            return "stubs"
        if run:
            return "+".join(run)
        if todo("composition"):
            return "composition"
        if todo("first-pass"):
            return "first-pass"
        if page.phase == "read":
            return "advance"                             # first-pass written, phase not moved
        if page.wants_actions() and todo("actions"):
            return "actions"
        return None if page.phase == "filed" else "advance"
    if page.phase == "extracted":
        return "actions" if page.wants_actions() and not page.has("actions") else "advance"
    return None


# the order of a page's stages: pages nearest the end go first
ORDER = ["classify", "scan", "orientation-check", "blocked", "transcribe", "metadata", "stubs", "diagram", "sketch",
         "composition", "first-pass", "actions", "advance", "file-duplicate"]


def failures(page, stage, errs):
    """(times this stage failed since the page entered its phase, was the first over a week ago?)"""
    since = page.phase_since()
    ts = [t for t in errs.get((page.id, stage), []) if since is None or t > since]
    return len(ts), bool(ts) and (now() - min(ts)).total_seconds() > STUCK_HOURS * 3600


# ---------------------------------------------------------------- the plan
def ids(v):
    return [x for x in re.split(r"[,\s]+", v or "") if x]


def make_plan(fac, a):
    since = when(a.since) if a.since else None
    if (a.redo or a.rebuild_briefs) and not since:
        if a.dry_run:
            since = now()
        else:
            raise RunError("--redo and --rebuild-briefs need --since (the time printed by start), or --dry-run")
    known = {p.id for p in fac.pages}
    batch, redo = ids(a.pages), ids(a.redo)
    unknown = [x for x in batch + redo if x not in known]
    if unknown:
        raise RunError("no such page: " + ", ".join(unknown))
    over = {}
    for m in a.model_override or []:
        k, _, v = m.partition("=")
        if v not in PRICE:
            raise RunError("--model-override takes stage=%s" % "|".join(PRICE))
        over[STAGES[k][2] if k in STAGES else k] = v
    for flag, key in (("weekly", "weekly_synthesis"), ("themes", "themes"),
                      ("principles", "principles"), ("models", "models"), ("monthly", "monthly_synthesis")):
        if not fac.on(key):                            # switched off in manifest.yaml
            setattr(a, "skip_" + flag, True)
    today, errs, bad = fac.today(), fac.errors(), fac.item_errors(since)
    wanted = [a.only] if a.only else STEPS
    notes, jobs, page_jobs = [], [], collections.OrderedDict()
    failed_now = collections.defaultdict(set)
    if since:
        for (pid, stage), ts in errs.items():
            if any(t >= since for t in ts):
                failed_now[pid].add(stage)

    # ---- pages
    inbox = fac.inbox()
    status = {}
    for p in fac.pages:
        redo_t = since if p.id in redo else None
        s = next_stage(p, redo_t, failed_now[p.id])
        if s is None:
            continue
        stage = s.split("+")[0]
        times, long = failures(p, stage, errs)
        if stage in failed_now[p.id]:
            status[p.id] = ("failed", s)
        elif times >= STUCK_ERRORS:
            status[p.id] = ("file-stuck" if long else "stuck", s)
        else:
            status[p.id] = ("blocked" if s == "blocked" else "ready", s)
    movable = [p for p in fac.pages if status.get(p.id, ("",))[0] == "ready"]
    order = sorted(movable, key=lambda p: (-ORDER.index(status[p.id][1].split("+")[0]), p.id))
    if batch:
        take = {x for x in batch + redo}
    else:
        free = {"advance", "file-duplicate"}
        paid = [p.id for p in order if status[p.id][1] not in free]
        take = set(paid[:a.max_pages]) | {p.id for p in order if status[p.id][1] in free} | set(redo)
    waiting_cap = [p.id for p in order if p.id not in take]
    for p in order:
        if p.id not in take:
            continue
        s = status[p.id][1]
        step = {"scan": "read", "stubs": "draw", "advance": "extract", "file-duplicate": "close"}.get(s) \
            or STAGES[s][0]
        if step in wanted:
            page_jobs.setdefault(s, []).append(p.id)

    free_work = {k: page_jobs.pop(k) for k in ("scan", "stubs", "advance", "file-duplicate") if k in page_jobs}
    arch = [i for i, v in status.items() if v[0] == "file-stuck"]
    if arch and "close" in wanted:
        free_work["file-stuck"] = arch
    pages_busy = bool(page_jobs) or any(k in free_work for k in ("scan", "stubs", "advance"))
    inbox = [x for x in inbox if ("intake", x) not in bad]
    if inbox and "read" in wanted and not batch and not redo:
        jobs.append(job(fac, over, "intake", inbox, units=len(inbox)))
    else:
        for s, pids in page_jobs.items():
            jobs.append(job(fac, over, s, pids, reprocess=bool(redo and set(pids) <= set(redo))))

    # ---- briefs
    briefs = brief_jobs(fac, a, since, status, take, today, notes) if "brief" in wanted else []
    for i, (s, t, _) in enumerate(briefs):
        if (s, t) in bad:                                 # each brief reads the one before
            notes.append("%s %s failed in this run, so it and the briefs after it wait" % (s, t))
            briefs = briefs[:i]
            break
    ledgers = ledgers_behind(fac)
    longs = theme_jobs(fac, a, today, notes, bool(briefs)) if "themes" in wanted and not a.skip_synthesis else []

    longs = [x for x in longs if (x[0], x[1]) not in bad]
    pages_next = bool(jobs) or pages_busy
    later = []
    if briefs:
        (later if pages_next else jobs).extend(job(fac, over, s, [t], reprocess=r) for s, t, r in briefs)
    before = pages_next or briefs
    if longs:
        if ledgers and not before:
            free_work["ledgers"] = ledgers
        first = not before and "ledgers" not in free_work
        for i, (s, t, why) in enumerate(longs):
            (jobs if first and i == 0 else later).append(job(fac, over, s, [t], why=why))
    if ledgers and not before and "close" in wanted:
        free_work["ledgers"] = ledgers

    # ---- cost
    rest = sum(remaining(fac, p, status[p.id][1]) for p in order if p.id in take)
    planned = [j for j in jobs + later if j["step"] in ("brief", "themes")]
    dates = {p.date() for p in order if p.id in take} if "brief" in wanted and not a.skip_synthesis else set()
    dailies = {t for s, t, _ in briefs if s == "daily"}
    extra = len({str(d) for d in dates if d and d < today} - dailies) * STAGES["daily"][3]
    est = rest + sum(j["estimate_usd"] for j in planned) + extra + len(inbox if not batch and not redo else []) * .75
    listed = sum(j["estimate_usd"] for j in jobs + later)
    est = max(est, listed)
    day, month = fac.spent()
    b = fac.costs.get("budgets") or {}
    cap, mcap = num(b.get("daily_usd"), None), num(b.get("monthly_usd"), None)
    fits = (cap is None or day + est <= cap) and (mcap is None or month + est <= mcap)
    if not fits and b.get("on_breach") == "hard" and (jobs or later):
        notes.append("over budget and on_breach is hard: no model work is offered. Lower --max-pages, skip a step, "
                     "or raise the cap in manifest.yaml")
        jobs, later = [], []
    needs = person_list(fac, status, a, today)
    return {
        "facility": fac.root, "today": str(today), "pages_total": len(fac.pages),
        "batch": sorted(take & {p.id for p in order}), "next": jobs, "free": free_work, "later": later,
        "over_the_page_limit": waiting_cap, "unlisted_usd": round(est - listed, 2) if jobs or later else 0,
        "failed_this_run": sorted(i for i, v in status.items() if v[0] == "failed"),
        "needs_a_person": needs, "notes": notes,
        "estimate_usd": round(est, 2),
        "budget": {"spent_today_usd": round(day, 2), "daily_cap_usd": cap, "spent_this_month_usd": round(month, 2),
                   "monthly_cap_usd": mcap, "fits": fits, "on_breach": b.get("on_breach", "warn")},
        "nothing_to_do": not (jobs or later or free_work),
    }


def job(fac, over, stage, items, units=None, reprocess=False, why=None):
    step, skill, key, usd = STAGES[stage]
    n = units or len(items)
    out = {"step": step, "skill": skill, "stage": stage, "model": fac.model(key, over), "items": items,
           "estimate_usd": round(max(usd * n, START_UP.get(fac.model(key, over), 0) * -(-n // 8)), 2)}
    if reprocess:
        out["reprocess"] = True
    if why:
        out["why"] = why
    return out


def remaining(fac, page, stage):
    """Rough price of the stages this page still has ahead of it."""
    line = ["classify", "transcribe", "metadata", "diagram", "composition", "first-pass", "actions"]
    here = {"scan": "transcribe", "orientation-check": "transcribe", "stubs": "composition", "sketch": "diagram",
            "diagram+sketch": "diagram"}.get(stage, stage)
    return sum(STAGES[s][3] for s in line[line.index(here):]) if here in line else 0


def brief_facts(fac):
    """Dailies and weeklies on disk, and the counted pages by date."""
    by = collections.defaultdict(list)
    for p in fac.pages:
        if not p.dup and p.phase == "filed":
            d = p.date()
            if d:
                by[d].append(p)
    return by, fac.files("daily", r"\d{4}-\d\d-\d\d"), fac.files("weekly", r"\d{4}-W\d\d")


def reread(pages, since):
    return [p.id for p in pages if since and p.read_at() and p.read_at() > since]


def brief_jobs(fac, a, since, status, take, today, notes):
    if a.skip_synthesis or not fac.on("daily_synthesis"):
        return []
    by, dailies, weeklies = brief_facts(fac)
    lo = hi = None
    if a.rebuild_briefs:
        m = re.fullmatch(r"(\d{4}-\d\d-\d\d)\.\.(\d{4}-\d\d-\d\d)", a.rebuild_briefs)
        if not m:
            raise RunError("--rebuild-briefs takes FROM..TO, two dates")
        lo, hi = (dt.date.fromisoformat(x) for x in m.groups())
    redone = {p.date() for p in fac.pages if p.id in ids(a.redo)}
    coming = {p.date() for p in fac.pages if p.id in take and status.get(p.id, ("",))[0] == "ready"
              and status[p.id][1] not in ("file-duplicate",) and p.phase != "filed"}
    due = {}
    for d, pages in sorted(by.items()):
        if d >= today:
            continue
        have = dailies.get(str(d))
        new = [p.id for p in pages if p.owed(have)]
        if d in coming:
            notes.append("daily %s waits for pages still being read" % d)
        elif have is None and new:
            due[d] = False
        elif have is not None:
            made = generated(have)
            asked = (lo and lo <= d <= hi) or d in redone
            if new or (asked and reread(pages, made)):
                due[d] = True
    weeks = {}
    if not a.skip_weekly:
        days = {dt.date.fromisoformat(x) for x in dailies} | set(due)
        for w in sorted({week_of(d) for d in days}):
            mon, sun = week_days(w)
            if sun >= today:
                continue
            in_week = [d for d in days if mon <= d <= sun]
            have = weeklies.get(w)
            if have is None:
                weeks[w] = False
                continue
            made = generated(have)
            newer = [d for d in in_week if str(d) in dailies and made and generated(dailies[str(d)])
                     and generated(dailies[str(d)]) > made]
            this_run = [d for d in newer if since and generated(dailies[str(d)]) >= since]
            asked = lo and lo <= sun and mon <= hi
            if [d for d in in_week if d in due] or this_run or (newer and asked):
                weeks[w] = True
        if a.catch_up_weeks is not None:
            keep = set(sorted(weeks)[-a.catch_up_weeks:] if a.catch_up_weeks else [])
            weeks = {w: r for w, r in weeks.items() if w in keep}
    out = [(d, "daily", str(d), r) for d, r in due.items()] + \
          [(week_days(w)[1], "weekly", w, r) for w, r in weeks.items()]
    # a week's dailies, then its weekly, then the next week
    return [(s, t, r) for _, s, t, r in sorted(out, key=lambda x: (x[0], x[1]))]


def monthly_state(fac, today):
    """(month due or None, older closed months with a weekly and no brief)."""
    have = fac.files("monthly", r"\d{4}-\d\d")
    months = set()
    for w in fac.files("weekly", r"\d{4}-W\d\d"):
        for d in week_days(w):
            months.add("%04d-%02d" % (d.year, d.month))
    dated = {("%04d-%02d" % (p.date().year, p.date().month)) for p in fac.pages if p.date()}
    missing = sorted(m for m in months & dated if month_end(m) < today and m not in have)
    prev = today.replace(day=1) - dt.timedelta(days=1)
    last = "%04d-%02d" % (prev.year, prev.month)
    return (last if last in missing else None), [m for m in missing if m != last]


def theme_jobs(fac, a, today, notes, briefs_due):
    out = []
    pages = [p for p in fac.pages if not p.dup and p.phase == "filed"]
    if len(pages) < MIN_PAGES:
        notes.append("themes need %d filed pages; there are %d" % (MIN_PAGES, len(pages)))
        return out
    day, snap = fac.snapshot()
    made = generated(snap)
    fresh_pages = [t for t in [p.read_at() for p in pages] if t]
    fresh = fresh_pages + [t for t in (generated(d) for d in fac.files("daily", r"\d{4}-\d\d-\d\d").values()) if t]
    new = briefs_due or not made or any(t > made for t in fresh)
    month, _ = monthly_state(fac, today)
    month = None if a.skip_monthly else month
    close = month_end(month) if month else None
    why = None
    if a.skip_themes:
        pass
    elif a.themes_now and not (a.since and made and made >= when(a.since)):
        why = "--themes-now"
    elif made is None:
        why = "no snapshot yet"
    elif month and day <= close:
        why = "%s has closed" % month
    elif (today - day).days > REFRESH_DAYS and new:
        why = "last refresh %s" % day
    elif (today - day).days > REFRESH_DAYS:
        notes.append("themes: last refresh %s, but no page or brief is newer" % day)
    if why:
        out.append(("themes", str(today), why))
    def record(name, prev_name, prev_made, prev_runs):
        d = img.read_json(fac.p("longitudinal", name + ".json"))
        t = generated(d) if isinstance(d, dict) else None
        if t is None:
            return t, "no %s.json yet" % name
        if prev_runs or (prev_made and prev_made > t):
            return t, "%s are newer" % prev_name
        if (now() - t).days > REFRESH_DAYS and any(x > t for x in fresh):
            return t, "last refresh %s" % t.date()
        return t, None
    pt, pwhy = record("principles", "themes", made, bool(why))
    if a.skip_principles:
        pwhy = None
    if pwhy:
        out.append(("principles", str(today), pwhy))
    _, mwhy = record("models", "principles", pt, bool(pwhy))
    if mwhy and not (a.skip_models or a.skip_principles):
        out.append(("models", str(today), mwhy))
    if month:
        if why or day > close:
            out.append(("monthly", month, "closed, no brief"))
        else:
            notes.append("monthly %s waits: the themes snapshot is older than the month's end" % month)
    return out


def ledgers_behind(fac):
    """Why the ledgers need a rebuild, or None."""
    led = [fac.p("longitudinal", n + ".ndjson") for n in ("decisions", "commitments", "people")]
    if not all(os.path.isfile(f) for f in led):
        return "a ledger is missing" if fac.pages else None
    built = min(os.path.getmtime(f) for f in led)
    src = glob.glob(fac.p("daily", "*.json")) + [fac.p("longitudinal", "verdicts.ndjson")] + \
        [os.path.join(p.dir, n) for p in fac.pages for n in ("actions.json", "metadata.json", "transcribe.json")]
    n = sum(1 for f in src if os.path.isfile(f) and os.path.getmtime(f) > built)
    return "%d source file%s newer" % (n, " is" if n == 1 else "s are") if n else None


def person_list(fac, status, a, today):
    """Things Run found and will not settle alone."""
    by, dailies, weeklies = brief_facts(fac)
    out = collections.OrderedDict()
    out["blocked: which way up?"] = sorted(i for i, v in status.items() if v[0] == "blocked")
    out["stuck after %d failures" % STUCK_ERRORS] = sorted(
        "%s (%s)" % (i, v[1]) for i, v in status.items() if v[0] == "stuck")
    late = [p.id for p in fac.pages if not p.dup and p.at_least("extracted")
            and [r for r in p.required() + ["first-pass"] if not p.has(r)]]
    out["files missing on finished pages (repair with --redo)"] = late
    old = [str(d) for d, pages in sorted(by.items()) if str(d) in dailies
           and reread([p for p in pages if not p.owed(dailies[str(d)])], generated(dailies[str(d)]))]
    out["dailies written before their pages were read again (--rebuild-briefs)"] = old
    out["old days without a daily"] = [
        str(d) for d, pages in sorted(by.items()) if d < today and str(d) not in dailies
        and not [p for p in pages if p.owed(None)]]
    stale = []
    for w, j in weeklies.items():
        mon, sun = week_days(w)
        made = generated(j)
        if made and any(mon <= dt.date.fromisoformat(d) <= sun and (generated(x) or made) > made
                        for d, x in dailies.items()):
            stale.append(w)
    out["weeklies older than one of their dailies (--rebuild-briefs)"] = stale
    short = []
    for w, j in weeklies.items():
        days = (j.get("dates_covered") or j.get("dates")) if isinstance(j, dict) else None
        if isinstance(days, list) and days and all(isinstance(x, str) and re.match(r"\d{4}-\d\d-\d\d$", x) for x in days):
            mon, sun = week_days(w)
            miss = [d for d in dailies if mon <= dt.date.fromisoformat(d) <= sun and d not in days]
            if miss and (w not in stale or not [d for d in days if str(mon) <= d <= str(sun)]):
                inside = [d for d in days if str(mon) <= d <= str(sun)]
                short.append("%s (without %s)" % (w, ", ".join(sorted(miss))) if inside
                             else "%s (is about %s to %s, another week)" % (w, min(days), max(days)))
    out["weeklies that miss days or are filed under another week"] = short
    out["closed months without a brief (ask notella-themes for one)"] = monthly_state(fac, today)[1]
    odd = [f for f in (os.listdir(fac.p("inbox")) if os.path.isdir(fac.p("inbox")) else [])
           if not f.startswith((".", "_")) and not f.lower().endswith(PHOTO)]
    out["inbox files that are not photos"] = sorted(odd)
    return {k: v for k, v in out.items() if v}


def show(plan):
    b = plan["budget"]
    say = lambda v: ", ".join(v[:8]) + (" … and %d more" % (len(v) - 8) if len(v) > 8 else "")
    print("Notella plan, %s (%s, %d pages)" % (plan["today"], plan["facility"], plan["pages_total"]))
    for title, key in (("Now", "next"), ("After that", "later")):
        if plan[key]:
            print("\n%s:" % title)
        for j in plan[key]:
            print("  %-8s %-26s %-17s %-7s %s%s%s  ~$%.2f" % (
                j["step"], j["skill"], j["stage"], j["model"], say(j["items"]),
                " (reprocess)" if j.get("reprocess") else "", " — " + j["why"] if j.get("why") else "",
                j["estimate_usd"]))
    if plan["free"]:
        print("\nWithout a model:")
        for k, v in plan["free"].items():
            print("  %-18s %s" % (k, v if isinstance(v, str) else say(v)))
    if plan["nothing_to_do"]:
        print("\nNothing to do.")
    if plan["over_the_page_limit"]:
        print("\nLeft for a later run (page limit): %d" % len(plan["over_the_page_limit"]))
    if plan["failed_this_run"]:
        print("\nFailed in this run: " + say(plan["failed_this_run"]))
    if plan["needs_a_person"]:
        print("\nNeeds a person:")
        for k, v in plan["needs_a_person"].items():
            print("  %s: %d — %s" % (k, len(v), say(v)))
    for n in plan["notes"]:
        print("\nNote: " + n)
    cap = lambda c: "$%g" % c if c is not None else "no cap"
    if plan["unlisted_usd"] >= .01:
        print("\nThe pages will also need their later stages and a brief: about $%.2f, listed as they come up."
              % plan["unlisted_usd"])
    print("\nAbout $%.2f in all at list price. Spent today $%.2f of %s, this month $%.2f of %s.%s" % (
        plan["estimate_usd"], b["spent_today_usd"], cap(b["daily_cap_usd"]), b["spent_this_month_usd"],
        cap(b["monthly_cap_usd"]), "" if b["fits"] else " OVER THE CAP (on_breach: %s)." % b["on_breach"]))


# ---------------------------------------------------------------- writes
def event(root, kind, page_id, evidence, seed, t=None):
    t = t or now()
    day = t.strftime("%Y-%m-%d")
    eid = "%s-%s-%s" % (kind, day, seed)
    path = os.path.join(root, "events", day, eid + ".json")
    if os.path.exists(path):
        return None
    ev = {"id": eid, "kind": kind, "timestamp": iso(t), "page_id": page_id, "entry_id": None, "project_slug": None,
          "evidence": evidence, "ingested_at": iso(now()), "harvester_version": HARVESTER}
    img.atomic_write_json(path, ev)
    img.append_line(os.path.join(root, "events", day + ".jsonl"), ev)
    return eid


class lock:
    def __init__(self, fac, *path):
        self.f = fac.p("locks", *path)

    def __enter__(self):
        os.makedirs(os.path.dirname(self.f), exist_ok=True)
        if os.path.exists(self.f) and now().timestamp() - os.path.getmtime(self.f) > 300:
            os.remove(self.f)                      # past its 5-minute life
        try:
            fd = os.open(self.f, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise RunError("locked: " + self.f)
        with os.fdopen(fd, "w") as fh:
            json.dump({"actor": ACTOR, "acquired": iso(now()), "ttl_seconds": 300}, fh)

    def __exit__(self, *_):
        if os.path.exists(self.f):
            os.remove(self.f)


def set_phase(fac, page, to, evidence):
    with lock(fac, "pages", page.id + ".lock"):
        path = os.path.join(page.dir, "meta.yaml")
        text, t = img.read_text(path), now()
        if img.meta_field(text, "phase") != page.raw_phase:
            raise RunError("%s changed phase meanwhile" % page.id)
        text = re.sub(r"^phase:.*$", "phase: " + to, text, count=1, flags=re.M)
        blk = img.meta_block(text, "phase_history")
        line = "  %s: %s\n" % (to, iso(t))
        if not blk:
            text = img.set_meta_block(text, "phase_history", "phase_history:\n" + line)
        else:
            body = text[blk[0]:blk[1]]
            if re.match(r"phase_history:[ \t]*\{", body):
                body = re.sub(r"\{\s*\}", "", body) if re.search(r"\{\s*\}", body) else None
                if body is None:
                    raise RunError("%s: phase_history is written on one line; not touched" % page.id)
            body = re.sub(r"^\s+%s:.*\n" % re.escape(to), "", body, flags=re.M)
            text = text[:blk[0]] + body.rstrip("\n") + "\n" + line + text[blk[1]:]
        img.atomic_write_bytes(path, text.encode("utf-8"))
    kind = "page." + to
    seed = hashlib.sha256(("%s|%s|%s" % (page.id, kind, t.strftime("%Y-%m-%d"))).encode()).hexdigest()[:6]
    event(fac.root, kind, page.id, dict(evidence, **{"from": page.raw_phase}), seed, t)
    page.raw_phase, page.phase, page.meta = to, to, text


def cmd_advance(fac, a):
    only, errs = set(ids(a.pages)), fac.errors()
    done = collections.defaultdict(list)
    for p in fac.pages:
        if only and p.id not in only:
            continue
        try:
            if p.dup:
                if p.phase != "filed":
                    set_phase(fac, p, "filed", {"duplicate_of": p.dup})
                    done["filed as duplicate"].append(p.id)
                continue
            stage = next_stage(p, None, set()) or ""
            if p.phase == "read" and stage == "advance":
                set_phase(fac, p, "extracted", {})
            if p.phase == "extracted":
                missing = [r for r in p.required() + ["first-pass"] if not p.has(r)]
                if p.wants_actions() and not p.has("actions"):
                    missing.append("actions")
                if missing:
                    done["not ready"].append("%s (%s)" % (p.id, ", ".join(missing)))
                else:
                    set_phase(fac, p, "filed", {"date": str(p.date()), "artifacts": [
                        r for r in p.required() + ["sketch", "first-pass", "actions"] if p.has(r)]})
                    done["filed"].append(p.id)
                    continue
            if a.stuck:
                s = stage.split("+")[0]
                n, long = failures(p, s, errs)
                if n >= STUCK_ERRORS and long:
                    set_phase(fac, p, "filed", {"stuck": True, "stage": s, "failures": n})
                    done["filed as stuck"].append(p.id)
        except RunError as e:
            done["error"].append(str(e))
    return done


def cmd_stubs(fac, a):
    done = []
    only = set(ids(a.pages))
    for p in fac.pages:
        if p.id not in only or not p.has("transcribe"):
            continue
        for kind in drawings(p, None)[1]:
            why = "switched off in manifest.yaml" if not fac.on(kind) else "skipped: too little drawn on the page"
            d = {"schema_version": "0.1.0", kind + "_count": 0}
            d.update({"nodes": [], "edges": [], "layout_semantics": why, "utility_statement": "",
                      "actionability_score": 0, "ambiguities": []} if kind == "diagram"
                     else {"sketches": [], "ambiguities": [why]})
            d.update({"stub": True, "page_id": p.id, "model": None, "generated_at": iso(now())})
            with lock(fac, "pages", p.id + ".lock"):
                img.atomic_write_json(os.path.join(p.dir, kind + ".json"), d)
            img.append_line(fac.p("logs", "pipeline.ndjson"), {"ts": iso(now()), "actor": ACTOR, "page_id": p.id,
                                                               "artifact": kind, "status": "written-stub"})
            done.append("%s %s" % (p.id, kind))
    return done


RUN_LOCK = ("locks", "orchestrator.lock")            # the old orchestrator's lock, so the two exclude each other


def cmd_start(fac, a):
    path = fac.p(*RUN_LOCK)
    if os.path.exists(path) and not a.force:
        age = (now().timestamp() - os.path.getmtime(path)) / 60
        if age < LOCK_MINUTES:
            raise RunError("another run is active (lock touched %d minutes ago): %s" % (age, path))
    t = iso(now())
    img.atomic_write_json(path, {"actor": ACTOR, "acquired": t, "ttl_seconds": LOCK_MINUTES * 60})
    return t


def cmd_finish(fac, a):
    path = fac.p(*RUN_LOCK)
    held = img.read_json(path) or {}
    if held.get("acquired") != a.since:
        raise RunError("this run does not hold the lock; nothing recorded")
    try:
        summary = json.loads(a.summary) if a.summary else {}
    except ValueError:
        raise RunError("--summary must be a JSON object")
    with lock(fac, "state.json.lock"):
        st = img.read_json(fac.p("state.json")) or {}
        st["last_orchestrator_run"] = iso(now())       # a plain timestamp: the app reads its date
        phases = dict(collections.Counter(p.phase for p in fac.pages))
        c = st.setdefault("counters", {})
        c["pages_total"], c["pages_by_phase"] = len(fac.pages), phases
        img.atomic_write_json(fac.p("state.json"), st)
    img.append_line(fac.p("logs", "activity.ndjson"),
                    {"ts": iso(now()), "actor": ACTOR, "event": "orchestrator.run", "started": a.since,
                     "flags": a.flags or "", **summary})
    os.remove(path)


# ---------------------------------------------------------------- review
def verdict_state(fac):
    latest = {}
    for r in rows(fac.p("longitudinal", "verdicts.ndjson")):
        if r.get("target_id"):
            k = (r.get("target_kind"), str(r["target_id"]))
            if k not in latest or str(r.get("ts")) >= str(latest[k].get("ts")):
                latest[k] = r
    return latest


def text_of(x, *keys):
    if isinstance(x, str):
        return x
    return next((x[k] for k in keys if isinstance(x.get(k), str) and x[k]), None) if isinstance(x, dict) else None


def review_items(fac, day):
    """Every open item, as groups in the order they are shown."""
    groups, notes = collections.OrderedDict(), []

    def add(kind, tid, text, source, ref, group=None):
        groups.setdefault(group or kind, []).append(
            {"kind": kind, "id": str(tid), "text": re.sub(r"\s+", " ", text).strip(), "source": source, "ref": ref})
    age = lambda d: (day - d).days
    dailies = {k: v for k, v in fac.files("daily", r"\d{4}-\d\d-\d\d").items() if k < str(day)}
    if dailies:
        last = max(dailies)
        b, ref = dailies[last], "daily/%s.json" % last
        for i, w in enumerate(b.get("watch_tomorrow") or []):
            t = text_of(w, "item", "text", "watch")
            if t:
                add("watch", text_id(t), t, "daily/" + last, "%s#watch_tomorrow[%d]" % (ref, i))
        parked = (b.get("parked") or {}).get("unresolved_questions") or []
        for where, i, q in [("", i, q) for i, q in enumerate(b.get("unresolved_questions") or [])] + \
                           [("parked.", i, q) for i, q in enumerate(parked)]:
            t = text_of(q, "question", "text", "item")
            q = q if isinstance(q, dict) else {}
            if not t or q.get("status") in ("resolved", "dropped"):
                continue
            s = when(q.get("carried_since") or last)
            s = s.date() if s else dt.date.fromisoformat(last)
            if age(s) >= 3:
                add("question", text_id(t), t, "carried since %s (%d days)" % (s, age(s)),
                    "%s#%sunresolved_questions[%d]" % (ref, where, i))
    else:
        notes.append("no earlier daily brief, so no watch items or questions")
    led, old = rows(fac.p("longitudinal", "commitments.ndjson")), 0
    if not led:
        notes.append("the commitments ledger has not been built")
    for r in sorted(led, key=lambda r: str(r.get("source_date"))):
        s, t = when(r.get("source_date")), r.get("task") or r.get("description")
        if not s or not t or r.get("state") not in ("proposed", "owner_confirmed", "in_progress"):
            continue
        n = age(s.date())
        if n <= COMMIT_MIN_DAYS:
            continue
        who = [o for o in r.get("owner_candidates") or [] if isinstance(o, str)]
        tid = r.get("task_id") or text_id(t)
        add("commitment", tid, t, "%s %s%s (%d days)" % ("confirmed" if r["state"] == "owner_confirmed" else r["state"],
            str(s.date()), ", owner " + ", ".join(who) if who else "", n), "longitudinal/commitments.ndjson#" + tid,
            "backlog" if n > COMMIT_MAX_DAYS else None)
    weeklies = {w: d for w, d in fac.files("weekly", r"\d{4}-W\d\d").items() if week_days(w)[1] < day}
    focused = [w for w in sorted(weeklies) if weeklies[w].get("suggested_focus")]
    if focused:
        w = focused[-1]
        scored = {str(c.get("focus")).lower() for later, d in weeklies.items() if later > w
                  for c in dicts(d.get("focus_scorecard")) if c.get("outcome") != "no_evidence"}
        for i, f in enumerate(weeklies[w]["suggested_focus"]):
            t = text_of(f, "focus", "text", "item")
            if t and t.lower() not in scored:
                add("focus", text_id(t), t, "weekly/%s, not scored" % w, "weekly/%s.json#suggested_focus[%d]" % (w, i))
    months = fac.files("monthly", r"\d{4}-\d\d")
    if months:
        m = max(months)
        nxt = month_end(m) + dt.timedelta(days=1)
        if month_end("%04d-%02d" % (nxt.year, nxt.month)) < day:
            for i, w in enumerate(dicts(months[m].get("next_month_watchlist"))):
                if w.get("id") and w.get("prediction"):
                    add("forecast", w["id"], w["prediction"], "monthly/" + m,
                        "monthly/%s.json#next_month_watchlist[%d]" % (m, i))
    warned = collections.Counter()
    for r in rows(fac.p("logs", "pipeline.ndjson")):
        if r.get("page_id") and r.get("artifact") == "first-pass":
            if r.get("status") in ("written", "reprocessed", "rewritten"):
                pass
            warned[r["page_id"]] += len(r["warnings"]) if isinstance(r.get("warnings"), list) \
                else int(r.get("status") == "warning")
    for p in fac.pages:
        if p.dup:
            continue
        if warned[p.id] >= 3:
            add("page", p.id, "%s: first-pass drew %d warnings" % (p.id, warned[p.id]), "logs/pipeline.ndjson",
                "pages/%s/first-pass.json" % p.id)
        q = p.json("quality") or {}
        o = q.get("orientation") or {}
        blocked = next_stage(p, None, set()) == "blocked"
        if blocked or o.get("status") == "suspected" or q.get("grade") == "poor":
            s = o.get("suggested") or {}
            tip = "rotate %s flip %s" % (s.get("rotate", 0), s.get("flip", "none")) if s else "needs a look"
            src = [str(x.get("source") or x) if isinstance(x, dict) else str(x) for x in o.get("sources") or []]
            tip = "poor photo" if not blocked and o.get("status") != "suspected" else tip
            add("image", p.id, "%s: %s%s%s" % (p.id, tip, " (%s)" % ", ".join(src) if src else "",
                "; " + ", ".join(map(str, q["warnings"])) if q.get("warnings") else ""),
                "pages/" + p.id, "pages/%s/quality.json" % p.id)
    for f in sorted(glob.glob(fac.p("inbox", "_held", "*.held.json"))):
        d = img.read_json(f) or {}
        name = os.path.basename(f)[:-len(".held.json")]
        if d.get("decision", "held_near") == "held_near":
            photo = fac.p("inbox", "_held", name)
            sha = d.get("sha256") or (img.sha256_file(photo) if os.path.isfile(photo) else name)
            match = d.get("matched_page")
            add("held_import", sha[:16], "%s looks like %s" % (name, match or "a page that exists"), "inbox/_held/",
                "inbox/_held/%s.held.json" % name)
    for p in dicts((img.read_json(fac.p("longitudinal", "principles.json")) or {}).get("principles")):
        if not p.get("confirmed") and p.get("status") != "retired":
            add("principle", p["id"], p["statement"], "principles#" + p["id"], "longitudinal/principles.json#" + p["id"])
    rank = {s: i for i, s in enumerate(["deployed", "ready", "functional", "forming", "glimpse"])}
    models = dicts((img.read_json(fac.p("longitudinal", "models.json")) or {}).get("models"))
    for m in sorted(models, key=lambda m: rank.get(m.get("stage"), 9)):
        if not m.get("confirmed") and m.get("status") != "retired":
            add("model", m["id"], "%s (%s · %d pages)" % (m["name"], m.get("stage"), len(m.get("evidence_pages") or [])),
                "models#" + m["id"], "longitudinal/models.json#" + m["id"])
    seen = verdict_state(fac)
    for g in list(groups):
        keep = []
        for it in groups[g]:
            v = seen.get((it["kind"], it["id"]))
            if v:
                t = when(v.get("ts"))
                expired = v.get("verdict") == "carry" and t and (day - t.astimezone(fac.tz).date()).days > 7
                if not expired:
                    continue
            keep.append(it)
        groups[g] = keep
    return collections.OrderedDict((g, v) for g, v in groups.items() if v), notes


def pick(groups, limit, kind=None):
    """A few from every group, then fill the room left in group order."""
    pool = collections.OrderedDict((g, v) for g, v in groups.items()
                                   if (g == kind if kind else g != "backlog"))
    share = limit if kind else 2
    n = {g: 0 for g in pool}
    while sum(n.values()) < limit:
        before = sum(n.values())
        for g, v in pool.items():
            if n[g] < min(share, len(v)) and sum(n.values()) < limit:
                n[g] += 1
        if sum(n.values()) == before:
            if share >= limit:
                break
            share = limit
    return [it for g, v in pool.items() for it in v[:n[g]]], sum(map(len, pool.values())) - sum(n.values())


def cmd_review(fac, a):
    day = dt.date.fromisoformat(a.date) if a.date else fac.today()
    groups, notes = review_items(fac, day)
    if a.kind and a.kind not in groups:
        raise RunError("nothing open of that kind. Open: " + (", ".join(groups) or "nothing"))
    if a.find:                                            # does not renumber the list the person is looking at
        words = a.find.lower().split()
        hits = [x for v in groups.values() for x in v if all(w in x["text"].lower() for w in words)]
        return "\n".join("%s:%s  %s  %s" % (x["kind"], x["id"], x["text"], x["source"]) for x in hits) + "\n" \
            if hits else "nothing open with those words\n"
    items, more = pick(groups, a.max, a.kind)
    ns = argparse.Namespace(**vars(a))
    status = {}
    errs = fac.errors()
    for p in fac.pages:
        s = next_stage(p, None, set())
        if s == "blocked":
            status[p.id] = ("blocked", s)
        elif s and failures(p, s.split("+")[0], errs)[0] >= STUCK_ERRORS:
            status[p.id] = ("stuck", s)
    needs = person_list(fac, status, ns, day)
    needs.pop("blocked: which way up?", None)         # shown as [image] items
    out = ["# Notella review — %s%s" % (day, " (report, nothing recorded)" if a.report else ""), ""]
    if items:
        out += ["%2d. [%s] %s  %s" % (i, it["kind"], it["text"], it["source"]) for i, it in enumerate(items, 1)]
        if more:
            out.append("    … and %d more" % more)
        out += ["", "Answer with done, drop, carry or wrong, and a note if you like. Principles also take pin; "
                "models also take pin, promote, demote, merge and borrowed-from."]
    else:
        out.append("Nothing to answer.")
    if groups.get("backlog") and not a.kind:
        out += ["", "Older than %d days and not listed: %d commitments (`review --kind backlog`)."
                % (COMMIT_MAX_DAYS, len(groups["backlog"]))]
    if needs and not a.kind:
        out += ["", "## For you to decide", ""]
        out += ["- %s: %d (%s%s)" % (k, len(v), ", ".join(v[:6]), ", …" if len(v) > 6 else "") for k, v in needs.items()]
    out += ["", *("Note: " + n for n in notes)] if notes else []
    text = "\n".join(out).rstrip() + "\n"
    img.atomic_write_json(fac.p("logs", "review-items.json"), {"date": str(day), "made": iso(now()), "items": items})
    if a.report:
        img.atomic_write_bytes(fac.p("logs", "review-pending.md"), text.encode("utf-8"))
    return text


def cmd_verdict(fac, a):
    if a.item.isdigit():
        lst = (img.read_json(fac.p("logs", "review-items.json")) or {}).get("items") or []
        if not 1 <= int(a.item) <= len(lst):
            raise RunError("there is no item %s; run review again" % a.item)
        it = lst[int(a.item) - 1]
    else:
        kind, _, tid = a.item.partition(":")
        groups, _ = review_items(fac, fac.today())
        found = [x for v in groups.values() for x in v if x["kind"] == kind and x["id"] == tid]
        if not found and kind in ("principle", "model"):          # confirmed ones are not on the list
            for x in dicts((img.read_json(fac.p("longitudinal", kind + "s.json")) or {}).get(kind + "s")):
                if x.get("id") == tid:
                    found = [{"kind": kind, "id": tid, "text": x.get("statement") if kind == "principle" else x["name"],
                              "ref": "longitudinal/%ss.json#%s" % (kind, tid)}]
        if not found:
            raise RunError("no open item %s" % a.item)
        it = found[0]
    if a.word not in WORDS + EXTRA.get(it["kind"], []):
        raise RunError("%s takes: %s" % (it["kind"], ", ".join(WORDS + EXTRA.get(it["kind"], []))))
    if a.word == "merge":
        m = re.match(r"into:\s*(\S+)", a.note or "")
        have = {x.get("id") for x in dicts((img.read_json(fac.p("longitudinal", "models.json")) or {}).get("models"))}
        if not m or m.group(1) not in have or m.group(1) == it["id"]:
            raise RunError("merge needs --note 'into: <another model id>'")
    if a.word == "borrowed-from" and not a.note:
        raise RunError("borrowed-from needs --note with the name of the known model")
    t = now()
    day = t.strftime("%Y-%m-%d")
    row = {"ts": iso(t), "target_kind": it["kind"], "target_id": it["id"], "target_text": it["text"],
           "verdict": a.word, "note": a.note, "source_ref": it["ref"]}
    last = verdict_state(fac).get((it["kind"], it["id"])) or {}
    if last.get("verdict") == a.word and str(last.get("ts"))[:10] == day and last.get("note") == a.note:
        return "already recorded"
    seed = text_id("%s|%s|%s" % (it["id"], a.word, day))[:6]
    ev = {"correction_type": "review-verdict", **row}
    if not event(fac.root, "correction", None, ev, seed, t):   # changed back the same day: a new event, not a loss
        event(fac.root, "correction", None, ev, text_id("%s|%s|%s" % (it["id"], a.word, iso(t)))[:6], t)
    img.append_line(fac.p("longitudinal", "verdicts.ndjson"), row)
    return "recorded %s for [%s] %s" % (a.word, it["kind"], it["text"])


# ---------------------------------------------------------------- init and validate
def cmd_init(a):
    root = os.path.abspath(os.path.expanduser(os.environ.get("NL_DIR") or "~/notella"))
    if os.path.isdir(root) and os.listdir(root):
        raise RunError("%s is not empty; nothing done" % root)
    try:
        ZoneInfo(a.timezone)
    except Exception:
        raise RunError("unknown timezone: %s (use a name such as America/Vancouver)" % a.timezone)
    src = os.path.join(PLUGIN, "skills", "notella-run", "references", "scaffold")
    for d in ("inbox/_held", "pages", "entries", "events", "daily", "weekly", "monthly",
              "longitudinal/themes", "longitudinal/models", "logs", "locks/pages"):
        os.makedirs(os.path.join(root, d), exist_ok=True)
    for f in os.listdir(src):
        shutil.copyfile(os.path.join(src, f), os.path.join(root, f))
    path = os.path.join(root, "manifest.yaml")
    text = img.read_text(path).replace("__OWNER__", json.dumps(a.owner)).replace("__TIMEZONE__", a.timezone)
    img.atomic_write_bytes(path, text.replace("__CREATED__", iso(now())).encode("utf-8"))
    img.append_line(os.path.join(root, "logs", "activity.ndjson"),
                    {"ts": iso(now()), "actor": ACTOR, "event": "facility.initialized", "path": root})
    return "created %s" % root


def cmd_validate(fac):
    bad = collections.OrderedDict()

    def add(what, who):
        bad.setdefault(what, []).append(who)
    slugs = set(re.findall(r"^\s*- slug:\s*[\"']?([\w-]+)", fac.manifest, re.M))
    pages, sha = {p.id: p for p in fac.pages}, collections.defaultdict(list)
    for d in sorted(os.listdir(fac.p("pages"))) if os.path.isdir(fac.p("pages")) else []:
        if os.path.isdir(fac.p("pages", d)) and d not in pages and not d.startswith("."):
            add("page folder without meta.yaml", d)
    if os.path.exists(fac.p(OLD_SETTINGS)):
        add("settings still in a file of their own (run migrate)", OLD_SETTINGS)
    for p in fac.pages:
        if p.phase not in PHASES:
            add("unknown phase", "%s (%s)" % (p.id, p.phase))
        elif p.raw_phase != p.phase:
            add("phase name from before 0.6 (run migrate)", "%s (%s)" % (p.id, p.raw_phase))
        if img.meta_field(p.meta, "id") not in (None, p.id):
            add("id does not match its folder", p.id)
        if not re.fullmatch(r"\d{4}-\d\d-\d\d-[a-z0-9]{4,5}", p.id):
            add("page id has the wrong form", p.id)
        if not img.raw_path(fac.root, p.id):
            add("no original photo in raw/", p.id)
        for n in ("classify", "transcribe", "composition", "diagram", "sketch", "table", "metadata", "first-pass",
                  "actions", "quality"):
            if p.has(n) and p.json(n) is None:
                add("unreadable JSON", "%s/%s.json" % (p.id, n))
        gave_up = p.phase == "filed" and (p.dup or not p.has("first-pass"))
        if p.at_least("extracted") and not gave_up:
            for n in ["classify", "first-pass"] + p.required():
                if not p.has(n):
                    add("file missing for its phase", "%s (%s)" % (p.id, n))
        for s in p.projects():
            if s not in slugs:
                add("project not in manifest.yaml", "%s (%s)" % (p.id, s))
        if p.dup and (p.dup not in pages or pages[p.dup].dup):
            add("duplicate_of points nowhere", p.id)
        fx = img.parse_orientation_fix(p.meta)
        if fx and (fx["rotate"] not in (0, 90, 180, 270) or fx["flip"] not in ("none", "horizontal", "vertical")):
            add("bad orientation_fix", p.id)
        q = p.json("quality")
        if q and q.get("sha256_raw") and not p.dup:
            sha[q["sha256_raw"]].append(p.id)
    for v in sha.values():
        if len(v) > 1:
            add("same photo on two pages, not marked duplicate", " = ".join(v))
    seen = {}
    for day in sorted(os.listdir(fac.p("events"))) if os.path.isdir(fac.p("events")) else []:
        if not os.path.isdir(fac.p("events", day)):
            continue
        files = {f[:-5] for f in os.listdir(fac.p("events", day)) if f.endswith(".json")}
        idx = {r.get("id") or "(no id, %s)" % day for r in rows(fac.p("events", day + ".jsonl"))}
        for i in sorted(files - idx):
            add("event not in its day's index", i)
        for i in sorted(str(x) for x in idx - files):
            add("indexed event has no file", i)
        for i in files:
            if i in seen:
                add("event id used twice", i)
            seen[i] = 1
    c = fac.state.get("counters") or {}
    if c.get("pages_total") != len(fac.pages):
        add("state.json page count is off", "%s, really %d" % (c.get("pages_total"), len(fac.pages)))
    real = collections.Counter(p.phase for p in fac.pages)
    said = collections.Counter()
    for k, v in (c.get("pages_by_phase") or {}).items():
        said[OLD_PHASES.get(k, k)] += num(v, 0)
    if +said != real:
        add("state.json phase counts are off", "really %s" % dict(real))
    for f in glob.glob(fac.p("locks", "**", "*.lock"), recursive=True):
        if now().timestamp() - os.path.getmtime(f) > 3600:
            add("lock older than an hour", os.path.relpath(f, fac.root))
    held = fac.p("inbox", "_held")
    for f in os.listdir(held) if os.path.isdir(held) else []:
        if f.lower().endswith(PHOTO) and not os.path.isfile(os.path.join(held, f + ".held.json")):
            add("held photo without a note", f)
    img.append_line(fac.p("logs", "activity.ndjson"),
                    {"ts": iso(now()), "actor": ACTOR, "event": "state.validated",
                     "problems": {k: len(v) for k, v in bad.items()}})
    return bad


# ---------------------------------------------------------------- an older facility
def merge_settings(manifest, old):
    """manifest.yaml with the sections of cost-controls.yaml it lacks, comments and all."""
    have, take, keep = simple_yaml(manifest), [], None
    for line in old.splitlines():
        m = re.match(r"([\w.-]+):", line)
        if m:
            keep = m.group(1) not in have
        if keep is not False and not re.match(r"\s+project_synthesis:", line):      # retired in 0.6
            take.append(line)
    if not any(re.match(r"[\w.-]+:", x) for x in take):
        return manifest
    return (manifest.rstrip("\n") + "\n\n# Budgets, models and thresholds. Until 0.6 these were in cost-controls.yaml.\n"
            + "\n".join(take).strip("\n") + "\n")


def cmd_migrate(fac, a):
    """Three phases, one config file. Every file it changes is copied to backup/ first."""
    moves = [p for p in fac.pages if p.raw_phase in OLD_PHASES]
    odd = [p.id for p in fac.pages if p.raw_phase not in OLD_PHASES and p.raw_phase not in PHASES]
    old = img.read_text(fac.p(OLD_SETTINGS))
    if not moves and old is None:
        return "nothing to migrate"
    was = collections.Counter("%s -> %s" % (p.raw_phase, p.phase) for p in moves)
    out = ["%d pages: %s" % (n, k) for k, n in sorted(was.items())]
    if old is not None:
        same = [k for k in SETTINGS if k in simple_yaml(fac.manifest)]
        out.append("%s goes into manifest.yaml%s" % (OLD_SETTINGS, "; manifest.yaml already has %s and keeps its own"
                                                    % ", ".join(same) if same else ""))
    if odd:
        out.append("left alone, phase not known: " + ", ".join(odd))
    if not a.apply:
        return "\n".join(["Would change:"] + out + ["Nothing changed. Add --apply to do it."])
    t = cmd_start(fac, argparse.Namespace(force=False))              # nothing else may run meanwhile
    back = fac.p("backup", "before-three-phases-" + t[:19].replace(":", ""))
    docs = os.path.join(PLUGIN, "skills", "notella-run", "references", "scaffold")
    try:
        files = ["manifest.yaml", OLD_SETTINGS, "state.json", "SCHEMA.md", "CONCURRENCY.md"] + \
            ["pages/%s/meta.yaml" % p.id for p in moves]
        for f in files:
            if os.path.isfile(fac.p(f)):
                os.makedirs(os.path.dirname(os.path.join(back, f)), exist_ok=True)
                shutil.copy2(fac.p(f), os.path.join(back, f))
        if old is not None:
            text = merge_settings(fac.manifest, old)
            before, after = simple_yaml(old), simple_yaml(text)
            for k in ("model_defaults", "skill_toggles"):
                (before.get(k) or {}).pop("project_synthesis", None)
            mine = simple_yaml(fac.manifest)
            if any(after.get(k) != (mine[k] if k in mine else before[k]) for k in set(before) | set(mine)):
                raise RunError("the merged manifest.yaml does not read back the same; nothing changed")
            img.atomic_write_bytes(fac.p("manifest.yaml"), text.encode("utf-8"))
            os.remove(fac.p(OLD_SETTINGS))                           # its copy is in backup/
        for p in moves:
            with lock(fac, "pages", p.id + ".lock"):
                stamp, text = p.phase_stamp(), img.read_text(os.path.join(p.dir, "meta.yaml"))
                if img.meta_field(text, "phase") != p.raw_phase:
                    raise RunError("%s changed phase meanwhile; run migrate again" % p.id)
                text = re.sub(r"^phase:.*$", "phase: %s\nphase_before: %s" % (p.phase, p.raw_phase), text,
                              count=1, flags=re.M)
                blk = img.meta_block(text, "phase_history")
                if stamp and blk and "{" not in text[blk[0]:blk[1]].split("\n")[0]:     # never a made-up time
                    text = text[:blk[1]].rstrip("\n") + "\n  %s: %s\n" % (p.phase, stamp) + text[blk[1]:]
                img.atomic_write_bytes(os.path.join(p.dir, "meta.yaml"), text.encode("utf-8"))
        for f in ("SCHEMA.md", "CONCURRENCY.md"):
            shutil.copyfile(os.path.join(docs, f), fac.p(f))
        with lock(fac, "state.json.lock"):
            st = img.read_json(fac.p("state.json")) or {}
            c = st.setdefault("counters", {})
            c["pages_total"] = len(fac.pages)
            c["pages_by_phase"] = dict(collections.Counter(p.phase for p in fac.pages))
            img.atomic_write_json(fac.p("state.json"), st)
        img.append_line(fac.p("logs", "activity.ndjson"),
                        {"ts": iso(now()), "actor": ACTOR, "event": "facility.migrated", "pages": len(moves),
                         "settings_merged": old is not None, "backup": os.path.relpath(back, fac.root)})
    finally:
        os.remove(fac.p(*RUN_LOCK))
    return "\n".join(["Changed:"] + out + ["The files as they were are in " + back])


# ---------------------------------------------------------------- tests
def selftest():
    def parse(*args):
        return build().parse_args(list(args))
    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(tmp, "nl")
        os.environ["NL_DIR"] = root
        cmd_init(parse("init", "--owner", "T", "--timezone", "America/Vancouver"))
        real_scan, img.needs_scan = img.needs_scan, lambda r, p: False

        def page(pid, phase, dup=None, **files):
            d = os.path.join(root, "pages", pid)
            os.makedirs(d + "/raw", exist_ok=True)
            open(d + "/raw/page.jpg", "wb").write(pid.encode())
            with open(d + "/meta.yaml", "w") as f:
                f.write("id: %s\nphase: %s\nphase_history:\n  %s: 2026-01-01T10:00:00Z\nproject_attributions: []\n%s"
                        % (pid, phase, phase, "duplicate_of: %s\n" % dup if dup else ""))
            base = {"quality": {"orientation": {"status": "ok"}, "sha256_raw": pid},
                    "classify": {"route_plan": ["diagram_interpretation", "sketch_interpretation", "action_decision"],
                                 "content_mix": {"diagram": 40, "symbolic": 0}}}
            for k, v in {**base, **files}.items():
                if v is not None:
                    json.dump(v, open("%s/%s.json" % (d, k.replace("_", "-")), "w"))

        def plan(*args):
            return make_plan(Facility(), parse("plan", *args))

        def stages(p):
            return {j["stage"]: j["items"] for j in p["next"]}
        T = {"generated_at": "2026-01-02T00:00:00Z"}
        M = {"date": "2026-01-02"}
        page("2026-01-02-aaaa", "intake", classify=None)
        page("2026-01-02-bbbb", "classified")
        page("2026-01-02-cccc", "transcribed", transcribe=T)
        page("2026-01-02-dddd", "read", transcribe=T, metadata=M)
        page("2026-01-02-eeee", "transcribed", transcribe=T, metadata=M,
             classify={"route_plan": {"diagram_interpretation": True, "sketch_interpretation": False},
                       "content_mix": {"diagram": 5}})
        page("2026-01-02-ffff", "read", transcribe=T, metadata=M, diagram={}, sketch={}, composition={})
        two = {"action_intelligence": [1, 2]}
        page("2026-01-02-gggg", "first-pass-done", transcribe=T, metadata=M, diagram={}, composition={}, first_pass=two)
        page("2026-01-02-hhhh", "read", dup="2026-01-02-gggg")
        page("2026-01-02-jjjj", "classified", quality={"orientation": {"status": "suspected",
                                                                       "suggested": {"rotate": 180}}})
        p = plan()
        assert stages(p) == {"classify": ["2026-01-02-aaaa"], "transcribe": ["2026-01-02-bbbb"],
                             "metadata": ["2026-01-02-cccc"], "diagram+sketch": ["2026-01-02-dddd"],
                             "first-pass": ["2026-01-02-ffff"], "actions": ["2026-01-02-gggg"]}, stages(p)
        assert p["free"]["stubs"] == ["2026-01-02-eeee"] and p["free"]["file-duplicate"] == ["2026-01-02-hhhh"]
        assert p["needs_a_person"]["blocked: which way up?"] == ["2026-01-02-jjjj"]
        assert len(plan("--max-pages", "2")["batch"]) == 3                    # two paid pages and the free one
        cmd_stubs(Facility(), parse("stubs", "--pages", "2026-01-02-eeee"))
        assert "2026-01-02-eeee" in stages(plan())["composition"]

        # a failure is not offered again in the same run; a failed sketch does not hold the page
        t0 = iso(now() - dt.timedelta(seconds=5))
        for pid, st in (("2026-01-02-ffff", "first-pass"), ("2026-01-02-dddd", "sketch")):
            cmd_fail(Facility(), parse("fail", "--page", pid, "--stage", st, "--reason", "x"))
        p = plan("--since", t0)
        assert p["failed_this_run"] == ["2026-01-02-ffff"] and stages(p)["diagram"] == ["2026-01-02-dddd"]
        for _ in range(2):
            cmd_fail(Facility(), parse("fail", "--page", "2026-01-02-ffff", "--stage", "first-pass", "--reason", "x"))
        assert plan()["needs_a_person"]["stuck after 3 failures"] == ["2026-01-02-ffff (first-pass)"]
        img.append_line(root + "/logs/pipeline.ndjson", {"ts": iso(now() - dt.timedelta(days=8)), "status": "error",
                                                         "page_id": "2026-01-02-ffff", "artifact": "first-pass"})
        assert plan()["free"]["file-stuck"] == ["2026-01-02-ffff"]

        # first-pass written but the phase not moved: advance does it, and actions come next
        page("2026-01-02-kkkk", "read", transcribe=T, metadata=M, diagram={}, sketch={}, composition={}, first_pass=two)
        assert plan()["free"]["advance"] == ["2026-01-02-kkkk"]
        cmd_advance(Facility(), parse("advance", "--pages", "2026-01-02-kkkk"))
        assert "2026-01-02-kkkk" in stages(plan())["actions"]
        shutil.rmtree(root + "/pages/2026-01-02-kkkk")

        # phases
        json.dump({"actions": []}, open(root + "/pages/2026-01-02-gggg/actions.json", "w"))
        done = cmd_advance(Facility(), parse("advance", "--stuck"))
        assert done["filed"] == ["2026-01-02-gggg"] and done["filed as duplicate"] == ["2026-01-02-hhhh"]
        assert done["filed as stuck"] == ["2026-01-02-ffff"]
        g = [x for x in Facility().pages if x.id.endswith("gggg")][0]
        assert g.phase == "filed" and "  filed: " in g.meta and "  first-pass-done: " in g.meta

        # briefs: wait for unfinished pages of the day; then daily before its weekly
        assert any("2026-01-02" in n for n in plan()["notes"])
        for x in "abcdej":
            shutil.rmtree(root + "/pages/2026-01-02-" + x * 4)
        assert [(j["stage"], j["items"]) for j in plan()["next"]] == \
            [("daily", ["2026-01-02"]), ("weekly", ["2026-W01"])]
        assert plan("--skip-synthesis")["next"] == []
        os.makedirs(root + "/daily", exist_ok=True)
        B = {"generated_at": iso(now() - dt.timedelta(days=1)), "page_ids": [], "watch_tomorrow": ["A demo date is set"],
             "unresolved_questions": [{"question": "Who owns it?", "carried_since": "2026-01-01", "status": "carried"},
                                      {"question": "Old?", "status": "resolved"}],
             "parked": {"unresolved_questions": [{"question": "Still there?", "carried_since": "2025-12-01", "status": "carried"}]}}
        json.dump(B, open(root + "/daily/2026-01-02.json", "w"))
        json.dump({"generated_at": iso(now() - dt.timedelta(hours=1)), "suggested_focus": ["Ship it"]},
                  open(root + "/weekly/2026-W01.json", "w"))
        # filed after the brief and not in it: the brief is written again; listed or older: it is not
        assert [(j["stage"], j.get("reprocess")) for j in plan()["next"]] == [("daily", True), ("weekly", True)]
        json.dump({**B, "page_ids": [g.id]}, open(root + "/daily/2026-01-02.json", "w"))
        assert [j for j in plan()["next"] if j["step"] == "brief"] == []
        json.dump({**B, "generated_at": iso(now())}, open(root + "/daily/2026-01-02.json", "w"))
        assert [j for j in plan()["next"] if j["step"] == "brief"] == []
        B["page_ids"], B["generated_at"] = [g.id], "2026-01-03T00:00:00Z"
        json.dump(B, open(root + "/daily/2026-01-02.json", "w"))
        json.dump({"generated_at": "2026-01-05T00:00:00Z", "suggested_focus": ["Ship it"]},
                  open(root + "/weekly/2026-W01.json", "w"))
        assert [j for j in plan()["next"] if j["step"] == "brief"] == []

        # read again after the brief: reported, never rebuilt unless asked
        json.dump({"generated_at": "2026-02-01T00:00:00Z"}, open(g.dir + "/transcribe.json", "w"))
        p = plan()
        assert not [j for j in p["next"] if j["stage"] == "daily"]
        assert any(v == ["2026-01-02"] for v in p["needs_a_person"].values())
        p = plan("--since", t0, "--rebuild-briefs", "2026-01-01..2026-01-31")
        assert [(j["stage"], j.get("reprocess")) for j in p["next"]] == [("daily", True), ("weekly", True)]
        p = plan("--since", iso(now() + dt.timedelta(seconds=5)), "--redo", g.id)
        assert stages(p) == {"classify": [g.id]} and p["next"][0]["reprocess"]

        # review and verdicts
        old = str(Facility().today() - dt.timedelta(days=20))
        with open(root + "/longitudinal/commitments.ndjson", "w") as f:
            for t, d, s in (("Call Bo", old, "proposed"), ("Ancient", "2025-01-01", "proposed"), ("Shut", old, "done")):
                f.write(json.dumps({"task_id": text_id(t), "task": t, "source_date": d, "state": s}) + "\n")
        text = cmd_review(Facility(), parse("review", "--report"))
        lines = re.findall(r"^\s*\d+\.\s+\[([\w-]+)\]\s+(.+?)\s{2,}", text, re.M)
        assert lines == [("watch", "A demo date is set"), ("question", "Who owns it?"),
                         ("question", "Still there?"), ("commitment", "Call Bo"),
                         ("focus", "Ship it")], text
        assert "1 commitments" in text and os.path.isfile(root + "/logs/review-pending.md")
        assert "recorded" in cmd_verdict(Facility(), parse("verdict", "4", "done", "--note", "by phone"))
        assert "already" in cmd_verdict(Facility(), parse("verdict", "4", "done", "--note", "by phone"))
        cmd_verdict(Facility(), parse("verdict", "4", "carry"))
        cmd_verdict(Facility(), parse("verdict", "4", "done"))                # changed back the same day
        v = rows(root + "/longitudinal/verdicts.ndjson")
        assert [x["verdict"] for x in v] == ["done", "carry", "done"] and v[0]["target_id"] == text_id("Call Bo")
        assert "Call Bo" not in cmd_review(Facility(), parse("review"))
        for bad in (("verdict", "1", "pin"), ("verdict", "99", "done")):
            try:
                cmd_verdict(Facility(), parse(*bad))
                raise AssertionError(bad)
            except RunError:
                pass

        # lock, finish, validate
        t = cmd_start(Facility(), parse("start"))
        try:
            cmd_start(Facility(), parse("start"))
            raise AssertionError("two runs")
        except RunError:
            pass
        cmd_finish(Facility(), parse("finish", "--since", t, "--summary", '{"pages": 1}'))
        assert Facility().state["counters"]["pages_total"] == 3
        assert "file missing for its phase" not in cmd_validate(Facility()), cmd_validate(Facility())

        # an older facility: same plan before and after, nothing lost, old briefs not offered again
        shutil.rmtree(root + "/pages")
        os.remove(root + "/daily/2026-01-02.json")
        done = dict(transcribe=T, metadata=M, diagram={}, sketch={}, composition={}, first_pass={}, actions={})
        page("2026-01-02-aaaa", "archived", **done)
        page("2026-01-02-bbbb", "indexed", **{**done, "metadata": {"date": "2026-01-09"}})
        page("2026-01-02-cccc", "transcribed", transcribe=T)
        m = img.read_text(root + "/manifest.yaml")
        cut = m.index("budgets:")
        with open(root + "/manifest.yaml", "w") as f:
            f.write(m[:cut])
        with open(root + "/cost-controls.yaml", "w") as f:
            f.write(m[cut:].replace("daily_usd: 10", "daily_usd: 7").replace(
                "  themes: opus\n", "  themes: opus   # why\n  project_synthesis: opus\n"))
        key = lambda p: ([(j["stage"], j["items"], j["model"]) for j in p["next"] + p["later"]], p["budget"]["daily_cap_usd"],
                         p["needs_a_person"])
        before = key(plan())
        assert before[1] == 7 and ("daily", ["2026-01-09"], "sonnet") in before[0] and \
            ["2026-01-02"] in before[2].values(), before
        assert "Nothing changed" in cmd_migrate(Facility(), parse("migrate")) and os.path.isfile(root + "/cost-controls.yaml")
        said = cmd_migrate(Facility(), parse("migrate", "--apply"))
        assert key(plan()) == before, key(plan())
        assert {p.raw_phase for p in Facility().pages} == {"read", "filed"}
        m = img.read_text(root + "/manifest.yaml")
        assert not os.path.exists(root + "/cost-controls.yaml") and "# why" in m and "project_synthesis" not in m
        assert os.path.isfile(said.split("are in ")[1] + "/cost-controls.yaml")
        assert not os.path.exists(root + "/locks/orchestrator.lock")
        assert cmd_migrate(Facility(), parse("migrate")) == "nothing to migrate"
        assert not [k for k in cmd_validate(Facility()) if "0.6" in k or "settings" in k or "counts" in k]
        img.needs_scan = real_scan
    print("selftest ok")


def cmd_fail(fac, a):
    if a.page and a.page not in {p.id for p in fac.pages}:
        raise RunError("no such page: " + a.page)
    what = {"page_id": a.page} if a.page else {"item": a.item}
    img.append_line(fac.p("logs", "pipeline.ndjson"), {"ts": iso(now()), "actor": ACTOR, **what,
                                                       "artifact": a.stage, "status": "error", "error": a.reason[:500]})


def build():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start")
    s.add_argument("--force", action="store_true")
    s = sub.add_parser("plan")
    s.add_argument("--json", action="store_true")
    s.add_argument("--since", help="this run's start time")
    s.add_argument("--pages", help="only these pages")
    s.add_argument("--max-pages", type=int, default=20)
    s.add_argument("--only", choices=STEPS)
    s.add_argument("--redo", help="read these pages again from classify on")
    s.add_argument("--rebuild-briefs", metavar="FROM..TO")
    s.add_argument("--catch-up-weeks", type=int)
    s.add_argument("--themes-now", action="store_true")
    s.add_argument("--model-override", action="append", metavar="STAGE=MODEL")
    for f in ("synthesis", "weekly", "themes", "principles", "models", "monthly"):
        s.add_argument("--skip-" + f, action="store_true")
    for f in ("--auto", "--dry-run", "--skip-review"):
        s.add_argument(f, action="store_true", help="for the skill; changes nothing here")
    s = sub.add_parser("stubs")
    s.add_argument("--pages", required=True)
    s = sub.add_parser("advance")
    s.add_argument("--pages")
    s.add_argument("--stuck", action="store_true", help="also file pages the plan lists as file-stuck")
    s = sub.add_parser("fail")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--page")
    g.add_argument("--item", help="what the plan listed when it is not a page: a photo, day, week, month or date")
    for f in ("--stage", "--reason"):
        s.add_argument(f, required=True)
    s = sub.add_parser("review")
    s.add_argument("--report", action="store_true")
    s.add_argument("--date")
    s.add_argument("--max", type=int, default=15)
    s.add_argument("--kind")
    s.add_argument("--find", help="list every open item with these words, with its kind:id")
    s = sub.add_parser("verdict")
    s.add_argument("item", help="a number from the last review, or kind:id")
    s.add_argument("word")
    s.add_argument("--note")
    s = sub.add_parser("finish")
    s.add_argument("--since", required=True)
    s.add_argument("--flags")
    s.add_argument("--summary", help="a JSON object with the run's counts")
    s = sub.add_parser("init")
    s.add_argument("--owner", required=True)
    s.add_argument("--timezone", required=True)
    s = sub.add_parser("migrate")
    s.add_argument("--apply", action="store_true", help="do it; without this it only says what it would do")
    sub.add_parser("validate")
    sub.add_parser("selftest")
    return ap


def main():
    a = build().parse_args()
    if a.cmd == "selftest":
        return selftest()
    if a.cmd == "init":
        return print(cmd_init(a))
    fac = Facility()
    if a.cmd == "plan":
        plan = make_plan(fac, a)
        path = fac.p(*RUN_LOCK)
        if a.since and (img.read_json(path) or {}).get("acquired") == a.since:
            os.utime(path)                             # keeps the run's lock alive
        print(json.dumps(plan, indent=1, ensure_ascii=False)) if a.json else show(plan)
    elif a.cmd == "start":
        print(cmd_start(fac, a))
    elif a.cmd == "stubs":
        print("\n".join(cmd_stubs(fac, a)) or "no stubs needed")
    elif a.cmd in ("advance", "validate"):
        out = cmd_advance(fac, a) if a.cmd == "advance" else cmd_validate(fac)
        for k, v in out.items():
            print("%s: %d — %s%s" % (k, len(v), ", ".join(v[:10]), " …" if len(v) > 10 else ""))
        if not out:
            print("nothing to move" if a.cmd == "advance" else "no problems in %d pages" % len(fac.pages))
    elif a.cmd == "migrate":
        print(cmd_migrate(fac, a))
    elif a.cmd == "fail":
        cmd_fail(fac, a)
    elif a.cmd == "review":
        print(cmd_review(fac, a), end="")
    elif a.cmd == "verdict":
        print(cmd_verdict(fac, a))
    elif a.cmd == "finish":
        cmd_finish(fac, a)


if __name__ == "__main__":
    try:
        main()
    except RunError as e:
        sys.exit("notella_run: %s" % e)
