#!/usr/bin/env python3
"""Short weekly and monthly briefs for imported old pages (experiment; not a live skill).

    python3 brief_old.py --dir /a/copy/of/notella --month 2025-06 --max-usd 3

One model call per ISO week that touches the month, straight from the pages, in
parallel; then one for the month. Unlike the live briefs there is no daily, no
carried item, no task and no advice, so no week waits for another.

Code, not the model, sets counts, dates and theme weights, and rejects a page id
that was not given, a decision quote that is not on its page, and a person who is
not named on the cited page. A brief that exists is never overwritten.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import json
import re
import sys
from collections import Counter
from pathlib import Path

from two_pass import Caller, Stop, ask, now

HERE = Path(__file__).resolve().parent
ACTOR = 'notella-brief-old'


def norm(s: str) -> str:
    return ' '.join(re.findall(r'\w+', str(s).lower()))


def iso_week(day: str) -> str:
    y, w, _ = dt.date.fromisoformat(day).isocalendar()
    return f'{y}-W{w:02d}'


def load_pages(root: Path) -> list[dict]:
    out = []
    for d in sorted((root / 'pages').iterdir()):
        if not (d / 'metadata.json').exists() or not (d / 'transcribe.json').exists():
            continue
        meta = (d / 'meta.yaml').read_text()
        if re.search(r'^duplicate_of:\s*\S', meta, re.M):
            continue
        m = json.loads((d / 'metadata.json').read_text())
        cap = re.search(r'^source_capture_time:\s*"?(\d{4}-\d\d-\d\d)', meta, re.M)
        day = str(m.get('date') or (cap and cap.group(1)) or d.name[:10])[:10]
        try:
            dt.date.fromisoformat(day)
        except ValueError:
            continue
        text = json.loads((d / 'transcribe.json').read_text()).get('cleanedTranscript') or ''
        num = re.match(r'\d+', str(m.get('pageNumber') or ''))
        out.append({'id': d.name, 'date': day, 'n': int(num.group()) if num else 999, 'title': m.get('title') or '',
                    'summary': m.get('summary') or '', 'projects': m.get('projects') or [],
                    'text': re.sub(r'\s*<!--.*?-->', '', text)})
    return sorted(out, key=lambda p: (p['date'], p['n'], p['id']))


def show(p: dict) -> str:
    return f"### {p['id']} ({p['date']})\nTitle: {p['title']}\nSummary: {p['summary']}\nText:\n{p['text']}\n"


def prompt(period: str) -> str:
    week = period == 'week'
    v = {'period': period, 'themes': '2 to 5, fewer when there are few pages' if week else '3 to 7',
         'ideas': '5' if week else '8',
         'length': '60 to 150 words' if week else '150 to 300 words, in 2 to 4 paragraphs: what the month was about and how it moved from week to week'}
    s = (HERE / 'brief-prompt.md').read_text()
    for k, x in v.items():
        s = s.replace('{{' + k + '}}', x)
    return s


def checker(pages: list[dict]):
    by = {p['id']: norm(' '.join((p['title'], p['summary'], p['text']))) for p in pages}
    raw = {p['id']: norm(p['text']) for p in pages}

    def check(d: dict) -> None:
        if len(str(d['summary']).split()) < 15:
            raise ValueError('summary is too short')
        if not d['themes']:
            raise ValueError('no themes')
        for kind in ('themes', 'ideas', 'people'):
            for x in d[kind]:
                bad = [i for i in x['pages'] if i not in by]
                if bad or not x['pages']:
                    raise ValueError(f'{kind}: unknown or missing page id {bad}')
        for x in d['decisions']:
            if x['page'] not in by:
                raise ValueError(f"decisions: unknown page id {x['page']}")
            if len(norm(x['quote']).split()) < 3 or f" {norm(x['quote'])} " not in f" {raw[x['page']]} ":
                raise ValueError(f"decisions: quote is not on {x['page']}: {x['quote']}")
        for x in d['people']:
            words = norm(x['name']).split()
            if not words or not any(all(f' {w} ' in f' {by[i]} ' for w in words) for i in x['pages']):
                raise ValueError(f"people: {x['name']} is not named on {x['pages']}")
        loose = re.findall(r'\d{4}-\d\d-\d\d-[a-z0-9]{4}', d['summary'])
        if loose:
            raise ValueError('summary contains page ids')
    return check


def weigh(n: int, total: int) -> str:
    if n >= 3 and n / total >= 0.4:
        return 'primary'
    return 'secondary' if n >= 2 else 'minor'


def tidy(decisions: list, people: list, pages: list[dict]) -> tuple[list, list]:
    """Drop initials and people who are only in our own summary; clean marks out of quotes."""
    raw = {p['id']: norm(p['text']) for p in pages}
    people = [x for x in people if len(norm(x['name'])) > 1
              and any(all(f' {w} ' in f' {raw[i]} ' for w in norm(x['name']).split()) for i in x['pages'])]
    return [{**x, 'quote': re.sub(r'~~|\*\*|[`#]', '', x['quote']).strip()} for x in decisions], people


def shape(d: dict, pages: list[dict], model: str) -> dict:
    decisions, people = tidy(d['decisions'], d['people'], pages)
    days = sorted({p['date'] for p in pages})
    themes = [{'theme': t['theme'], 'weight': weigh(len(set(t['pages'])), len(pages)), 'evolution': t['what'],
               'evidence_pages': sorted(set(t['pages'])), 'pages_count': len(set(t['pages']))} for t in d['themes']]
    themes.sort(key=lambda t: -t['pages_count'])
    return {'schema_version': '0.1.0', 'kind': 'short', 'source': 'pages', 'dates_covered': days, 'days_with_data': len(days),
            'total_pages': len(pages), 'page_ids': [p['id'] for p in pages], 'generated_at': now(), 'generated_by': ACTOR,
            'model': model, 'executive_summary': d['summary'].strip(), 'key_themes': themes, 'decisions': decisions,
            'ideas_and_insights': d['ideas'], 'people_and_relationships': people,
            'pages_by_project': dict(Counter(x for p in pages for x in p['projects']).most_common()),
            'action_items_open': {'high': [], 'medium': [], 'low': []}, 'suggested_focus': []}


def count(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def render(title: str, b: dict) -> str:
    link = lambda ids: ' '.join(f'[{i}](../pages/{i}/)' for i in ids)
    out = [f'# {title}', '', f"{count(b['total_pages'], 'page')} on {count(b['days_with_data'], 'day')} · short brief of old pages · generated {b['generated_at']}",
           '', '## Summary', '', b['executive_summary'], '', '## Themes', '']
    for t in b['key_themes']:
        out += [f"### {t['theme']} `{t['weight']}`", '', t['evolution'], '', link(t['evidence_pages']), '']
    for head, rows in (('Decisions', [f"- {x['decision']} (“{x['quote']}”) {link([x['page']])}" for x in b['decisions']]),
                       ('Ideas', [f"- {x['idea']} {link(x['pages'])}" for x in b['ideas_and_insights']]),
                       ('People', [f"- **{x['name']}**: {x['context']} {link(x['pages'])}" for x in b['people_and_relationships']])):
        if rows:
            out += [f'## {head}', '', *rows, '']
    return '\n'.join(out + [f"_{ACTOR} · {b['model']}_", ''])


def write(root: Path, sub: str, key: str, title: str, b: dict) -> None:
    (root / sub).mkdir(exist_ok=True)
    for ext, s in (('md', render(title, b)), ('json', json.dumps(b, indent=2, ensure_ascii=False) + '\n')):
        with (root / sub / f'{key}.{ext}').open('x') as f:    # never over an existing brief
            f.write(s)


def log_usage(root: Path, rows: list[dict]) -> None:
    """The facility's own usage log, so the app's cost view is right."""
    with (root / 'logs' / 'llm-calls.ndjson').open('a') as f:
        for r in rows:
            f.write(json.dumps({'logged_at': now(), 'actor': ACTOR, 'task': r['task'], 'period': r['page'], 'alias': r['alias'],
                                'model': r['model'], 'tokens': {'input': r['tokens_in'] - r['cache_read'] - r['cache_write'],
                                'output': r['tokens_out'], 'cache_creation': r['cache_write'],
                                'cache_creation_1h': r['cache_write_1h'], 'cache_read': r['cache_read']}, 'requests': 1,
                                'duration_ms': round(r['seconds'] * 1000), 'measured': True, 'source': 'claude-p',
                                'run_id': f"brief-old:{r['page']}:{r['task']}:{r['at']}", 'through': r['at'],
                                'status': 'error' if r['error'] else 'complete', 'client': 'claude-code',
                                'logged_by': ACTOR}, separators=(',', ':')) + '\n')


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument('--dir', required=True, type=Path)
    a.add_argument('--month', required=True, action='append', help='YYYY-MM, repeatable')
    a.add_argument('--max-usd', type=float, default=3)
    a.add_argument('--model', default='opus')
    a.add_argument('--effort', default='medium')
    a.add_argument('--jobs', type=int, default=5)
    a.add_argument('--dry-run', action='store_true')
    o = a.parse_args()
    root = o.dir.expanduser().resolve()
    pages = load_pages(root)
    weeks: dict[str, list] = {}
    for p in pages:
        weeks.setdefault(iso_week(p['date']), []).append(p)
    want = sorted({iso_week(p['date']) for p in pages if p['date'][:7] in o.month})
    todo = [w for w in want if not (root / 'weekly' / f'{w}.json').exists()]
    print(f'{len(want)} weeks, {len(todo)} to write:', ', '.join(f'{w} ({len(weeks[w])} pages)' for w in todo))
    if o.dry_run:
        return 0
    lock = root / 'locks' / 'orchestrator.lock'
    lock.parent.mkdir(exist_ok=True)
    try:
        with lock.open('x') as f:
            f.write(json.dumps({'actor': ACTOR, 'acquired_at': now()}))
    except FileExistsError:
        sys.exit(f'notella is busy ({lock}); run this again later')
    calls = root / 'logs' / 'brief-old-calls.ndjson'
    before = len(calls.read_text().splitlines()) if calls.exists() else 0
    try:
        return run(o, root, pages, weeks, todo, Caller(calls, o.max_usd, o.effort))
    finally:
        rows = [json.loads(l) for l in calls.read_text().splitlines()[before:]] if calls.exists() else []
        log_usage(root, rows)
        lock.unlink(missing_ok=True)


def run(o, root: Path, pages: list[dict], weeks: dict, todo: list[str], call: Caller) -> int:
    failed = []

    def week(w: str) -> None:
        ps = weeks[w]
        d, model = ask(call, checker(ps), w, 'weekly', o.model, prompt('week'), f'Week {w}\n\n' + '\n'.join(map(show, ps)))
        b = {'iso_week': w, 'week': w, **shape(d, ps, model)}
        write(root, 'weekly', w, f"Week {w} ({ps[0]['date']} to {ps[-1]['date']})", b)

    def month(m: str) -> None:
        ps = [p for p in pages if p['date'][:7] == m]
        ws = sorted({iso_week(p['date']) for p in ps})
        old = []
        for w in ws:
            b = json.loads((root / 'weekly' / f'{w}.json').read_text())
            old.append({'week': w, 'summary': b['executive_summary'], 'themes': [t['theme'] for t in b['key_themes']]})
        text = f'Month {m}\n\nWeekly briefs (a week at the edge can hold days of another month; leave those out):\n' \
               f'{json.dumps(old, ensure_ascii=False)}\n\nPages\n\n' + '\n'.join(map(show, ps))
        d, model = ask(call, checker(ps), m, 'monthly', o.model, prompt('month'), text)
        b = {'month': m, 'weeks_covered': ws, 'partial': False, **shape(d, ps, model)}
        b['narrative'] = b['executive_summary']
        write(root, 'monthly', m, dt.date.fromisoformat(m + '-01').strftime('%B %Y'), b)

    for fn, keys in ((week, todo), (month, [m for m in o.month if not (root / 'monthly' / f'{m}.json').exists()])):
        if failed:
            print('month skipped: a week failed')
            break
        with cf.ThreadPoolExecutor(o.jobs) as ex:
            jobs = {ex.submit(fn, k): k for k in keys}
            for j in cf.as_completed(jobs):
                try:
                    j.result()
                    print('written', jobs[j], flush=True)
                except (Stop, Exception) as e:
                    failed.append(jobs[j])
                    print('FAILED', jobs[j], e, flush=True)
    print(f'spent ${call.spent:.2f}')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
