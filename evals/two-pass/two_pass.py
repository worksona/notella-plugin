#!/usr/bin/env python3
"""Two-pass reading for old notebook pages (experiment; not a live skill).

    python3 two_pass.py --src ~/Documents/notella --out /some/copy --pages pages.json --max-usd 5

upright (haiku, small image)  ->  read (photo, sonnet)  ->  meaning (text, sonnet)

--src is only read. --out gets pages/<id>/ with the same artifact files the
notella skills write, so the app can open it. The script refuses an --out inside
--src. A page with finished files is skipped, so a stopped run can be restarted.
Every model call is logged to <out>/calls.ndjson with its tokens, seconds and
list-price cost. Calls go through `claude -p` with no tools, settings or MCP, on
whatever sign-in Claude Code has. Stdlib only; images are turned with macOS sips.
"""
from __future__ import annotations

import argparse
import base64
import concurrent.futures as cf
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
# list price per million tokens: input, output
PRICE = {'haiku': (0.10, 0.50), 'sonnet': (2.0, 10.0), 'opus': (4.0, 20.0)}
ROLES = {'container', 'process', 'decision', 'flow', 'dependency', 'unknown'}
RELS = {'causal', 'flow', 'dependency', 'sequence', 'association'}
MONTHS = {m: i + 1 for i, m in enumerate('jan feb mar apr may jun jul aug sep oct nov dec'.split())}
LOCK = threading.Lock()


class Stop(Exception):
    """Spend cap reached or the account refused: stop the whole run."""


# ---------- model call ----------

class Caller:
    def __init__(self, log: Path, cap: float, effort: str):
        self.log, self.cap, self.effort = log, cap, effort
        self.spent = 0.0
        if log.exists():
            self.spent = sum(json.loads(l)['usd_claude_code'] for l in log.read_text().splitlines() if l.strip())

    def __call__(self, page: str, task: str, model: str, system: str, text: str, image: Path | None = None) -> dict:
        with LOCK:
            if self.spent >= self.cap:
                raise Stop(f'spend cap ${self.cap} reached (${self.spent:.2f})')
        content = []
        if image:
            content.append({'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/jpeg',
                                                        'data': base64.b64encode(image.read_bytes()).decode()}})
        content.append({'type': 'text', 'text': text})
        msg = json.dumps({'type': 'user', 'message': {'role': 'user', 'content': content}}) + '\n'
        cmd = ['claude', '-p', '--model', model, '--effort', self.effort, '--system-prompt', system, '--tools', '',
               '--strict-mcp-config', '--setting-sources', '', '--disable-slash-commands', '--no-session-persistence',
               '--input-format', 'stream-json', '--output-format', 'stream-json', '--verbose']
        t = time.time()
        with tempfile.TemporaryDirectory() as cwd:   # no project files or CLAUDE.md in reach
            r = subprocess.run(cmd, input=msg, capture_output=True, text=True, timeout=400, cwd=cwd)
        res = None
        for line in r.stdout.splitlines():
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get('type') == 'result':
                res = d
        if res is None:
            raise RuntimeError(f'no result from claude (exit {r.returncode}): {r.stderr[-300:]}')
        u = res.get('usage') or {}
        tin = u.get('input_tokens', 0) + u.get('cache_creation_input_tokens', 0) + u.get('cache_read_input_tokens', 0)
        tout = u.get('output_tokens', 0)
        pin, pout = PRICE[model]
        rec = {'at': now(), 'page': page, 'task': task, 'alias': model, 'model': next(iter(res.get('modelUsage') or {}), model),
               'effort': self.effort, 'tokens_in': tin, 'cache_read': u.get('cache_read_input_tokens', 0), 'cache_write': u.get('cache_creation_input_tokens', 0),
               'cache_write_1h': (u.get('cache_creation') or {}).get('ephemeral_1h_input_tokens', 0), 'tokens_out': tout,
               'thinking': (u.get('output_tokens_details') or {}).get('thinking_tokens'), 'seconds': round(time.time() - t, 1),
               'usd_claude_code': res.get('total_cost_usd') or 0.0,
               'usd_api': (tin * pin + tout * pout) / 1e6, 'usd_batch': (tin * pin + tout * pout) / 2e6,
               'stop': res.get('stop_reason'), 'error': bool(res.get('is_error'))}
        with LOCK:
            self.spent += rec['usd_claude_code']
            with self.log.open('a') as f:
                f.write(json.dumps(rec) + '\n')
        if res.get('is_error'):
            m = str(res.get('result'))[:300]
            raise (Stop if re.search(r'limit|credit|auth|login', m, re.I) else RuntimeError)(m)
        return {'text': res.get('result') or '', 'model': rec['model']}


def parse_json(s: str) -> dict:
    a, b = s.find('{'), s.rfind('}')
    if a < 0 or b < a:
        raise ValueError('no JSON object')
    d = json.loads(s[a:b + 1], strict=False)
    if not isinstance(d, dict):
        raise ValueError('not an object')
    return d


def ask(call, check, page, task, model, system, text, image=None):
    """One call, and one retry that names what was wrong."""
    note = ''
    for attempt in (1, 2):
        out = call(page, task if attempt == 1 else task + '-retry', model, system, text + note, image)
        try:
            d = parse_json(out['text'])
            check(d)
            return d, out['model']
        except (ValueError, TypeError, KeyError, IndexError, AttributeError) as e:
            err = e
            note = f'\n\nA previous reply was rejected ({str(e)[:160]}). Return one valid JSON object, with quotes inside strings escaped.'
    raise ValueError(f'{task}: {err}')


# ---------- small helpers ----------

def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def sips(*a):
    subprocess.run(['sips', *map(str, a)], check=True, capture_output=True)


def clamp(v, d=0.5):
    try:
        return max(0.0, min(1.0, float(v)))
    except (TypeError, ValueError):
        return d


def box(b):
    b = [max(0.0, min(1.0, float(x) / 100)) for x in b]
    if len(b) != 4:
        raise ValueError('a box needs four numbers')
    return [round(x, 3) for x in (min(b[0], b[2]), min(b[1], b[3]), max(b[0], b[2]), max(b[1], b[3]))]


def strs(v) -> list:
    return [str(x).strip() for x in (v or []) if str(x).strip()] if isinstance(v, list) else ([v] if v else [])


def resolve_date(stamp, red, fallback_year):
    """(iso date or None, warning or None). The year comes from the stamp when written."""
    if not stamp:
        return None, 'no date stamp'
    s = str(stamp).lower().strip(" .'\"")
    y = mo = d = None
    m = re.search(r'(\d{4})-(\d{1,2})-(\d{1,2})', s)
    if m:
        y, mo, d = map(int, m.groups())
    else:
        m = re.search(r"([a-z]{3})[a-z]*\.?\s*(\d{1,2})(?:\D+(\d{4}|\d{2}))?\s*$", s)
        if m and m[1] in MONTHS:
            mo, d, y = MONTHS[m[1]], int(m[2]), m[3]
        else:
            m = re.search(r"(\d{1,2})\s*([a-z]{3})[a-z]*(?:\D+(\d{4}|\d{2}))?\s*$", s)
            if m and m[2] in MONTHS:
                d, mo, y = int(m[1]), MONTHS[m[2]], m[3]
            else:
                m = re.fullmatch(r'(\d{1,2})[-/. ](\d{1,2})(?:[-/. ](\d{4}|\d{2}))?', s)
                if not m:
                    return None, f'cannot read date stamp {stamp!r}'
                mo, d, y = int(m[1]), int(m[2]), m[3]
    y = int(y) if y else fallback_year
    if not y:
        return None, f'no year for {stamp!r}'
    y += 2000 if y < 100 else 0
    try:
        iso = dt.date(y, mo, d).isoformat()
    except ValueError:
        return None, f'impossible date {stamp!r}'
    warn = None
    m = re.match(r'\s*(\d{1,2})\s*[-/.]', str(red or ''))
    if m and int(m[1]) != mo:
        warn = f'date stamp {stamp!r} and red stamp {red!r} name different months'
    if fallback_year and abs(y - fallback_year) > 1:
        warn = f'year {y} is far from the capture year {fallback_year}'
    return iso, warn


def manifest_hints(root: Path):
    """Owner, project lines and people lines, read without a YAML library."""
    s = (root / 'manifest.yaml').read_text()
    owner = re.search(r'^\s+owner:\s*(.+)$', s, re.M)
    sec = lambda k: (re.search(rf'^{k}:\n((?:[- ].*\n|\n)*)', s, re.M) or [None, ''])[1]
    projects = [f'- {m[1].strip()}: {m[2].strip()}' for m in re.finditer(r'- slug:\s*(.+)\n\s+name:\s*(.+)', sec('projects'))]
    people = []
    for blk in re.split(r'^- canonical:', sec('people_aliases'), flags=re.M)[1:]:
        ls = blk.splitlines()
        name = ls[0].strip()
        al = sorted({x.strip()[2:].strip() for x in ls[1:] if x.strip().startswith('- ')} - {name, name.lower()})
        people.append(f'- {name}' + (f' (also: {", ".join(al)})' if al else ''))
    return (owner[1].strip() if owner else 'the note-taker'), projects, people


# ---------- checks ----------

def check_upright(d):
    if d['rotate'] not in (0, 90, 180, 270) or d['flip'] not in ('none', 'horizontal', 'vertical'):
        raise ValueError('bad rotate or flip')


def check_read(d):
    if d.get('upright') is False:
        return
    if not isinstance(d['lines'], list) or not all(isinstance(x, str) for x in d['lines']):
        raise ValueError('lines must be a list of strings')
    if len(d['mix']) != 4:
        raise ValueError('mix needs four numbers')
    g = d.get('diagrams')
    if g:
        for n in g.get('nodes') or []:
            str(n[1]), box(n[3])
        for e in g.get('edges') or []:
            e[0], e[1], e[2]
    for s in d.get('sketches') or []:
        s['subject'], box(s['box'])


def check_meaning(d):
    for k in ('title', 'summary', 'type', 'tags', 'actions'):
        d[k]
    for a in d['actions']:
        a['task'], float(a['conf'])
    for t in d['tags']:
        t[0], float(t[1])


# ---------- turning the replies into the existing artifact files ----------

def read_files(d: dict, year) -> dict:
    """classify, transcribe, diagram, sketch"""
    out = {}
    mix = dict(zip(('text', 'diagram', 'table', 'symbolic'), d['mix']))
    g, sk = d.get('diagrams') or {}, d.get('sketches') or []
    route = ['transcription', 'semantic_structuring', 'tagging']
    route += ['diagram_interpretation'] if g.get('nodes') else []
    route += ['sketch_interpretation'] if sk else []
    route += [r for s, r in (('actions', 'action_decision'), ('ideas', 'value_signal')) if s in (d.get('signals') or [])]
    out['classify'] = {'doc_type': d.get('doc_type', 'unknown'), 'content_mix': mix, 'route_plan': route,
                       'confidence': clamp(d.get('doc_conf')), 'fallback_strategy': 'none'}

    ids, cleaned, n = [], [], 0
    for line in '\n'.join(d['lines']).split('\n'):
        if line.strip() and not re.fullmatch(r'[|\s:-]+', line.strip()):
            n += 1
            ids.append((f's{n}', line))
            line = f'{line} <!-- s{n} -->'
        cleaned.append(line)
    norm = lambda s: re.sub(r'[^\w]+', ' ', str(s or '').lower()).strip()

    def span(text):
        t = norm(text)
        return next((i for i, l in ids if t and t in norm(l)), None)
    raw = re.sub(r'(?m)^\s*>\s?|^#+\s|\*\*', '', '\n'.join(d['lines']))
    iso, warn = resolve_date(d.get('stamp'), d.get('red_stamp'), year)
    out['transcribe'] = {
        'rawTranscript': raw, 'cleanedTranscript': '\n'.join(cleaned),
        'extractedDate': iso, 'extractedDateRaw': d.get('stamp'), 'extractedDateConfidence': clamp(d.get('stamp_conf'), 0),
        'extractedPageNumber': d.get('page_no'), 'extractedPageNumberSource': 'top-right' if d.get('page_no') else None,
        'transcriptConfidence': clamp(d.get('text_conf')),
        'marginalia': [{'position': m.get('pos', 'inline'), 'content': m.get('text', ''), 'target_span_id': span(m.get('at')),
                        'kind': m.get('kind', 'annotation')} for m in d.get('margin') or [] if isinstance(m, dict)],
        'emphasis': [{'span_id': span(e[0]), 'span_text': e[0], 'mark_type': e[1], 'intensity': e[2]}
                     for e in d.get('emph') or [] if isinstance(e, list) and len(e) == 3]}

    nodes, edges, seen = [], [], set()
    for i, x in enumerate(g.get('nodes') or [], 1):
        seen.add(x[0])
        nodes.append({'id': x[0], 'label': str(x[1]), 'role': x[2] if x[2] in ROLES else 'unknown', 'visual_element_id': f've_d{i}',
                      'bbox_pct': box(x[3]), 'diagram_index': x[4] if len(x) > 4 else 1})
    dropped = 0
    for x in g.get('edges') or []:
        if x[0] not in seen or x[1] not in seen:
            dropped += 1
            continue
        e = {'from': x[0], 'to': x[1], 'relation_type': x[2] if x[2] in RELS else 'association',
             'visual_element_id': f've_d{len(nodes) + len(edges) + 1}'}
        if len(x) > 3 and x[3]:
            e['label'] = x[3]
        edges.append(e)
    if nodes:
        out['diagram'] = {'nodes': nodes, 'edges': edges, 'layout_semantics': g.get('layout', ''), 'utility_statement': g.get('purpose', ''),
                          'actionability_score': clamp(g.get('actionability'), 0), 'ambiguities': strs(g.get('unclear')),
                          'diagram_count': max(1, int(g.get('count') or 1))}
    if sk:
        out['sketch'] = {'sketches': [{
            'id': f'sk_{i:03}', 'bbox_pct': box(s['box']), 'subject': s['subject'], 'technique': s.get('technique', 'line'),
            'intent': s.get('intent', 'illustrative'),
            'elements': [{'kind': 'symbol', 'label': p, 'visual_element_id': f'sk_{i:03}_e{j}'} for j, p in enumerate(strs(s.get('parts')), 1)],
            'text_association': {'adjacent_to_zone': None, 'relationship': s.get('relation', 'unrelated')},
            'affective_signal': s.get('mood', 'calm'), 'confidence': clamp(s.get('conf'))} for i, s in enumerate(sk, 1)],
            'sketch_count': len(sk), 'ambiguities': []}
    return {'files': out, 'date_warning': warn, 'dropped_edges': dropped, 'red_stamp': d.get('red_stamp')}


def meaning_input(f: dict, red, hints) -> str:
    owner, projects, people = hints
    t = f['transcribe']
    p = [f'Note-taker: {owner}', f'Page date: {t["extractedDate"] or t["extractedDateRaw"] or "unknown"}',
         'Known projects:\n' + '\n'.join(projects), 'Known people:\n' + '\n'.join(people),
         '## Transcript\n' + re.sub(r' <!-- s\d+ -->', '', t['cleanedTranscript'])]
    em = [f'- "{e["span_text"]}" ({e["mark_type"]}, {e["intensity"]})' for e in t['emphasis'] if e['intensity'] != 1]
    if em:
        p.append('## What the author emphasised\n' + '\n'.join(em))
    mg = [f'- {m["position"]}, {m["kind"]}: {m["content"]}' for m in t['marginalia']]
    if mg:
        p.append('## Margin notes\n' + '\n'.join(mg))
    if 'diagram' in f:
        g = f['diagram']
        lab = {n['id']: n['label'] for n in g['nodes']}
        for k in sorted({n['diagram_index'] for n in g['nodes']}, key=str):
            mine = {n['id'] for n in g['nodes'] if n['diagram_index'] == k}
            p.append(f'## Diagram diagram_{k}\nNodes: ' + '; '.join(lab[i] for i in lab if i in mine) + '\nLinks: '
                     + '; '.join(f'{lab[e["from"]]} -> {lab[e["to"]]} ({e["relation_type"]}{", " + e["label"] if e.get("label") else ""})'
                                 for e in g['edges'] if e['from'] in mine))
        p.append('Purpose: ' + g['utility_statement'])
    for s in f.get('sketch', {}).get('sketches', []):
        p.append(f'## Sketch {s["id"]}\n{s["subject"]}, {s["intent"]}: ' + ', '.join(e['label'] for e in s['elements']))
    return '\n\n'.join(p)


def meaning_files(d: dict, f: dict) -> dict:
    """metadata, first-pass, actions: three files from one reply"""
    t = f['transcribe']
    acts = []
    for a in d['actions']:
        exp = bool(a.get('explicit'))
        acts.append({'task': a['task'], 'owner_candidates': strs(a.get('owners')), 'due_hint': a.get('due') or '',
                     'dependencies': strs(a.get('deps')), 'blockers': strs(a.get('blockers')), 'expected_outcome': a.get('outcome') or '',
                     'confidence': clamp(a['conf']) if exp else min(0.69, clamp(a['conf'])),
                     'source': 'first-pass' if exp else 'actions-extension'})
    main = [{k: v for k, v in a.items() if k != 'source'} for a in acts if a['source'] == 'first-pass']
    ents = list(dict.fromkeys(strs(d.get('people')) + strs(d.get('projects')) + strs(d.get('orgs')) + strs(d.get('entities'))))
    vis = [{'diagram_id': v.get('id', ''), 'purpose': v.get('purpose', ''), 'representation_type': v.get('kind', ''),
            'utility': v.get('use', ''), 'actionability': str(v.get('actionable', '')), 'ambiguity': str(v.get('unclear', '') or '')}
           for v in d.get('visuals') or [] if isinstance(v, dict)]
    return {
        'metadata': {'date': t['extractedDate'], 'date_raw': t['extractedDateRaw'], 'pageNumber': t['extractedPageNumber'],
                     'title': d['title'], 'summary': d['summary'], 'tags': [x[0] for x in d['tags']], 'projects': strs(d.get('projects')),
                     'themes': strs(d.get('themes')), 'ideas': strs(d.get('ideas')), 'people': strs(d.get('people')),
                     'organisations': strs(d.get('orgs')), 'geography': strs(d.get('places')), 'actionItems': [a['task'] for a in main],
                     'documentType': d['type'],
                     'cross_references': [{'kind': r[0], 'target': r[1], 'evidence_span': r[2]} for r in d.get('refs') or []
                                          if isinstance(r, list) and len(r) == 3]},
        'first-pass': {'content_summary': d['summary'], 'structural_map': {'entities': ents, 'clusters': strs(d.get('clusters'))},
                       'diagram_semantics': vis, 'action_intelligence': main,
                       'tags': [{'name': x[0], 'confidence': clamp(x[1]), 'rationale': ''} for x in d['tags']],
                       'follow_up_queries': strs(d.get('questions'))},
        'actions': {'actions': acts, 'total_actions': len(acts), 'high_confidence_count': sum(a['confidence'] >= 0.7 for a in acts)}}


def names_note(hints) -> str:
    _, projects, people = hints
    names = [p.split(': ', 1)[1] for p in projects] + [re.sub(r'^- | \(also.*', '', p) for p in people]
    return ('Names this author often writes: ' + ', '.join(names) + '. Use one only where the letters on the page fit it; '
            'never put one in because it seems likely.\n\n')


# ---------- one page ----------

def save(folder: Path, page: str, files: dict, model: str):
    for name, body in files.items():
        body = {**body, 'page_id': page, 'model': model, 'generated_at': now(), 'schema_version': '0.1.0', 'reprocess': 'two-pass'}
        tmp = folder / f'.{name}.tmp'
        tmp.write_text(json.dumps(body, indent=2, ensure_ascii=False))
        tmp.replace(folder / f'{name}.json')


def run_page(page: str, src: Path, out: Path, call, hints, a) -> dict:
    folder = out / 'pages' / page
    if (folder / 'actions.json').exists():
        return {'page': page, 'status': 'already done'}
    (folder / 'derived').mkdir(parents=True, exist_ok=True)
    meta = (src / 'pages' / page / 'meta.yaml').read_text()
    m = re.search(r"^source_capture_time:\s*'?(\d{4})", meta, re.M) or re.search(r'^page_date_year:\s*(\d{4})', meta, re.M)
    year = int(m[1]) if m else None
    img, small = folder / 'derived' / 'page.jpg', folder / 'derived' / 'small.jpg'
    info = {'page': page}

    if not (folder / 'transcribe.json').exists():
        shutil.copyfile(next((src / 'pages' / page / 'raw').glob('*')), img)
        turns = []
        for _ in range(2):                                   # check, turn, check again
            sips('-Z', 1000, img, '--out', small)
            o, _m = ask(call, check_upright, page, 'upright', 'haiku', (HERE / 'upright-prompt.md').read_text(),
                        'Which way up is this page? JSON only.', small)
            if (o['rotate'], o['flip']) == (0, 'none'):
                break
            if clamp(o.get('confidence'), 0) < 0.7:
                break
            turns.append(o)
            if o['rotate']:
                sips('-r', o['rotate'], img)
            if o['flip'] != 'none':
                sips('-f', o['flip'], img)
        info['turns'] = turns
        d, model = ask(call, check_read, page, 'read', a.read_model, (HERE / 'read-prompt.md').read_text(),
                       names_note(hints) + 'Read this page. JSON only.', img)
        if d.get('upright') is False:                        # second opinion, from the photo as it was
            shutil.copyfile(next((src / 'pages' / page / 'raw').glob('*')), img)
            sips('-Z', 1000, img, '--out', small)
            o, _m = ask(call, check_upright, page, 'upright', a.read_model, (HERE / 'upright-prompt.md').read_text(),
                        'Which way up is this page? JSON only.', small)
            info['turns'] = [o] if (o['rotate'], o['flip']) != (0, 'none') else []
            if o['rotate']:
                sips('-r', o['rotate'], img)
            if o['flip'] != 'none':
                sips('-f', o['flip'], img)
            d, model = ask(call, check_read, page, 'read', a.read_model, (HERE / 'read-prompt.md').read_text(),
                           names_note(hints) + 'Read this page. JSON only.', img)
        if d.get('upright') is False:
            raise ValueError('page is not upright after the check; needs a person')
        r = read_files(d, year)
        info.update(date_warning=r['date_warning'], dropped_edges=r['dropped_edges'], red_stamp=r['red_stamp'])
        save(folder, page, r['files'], model)
        (folder / 'info.json').write_text(json.dumps(info, indent=1))
    f = {n: json.loads((folder / f'{n}.json').read_text()) for n in ('classify', 'transcribe', 'diagram', 'sketch')
         if (folder / f'{n}.json').exists()}
    d, model = ask(call, check_meaning, page, 'meaning', a.meaning_model, (HERE / 'meaning-prompt.md').read_text(),
                   meaning_input(f, None, hints))
    save(folder, page, meaning_files(d, f), model)
    return {**info, 'status': 'done'}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True, type=Path)
    ap.add_argument('--out', required=True, type=Path)
    ap.add_argument('--pages', required=True, type=Path, help='JSON list of page ids')
    ap.add_argument('--max-usd', type=float, required=True)
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--effort', default='low')
    ap.add_argument('--read-model', default='sonnet', choices=PRICE)
    ap.add_argument('--meaning-model', default='sonnet', choices=PRICE)
    a = ap.parse_args()
    src, out = a.src.expanduser().resolve(), a.out.expanduser().resolve()
    if out == src or src in out.parents or (out / 'manifest.yaml').exists():
        sys.exit('--out must be a separate copy, not a notella facility')
    out.mkdir(parents=True, exist_ok=True)
    call, hints = Caller(out / 'calls.ndjson', a.max_usd, a.effort), manifest_hints(src)
    pages, t, bad = json.loads(a.pages.read_text()), time.time(), 0
    with cf.ThreadPoolExecutor(a.workers) as ex:
        jobs = {ex.submit(run_page, p, src, out, call, hints, a): p for p in pages}
        for j in cf.as_completed(jobs):
            try:
                print(json.dumps(j.result()), flush=True)
            except cf.CancelledError:
                continue
            except Exception as e:                           # one bad page must not lose the others
                bad += 1
                print(json.dumps({'page': jobs[j], 'status': 'FAILED', 'why': f'{type(e).__name__}: {e}'[:400]}), flush=True)
                if isinstance(e, Stop):
                    ex.shutdown(wait=False, cancel_futures=True)
    print(f'{len(pages) - bad}/{len(pages)} pages, {time.time() - t:.0f}s, ${call.spent:.3f} so far in this folder')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
