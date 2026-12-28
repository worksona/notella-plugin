#!/usr/bin/env python3
"""Import one month of old notebook photos into a notella folder, read with two_pass.py.

    python3 import_old.py --photos ~/Documents/NOM/notes/2024/02-24 --facility <copy> --work <folder> --max-usd 4

Never goes through inbox/ (files there start the full pipeline). The photo folder must be named MM-YY.
  1 skip photos notella already has; hold near copies for a person
  2 read the rest into --work (restartable; finished pages are not paid for twice)
  3 date each page: its stamp, or its place among the red page numbers of that month
  4 create the pages, filed, and marked so that no daily brief is owed for their days
Running it again imports only what is missing. The report is <work>/report.json.
The usual ~/Documents/notella is refused unless --real is given."""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[1] / 'notella' / 'scripts'
sys.path[:0] = [str(HERE), str(SCRIPTS)]
import notella_images as img  # noqa: E402
import two_pass as tp  # noqa: E402

ACTOR = 'notella-import-old'
ALPHABET = 'abcdefghjkmnpqrstuvwxyz23456789'
ARTIFACTS = ('classify', 'transcribe', 'diagram', 'sketch', 'metadata', 'first-pass', 'actions')


def short_id(seed: str, n: int = 4) -> str:             # page-id-derivation.md
    v, out = int.from_bytes(hashlib.sha256(seed.encode()).digest()[:8], 'big'), ''
    for _ in range(n):
        v, r = divmod(v, len(ALPHABET))
        out += ALPHABET[r]
    return out


def red_number(red, month: str):
    """'2-24' in folder 2024-02 -> 24; None when unread or naming another month. A handwritten 6 can look like b."""
    m = re.fullmatch(r'\s*(\d{1,2})\s*[-/.:]\s*(\d{1,2}[\db]?)\s*', str(red or '').lower())
    return int(m[2].replace('b', '6')) if m and int(m[1]) == int(month[5:]) else None


def folder_year(stamp, month: str):
    """'Aug 10/26' or 'June 2/2[illegible]': the folder's month by name and a clear day take the folder's year."""
    m = re.match(r"\s*([a-z]{3})[a-z]*\.?[\s,-]*(\d{1,2})\s*[/,' ]", str(stamp or '').lower())
    if not m or tp.MONTHS.get(m[1]) != int(month[5:]):
        return None
    try:
        return dt.date(int(month[:4]), int(month[5:]), int(m[2])).isoformat()
    except ValueError:
        return None


def other_month(stamp_date, red, month: str):
    """(date, red number) when stamp and red number both name the same other month: the page is in the wrong folder."""
    if not stamp_date or stamp_date[5:7] == month[5:] or abs(int(stamp_date[:4]) - int(month[:4])) > 1:
        return None
    n = red_number(red, stamp_date[:7])
    return (stamp_date, n) if n is not None else None


def circled_order(members: list) -> list:
    """A day's pages by circled number when every page has its own; otherwise as they come (red-number order)."""
    d = [p['daily'] for p in members]
    return sorted(members, key=lambda p: p['daily']) if all(d) and len(set(d)) == len(d) else members


def numeric_date(stamp, month: str):
    """'05/04/24' in folder 2024-04 is 5 April; '10/24' in 2024-05 is 10 May. None unless the folder settles it."""
    s = re.sub(r'\s', '', str(stamp or ''))
    m = re.fullmatch(r'(\d{1,2})[-/.](\d{1,2})[-/.](?:20)?(\d\d)', s)
    day = None
    if m and m[3] == month[2:4]:
        day = m[2] if int(m[1]) == int(month[5:]) else m[1] if int(m[2]) == int(month[5:]) else None
    m = re.fullmatch(r'(\d{1,2})/(\d\d)', s)
    if m and m[2] == month[2:4]:
        day = m[1]
    try:
        return day and dt.date(int(month[:4]), int(month[5:]), int(day)).isoformat()
    except ValueError:
        return None


def day_in_month(stamp, month: str):
    """A stamp whose month is illegible but whose day and year are clear ('Tue F. 27/24'), read with the folder's month."""
    s = str(stamp or '').strip()
    m = re.search(r"(?<![\d?\]])(\d{1,2})\s*[/,' ]\s*(?:20)?(\d\d)$", s)
    if not m or '?' in s or m[2] != month[2:4]:
        return None
    try:
        d = dt.date(int(month[:4]), int(month[5:]), int(m[1]))
    except ValueError:
        return None
    w = re.match(r'(mon|tue|wed|thu|fri|sat|sun)', s.lower())
    return None if w and w[1] != d.strftime('%a').lower() else d.isoformat()


def mend_numbers(pages: list):
    """A red number seen twice, between scans numbered n+1 and n-1 whose middle is free, is that middle. pages in scan order."""
    seen = collections.Counter(p['n'] for p in pages)
    for a, p, b in zip(pages, pages[1:], pages[2:]):
        if None not in (a['n'], b['n']) and abs(a['n'] - b['n']) == 2 and (p['n'] is None or seen[p['n']] > 1):
            mid = (a['n'] + b['n']) // 2
            if not seen[mid]:
                p['flags'].append(f'red page number read as {p["n"]}; {mid} from the scans on either side')
                seen[p['n']] -= 1
                seen[mid] += 1
                p['n'] = mid


def same_day(pages: list, month: str):
    """The circled number restarts each day, so pages whose red number minus circled number is equal share a day.
    When at least two of them agree on the date, and no other date has as many, the rest take it."""
    runs = collections.defaultdict(list)
    for p in pages:
        if p['n'] is not None and p.get('daily'):
            runs[p['n'] - p['daily']].append(p)
    rows = sorted((p['n'], p['date']) for p in pages if p['n'] is not None and (p['date'] or '')[:7] == month)
    ok = in_order(rows)
    for run in runs.values():
        first, last = min(p['n'] for p in run), max(p['n'] for p in run)
        lo = max([d for k, (n, d) in enumerate(rows) if k in ok and n < first], default=month + '-01')
        hi = min([d for k, (n, d) in enumerate(rows) if k in ok and n > last], default=month_last(month))
        votes = collections.Counter(p['date'] for p in run if p['date'] and lo <= p['date'] <= hi).most_common(2)
        if not votes or votes[0][1] < 2 or (len(votes) > 1 and votes[1][1] == votes[0][1]):
            continue
        for p in run:
            if p['date'] != votes[0][0]:
                if p['date']:
                    p['flags'].append(f'stamp read as {p["date"]}; {votes[0][0]} from the circled numbers of that day')
                p['date'], p['by_day'] = votes[0][0], True


def in_order(rows: list) -> set:
    """Indexes of the (n, date) rows, sorted by n, that every longest run of non-falling dates contains."""
    up, down = [], [0] * len(rows)
    for i, (_, d) in enumerate(rows):
        up.append(1 + max([up[j] for j in range(i) if rows[j][1] <= d], default=0))
    for i in reversed(range(len(rows))):
        down[i] = 1 + max([down[j] for j in range(i + 1, len(rows)) if rows[j][1] >= rows[i][1]], default=0)
    best = max(up, default=0)
    on = [i for i in range(len(rows)) if up[i] + down[i] - 1 == best]
    level = collections.Counter(up[i] for i in on)
    return {i for i in on if level[up[i]] == 1}


def month_last(month: str) -> str:
    y, m = int(month[:4]), int(month[5:])
    return (dt.date(y + m // 12, m % 12 + 1, 1) - dt.timedelta(days=1)).isoformat()


def date_pages(pages: list, anchors: list, month: str):
    """Give every page 'final' and, when its date is not certain, 'between'. pages: {date, n}; anchors: (n, date).
    A date outside the folder's month, or one that breaks the order of the red numbers, is not trusted."""
    for p in pages:
        p['read'] = p['date'] if (p['date'] or '')[:7] == month else None
        if p.get('checked'):
            p['read'] = None                                 # certain, but it may sit out of order: not a guide for others
        elif p['date'] and not p['read']:
            p['flags'].append(f'stamp read as {p["date"]}, but the folder is {month}')
        if p['n'] is None and p.get('series') is None:
            p['flags'].append('red page number not read or for another month')
    rows = sorted([(n, d, -1) for n, d in anchors] +
                  [(p['n'], p['read'], i) for i, p in enumerate(pages) if p['n'] is not None and p['read']])
    ok = in_order([(n, d) for n, d, _ in rows])
    known = [(n, d) for k, (n, d, _) in enumerate(rows) if k in ok]
    for k, (n, d, i) in enumerate(rows):
        if k not in ok and i >= 0:
            pages[i]['flags'].append(f'stamp read as {d}, which does not fit the pages around it')
            pages[i]['read'] = None
    for p in pages:
        if p.get('checked'):                                 # read off the photo by a person
            p['final'] = p['checked']
            continue
        if p['read']:
            p['final'] = p['read']
            if p.get('by_day'):
                p['between'] = [p['read'], p['read']]
            continue
        lo, hi = month + '-01', month_last(month)
        if p['n'] is not None:
            lo = max([d for n, d in known if n <= p['n']], default=lo)
            hi = min([d for n, d in known if n >= p['n']], default=hi)
        p['final'], p['between'] = lo, [lo, hi]
    for n, c in collections.Counter(p['n'] for p in pages if p['n'] is not None).items():
        if c > 1:
            for p in pages:
                if p['n'] == n:
                    p['flags'].append(f'red page number {n} appears {c} times')


def q(v) -> str:
    return 'null' if v is None else json.dumps(v, ensure_ascii=False)


def slugs_for(names, projects):
    known = {}
    for line in projects:
        slug, name = line[2:].split(': ', 1)
        known[slug.lower()] = known[name.lower()] = slug
    return list(dict.fromkeys(known[n.lower()] for n in names if n.lower() in known))


def hold_within(rows, near, keep=()):
    """Later near copies inside the batch itself."""
    kept = []
    for r in rows:
        if r['status'] == 'new':
            twin = next((k for k in kept if (img.hamming(r['dhash'], k['dhash']) or 0) <= near and r['dhash']), None)
            if twin and Path(r['path']).name not in keep:
                r.update(status='near_copy_in_folder', same_as=twin['path'])
            else:
                kept.append(r)
    return kept


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--photos', type=Path, required=True)
    ap.add_argument('--facility', type=Path, required=True)
    ap.add_argument('--work', type=Path, required=True)
    ap.add_argument('--max-usd', type=float, required=True)
    ap.add_argument('--workers', type=int, default=5)
    ap.add_argument('--near', type=int, default=img.DEFAULT_NEAR)
    ap.add_argument('--dry-run', action='store_true', help='sort the photos and stop; no model, no writes to notella')
    ap.add_argument('--keep', nargs='+', default=[], metavar='PHOTO', help='near copies that a person says are pages of their own')
    ap.add_argument('--dates', type=Path, help='JSON {photo name: YYYY-MM-DD}, dates a person read off the photos')
    ap.add_argument('--read-only', action='store_true', help='read and date the pages, write the report, create nothing')
    ap.add_argument('--open-todos', action='store_true', help='put the to-dos of these pages in the open lists')
    ap.add_argument('--real', action='store_true')
    a = ap.parse_args()
    photos, fac, work = (p.expanduser().resolve() for p in (a.photos, a.facility, a.work))
    m = re.fullmatch(r'(\d\d)-(\d\d)', photos.name)
    if not m or not 1 <= int(m[1]) <= 12:
        sys.exit('the photo folder must be named MM-YY')
    if not (fac / 'manifest.yaml').exists():
        sys.exit('--facility is not a notella folder')
    if fac == Path('~/Documents/notella').expanduser().resolve() and not a.real:
        sys.exit('that is the real notella; add --real if you mean it')
    if any(work == r or r in work.parents for r in (photos, fac)):
        sys.exit('--work must be outside the photos and notella')
    month, root = f'20{m[2]}-{m[1]}', str(fac)

    # 1 what is new
    files = sorted(str(p) for p in photos.iterdir() if p.suffix.lower() in ('.jpg', '.jpeg') and not p.name.startswith('.'))
    other = [p.name for p in photos.iterdir() if not p.name.startswith('.') and str(p) not in files]
    hashed = img.pool_map(img._hash_worker, [(f, True) for f in files], None)
    rows = img.classify_files(hashed, img.facility_index(root, None), a.near, 'copy_in_folder')
    for r in rows:                                          # a person looked: a page of its own after all
        if Path(r['path']).name in a.keep and r['status'] == 'near_duplicate':
            r['status'] = 'new'
    new = hold_within(rows, a.near, a.keep)
    held = [{k: r.get(k) for k in ('path', 'status', 'page_id', 'same_as', 'distance', 'error') if r.get(k) is not None}
            for r in rows if r['status'] != 'new']
    print(f'{month}: {len(files)} photos, {len(new)} new, {dict(collections.Counter(r["status"] for r in rows if r["status"] != "new"))}'
          + (f', not photos: {other}' if other else ''))
    if a.dry_run or not new:
        print(json.dumps(held, indent=1))
        return 0

    # 2 read them
    src, run = work / 'src', work / 'run'
    todo = []
    for r in new:
        t = Path(r['path']).stem
        r['tmp'] = t
        d = src / 'pages' / t
        (d / 'raw').mkdir(parents=True, exist_ok=True)
        shutil.copyfile(r['path'], d / 'raw' / 'page.jpg')
        (d / 'meta.yaml').write_text(f'id: {t}\npage_date_year: {month[:4]}\n')
        todo.append(t)
    shutil.copyfile(fac / 'manifest.yaml', src / 'manifest.yaml')
    (work / 'ids.json').write_text(json.dumps(todo))
    subprocess.run([sys.executable, str(HERE / 'two_pass.py'), '--src', str(src), '--out', str(run), '--pages', str(work / 'ids.json'),
                    '--max-usd', str(a.max_usd), '--workers', str(a.workers)])
    batch, failed = [], []
    checked = json.loads(a.dates.read_text()) if a.dates else {}
    for r in new:
        d = run / 'pages' / r['tmp']
        if not (d / 'actions.json').exists():
            failed.append(r['path'])
            continue
        art = {n: json.loads((d / f'{n}.json').read_text()) for n in ARTIFACTS if (d / f'{n}.json').exists()}
        info = json.loads((d / 'info.json').read_text())
        batch.append({**r, 'art': art, 'info': info, 'date': numeric_date(art['transcribe']['extractedDateRaw'], month) or art['transcribe']['extractedDate'] or day_in_month(art['transcribe']['extractedDateRaw'], month),
                      'n': red_number(info.get('red_stamp'), month), 'flags': [],
                      'daily': int((re.search(r'\d+', str(art['transcribe']['extractedPageNumber'] or '')) or [0])[0]),
                      'checked': checked.get(Path(r['path']).name)})

    # 3 date them
    anchors = []
    for pid in img.list_page_ids(root):
        if pid[:7] == month:
            t = img.read_text(os.path.join(root, 'pages', pid, 'meta.yaml'))
            n = img.meta_field(t, 'page_number_series')
            if n and n.isdigit() and not img.meta_block(t, 'date_inferred'):
                anchors.append((int(n), pid[:10]))
    for p in batch:
        away = other_month(p['date'], p['info'].get('red_stamp'), month)
        if away and not p['checked']:
            p['checked'], p['series'] = away
            p['flags'].append(f'found in the {month} folder; stamp and red number both say {away[0][:7]}')
        elif (p['date'] or '')[:7] != month:
            p['date'] = folder_year(p['art']['transcribe']['extractedDateRaw'], month) or p['date']
    mend_numbers(batch)                                     # still in scan order
    same_day(batch, month)
    date_pages(batch, anchors, month)
    batch.sort(key=lambda p: (p['final'], p['n'] or 9999, p['path']))

    if a.read_only:
        plan = [{'photo': Path(p['path']).name, 'red': p['info'].get('red_stamp'), 'n': p['n'], 'daily': p['daily'], 'stamp': p['art']['transcribe']['extractedDateRaw'],
                 'date': p['final'], 'between': p.get('between'), 'turned': p['info'].get('turns') or None, 'flags': p['flags']} for p in batch]
        (work / 'plan.json').write_text(json.dumps({'pages': plan, 'held': held, 'failed': failed}, indent=1, ensure_ascii=False))
        print(f'read {len(batch)}, failed {len(failed)}; nothing created, see {work / "plan.json"}')
        return 1 if failed else 0

    # 4 create them, holding the run lock so the usual pipeline keeps out
    lock = fac / 'locks' / 'orchestrator.lock'
    lock.parent.mkdir(exist_ok=True)
    try:
        with open(lock, 'x') as f:
            json.dump({'actor': ACTOR, 'acquired': img.now_iso(), 'ttl_seconds': 7200}, f)
    except FileExistsError:
        sys.exit(f'notella is busy ({lock}); the readings are kept, run this again later')
    made = []
    try:
        _, projects, _ = tp.manifest_hints(fac)
        entries = collections.defaultdict(list)
        for p in batch:
            entries[p['final']].append(p)
        for day, members in entries.items():
            ent = f'ent_{day}-' + short_id(f'{day}T00:00:00Z|{min(Path(x["path"]).name for x in members)}')
            for p in members:
                p['id'] = make_page(fac, p, ent, day, month, projects, a.open_todos)
                made.append(p)
            e = fac / 'entries' / ent
            e.mkdir(parents=True, exist_ok=True)
            img.atomic_write_bytes(str(e / 'meta.yaml'), (
                f'schema_version: "0.1.0"\nid: {ent}\ncreated_at: {img.now_iso()}\npage_order:\n'
                + ''.join(f'  - {p["id"]}\n' for p in circled_order(members))
                + 'title: null\nsummary: null\ntags: []\nproject_attributions: []\n').encode())
        env = {**os.environ, 'NL_DIR': root}
        ids = [p['id'] for p in made]
        call = lambda *c: subprocess.run([sys.executable, *c], env=env, capture_output=True, text=True)
        s = call(str(SCRIPTS / 'notella_images.py'), 'scan', '--pages', *ids)
        g = call(str(SCRIPTS / 'notella_run.py'), 'advance', '--pages', ','.join(ids))
        print(s.stdout.strip(), s.stderr[-400:], g.stdout.strip(), g.stderr[-400:], sep='\n')
        log_calls(fac, run, {p['tmp']: p['id'] for p in made})
        count(fac)
    finally:
        lock.unlink(missing_ok=True)

    report = {'month': month, 'photos': len(files), 'imported': len(made), 'held': held, 'failed': failed, 'not_photos': other,
              'pages': [{'id': p['id'], 'photo': Path(p['path']).name, 'red': p['info'].get('red_stamp'), 'stamp': p['art']['transcribe']['extractedDateRaw'],
                         'between': p.get('between'), 'turned': p['info'].get('turns') or None, 'flags': p['flags']} for p in made]}
    (work / 'report.json').write_text(json.dumps(report, indent=1, ensure_ascii=False))
    print(f'imported {len(made)}, held {len(held)}, failed {len(failed)}, dated by position {sum("between" in p for p in made)}, '
          f'flagged {sum(bool(p["flags"]) for p in made)}')
    return 1 if failed else 0


def close_actions(art: dict):
    """To-dos from years ago stay readable on the page (First-Pass) but not in the open lists, which read
    actions.json. An empty list there also stops the app falling back to the first-pass ones."""
    acts = art['actions']
    old = acts.get('actions') or []
    seen = art['first-pass'].setdefault('action_intelligence', [])
    have = {a.get('task') for a in seen}
    seen += [a for a in old if a.get('task') not in have]
    art['actions'] = {**acts, 'actions': [], 'old_actions': old, 'closed': 'imported from the backlog; not open'}


def make_page(fac, p, ent, day, month, projects, keep_open=False) -> str:
    raw = Path(p['path'])
    seed, n = f'{day}|{p["sha256"][:16]}', 4
    while (fac / 'pages' / f'{day}-{short_id(seed, n)}').exists():
        n += 1                                              # exact copies were skipped, so this is a clash of short ids
    pid, now, art = f'{day}-{short_id(seed, n)}', img.now_iso(), p['art']
    tmp = fac / 'pages' / f'.import-{pid}'
    shutil.rmtree(tmp, ignore_errors=True)
    (tmp / 'raw').mkdir(parents=True)
    (tmp / 'derived').mkdir()
    shutil.copyfile(raw, tmp / 'raw' / 'page.jpg')
    if img.sha256_file(str(tmp / 'raw' / 'page.jpg')) != p['sha256']:
        raise RuntimeError(f'copy of {raw} does not match')
    scratch = tmp / 'scratch'
    scratch.mkdir()
    page, thumb = img.render_derived(str(raw), 0, 'none', img.thumb_max_dim(str(fac)), str(scratch))
    shutil.move(page, tmp / 'derived' / 'page.jpg')
    shutil.move(thumb, tmp / 'derived' / 'thumb.jpg')
    shutil.rmtree(scratch)
    art['classify']['orientation'] = {'rotate': 0, 'flip': 'none', 'confidence': 0.9, 'evidence': 'checked before reading'}
    if p.get('between'):                                    # an inferred date must not look like one read off the page
        art['metadata']['date'] = art['transcribe']['extractedDate'] = None
    else:
        art['metadata']['date'] = art['transcribe']['extractedDate'] = day
    if not keep_open:
        close_actions(art)
    art['composition'] = {'zones': [], 'visual_hierarchy': [], 'stub': True, 'schema_version': '0.1.0', 'model': None,
                          'generated_at': now, 'note': 'not made for pages imported from the backlog'}
    for name, body in art.items():
        (tmp / f'{name}.json').write_text(json.dumps({**body, 'page_id': pid}, indent=2, ensure_ascii=False))
    md, daily = art['metadata'], re.search(r'\d+', str(art['transcribe']['extractedPageNumber'] or ''))
    lst = lambda k, v: f'{k}: []\n' if not v else f'{k}:\n' + ''.join(f'- {q(x)}\n' for x in v)
    mix = art['classify']['content_mix']
    meta = (f'schema_version: "0.1.0"\nid: {pid}\nentry_id: {ent}\nphase: read\n'
            # "archived" means its day is closed: the planner owes it no daily brief
            f'phase_before: archived\nphase_history:\n  read: {now}\nimport_batch: backlog-{month}\n'
            f'source_filename: {q(raw.name)}\nsource_capture_time: {day}T00:00:00Z\ningested_at: {now}\n'
            f'page_date_stamp: {q(None if p.get("between") else day[5:])}\npage_date_year: {day[:4]}\n'
            f'page_number_daily: {int(daily[0]) if daily else "null"}\npage_number_series: {next((x for x in (p["n"], p.get("series")) if x is not None), "null")}\n'
            'content_mix:\n' + ''.join(f'  {k}: {v}\n' for k, v in mix.items()) + 'confidence: null\n'
            + lst('tags', md['tags']) + lst('project_attributions', slugs_for(md['projects'], projects))
            + 'person_attributions: []\nlinks_to: []\n' + lst('errors', p['flags']))
    if p.get('between'):
        meta += f'date_inferred:\n  from: page numbers\n  earliest: {p["between"][0]}\n  latest: {p["between"][1]}\n'
    (tmp / 'meta.yaml').write_text(meta)
    tmp.rename(fac / 'pages' / pid)
    size = raw.stat().st_size
    w, h, _ = img.image_props(str(raw))
    img.write_event(str(fac), 'page.intake', pid, {
        'source_filename': raw.name, 'source_capture_time': f'{day}T00:00:00Z', 'size_bytes': size, 'width_px': w, 'height_px': h,
        'decoded_to_jpg': True, 'import_batch': f'backlog-{month}'}, lambda _d: f'{pid}|{raw.name}|{size}', ent)
    turns = p['info'].get('turns') or []
    if len(turns) == 1:
        code, _, lines = img.fix_page(str(fac), pid, turns[0]['rotate'], turns[0]['flip'], False, False)
        if code:
            raise RuntimeError(f'{pid}: {lines}')
    elif turns:
        p['flags'].append('turned twice before reading; the page image in notella is not turned')
    return pid


def log_calls(fac, run, ids):
    """One line per model call, in the shape the app's cost page reads. A call already logged is left alone."""
    log = str(fac / 'logs' / 'llm-calls.ndjson')
    seen = {r.get('run_id') for r in img.read_ndjson(log)}
    for i, line in enumerate((run / 'calls.ndjson').read_text().splitlines()):
        c = json.loads(line)
        rid = f'two-pass:{c["page"]}:{c["task"]}:{c["at"]}'
        if c['page'] not in ids or rid in seen:
            continue
        write = c.get('cache_write', 0)
        img.append_line(log, {
            'logged_at': img.now_iso(), 'actor': ACTOR, 'task': 'two-pass-' + c['task'], 'page_id': ids[c['page']], 'alias': c['alias'],
            'model': c['model'], 'tokens': {'input': c['tokens_in'] - c['cache_read'] - write, 'output': c['tokens_out'],
                                            'cache_creation': write, 'cache_creation_1h': c.get('cache_write_1h', 0), 'cache_read': c['cache_read']},
            'requests': 1, 'duration_ms': int(c['seconds'] * 1000), 'measured': True, 'source': 'claude-p', 'run_id': rid,
            'through': c['at'], 'status': 'error' if c['error'] else 'complete', 'client': 'claude-code', 'logged_by': ACTOR})


def count(fac):
    """Recount pages in state.json from the pages themselves."""
    path = str(fac / 'state.json')
    s = img.read_json(path, {}) or {}
    phases = collections.Counter()
    for pid in img.list_page_ids(str(fac)):
        phases[img.meta_field(img.read_text(os.path.join(str(fac), 'pages', pid, 'meta.yaml')), 'phase')] += 1
    c = s.setdefault('counters', {})
    c['pages_total'], c['pages_by_phase'] = sum(phases.values()), dict(phases)
    s['last_intake_at'] = img.now_iso()
    img.atomic_write_json(path, s)


if __name__ == '__main__':
    sys.exit(main())
