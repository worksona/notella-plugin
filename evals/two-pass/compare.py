#!/usr/bin/env python3
"""Compare two-pass runs with the facility's existing results and, where there is one,
an independent transcript by a stronger model.

    python3 compare.py --src ~/Documents/notella --reference <dir of <page>.json> run-a run-b ...
Page text stays on this machine; pass --detail to print page-level differences."""
import argparse, json, re, statistics as st, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'transcription'))
import score  # noqa: E402

STOP = set('a an the to of and or for in on with at by from is are be as it its this that into up out whether if about'.split())
def load(p):
    try: return json.loads(p.read_text())
    except (OSError, ValueError): return {}
def text(root, pg):
    """Transcript plus the stamps, which two-pass keeps in their own fields and the others write in the text."""
    t = load(root / 'pages' / pg / 'transcribe.json')
    red = load(root / 'pages' / pg / 'info.json').get('red_stamp')
    extra = [t.get('extractedDateRaw'), t.get('extractedPageNumber'), red] if t.get('reprocess') == 'two-pass' else []
    return score.text_of(t) + '\n' + '\n'.join(str(x) for x in extra if x)
def toks(s): return {w[:6] for w in re.findall(r'[a-z0-9]+', str(s).lower())} - STOP
def sim(a, b):
    a, b = toks(a), toks(b)
    return len(a & b) / min(len(a), len(b)) if a and b else 0
def matched(xs, ys, cut=0.5):
    """how many of xs find their own partner in ys"""
    left, n = list(ys), 0
    for x in xs:
        best = max(left, key=lambda y: sim(x, y), default=None)
        if best is not None and sim(x, best) >= cut: left.remove(best); n += 1
    return n
def pixels(p):
    with tempfile.TemporaryDirectory() as t:
        subprocess.run(['sips', '-z', '40', '40', '-s', 'format', 'bmp', str(p), '--out', t + '/x.bmp'], check=True, capture_output=True)
        b = open(t + '/x.bmp', 'rb').read()
    return b[int.from_bytes(b[10:14], 'little'):]
def same_way_up(p, q):
    a, b = pixels(p), pixels(q); n = min(len(a), len(b))
    return sum(abs(a[i] - b[i]) for i in range(n)) / n
def mean(v): v = [x for x in v if x is not None]; return round(st.mean(v), 3) if v else None

ap = argparse.ArgumentParser()
ap.add_argument('--src', type=Path, required=True); ap.add_argument('--reference', type=Path); ap.add_argument('--detail', action='store_true')
ap.add_argument('runs', nargs='+', type=Path); a = ap.parse_args(); src = a.src.expanduser()
pages = sorted(p.name for p in (a.runs[0] / 'pages').iterdir())
for run in [None] + a.runs:
    R = lambda pg: (run or src) / 'pages' / pg
    vs_ref, vs_old, dates, dg, ac, ways = [], [], [], [], [], []
    for pg in pages:
        n, o = (lambda k: load(R(pg) / f'{k}.json')), (lambda k: load(src / 'pages' / pg / f'{k}.json'))
        nt, ot = text(run or src, pg), text(src, pg)
        ref = load(a.reference.expanduser() / f'{pg}.json') if a.reference else {}
        if ref: s = score.score_pair(score.text_of(ref), nt); vs_ref.append((pg, s['bag_f1'], s['key_recall'], s['len_ratio']))
        if not run: continue
        vs_old.append((pg, score.score_pair(ot, nt)['bag_f1']))
        dates.append((pg, n('metadata').get('date'), o('metadata').get('date')))
        ln, lo = ([x['label'] for x in f('diagram').get('nodes') or []] for f in (n, o))
        dg.append((pg, len(ln), len(lo), matched(ln, lo, .6), len(n('sketch').get('sketches') or []), len(o('sketch').get('sketches') or [])))
        tn, to = ([x for x in f('actions').get('actions') or []] or [{**x, 'confidence': x.get('confidence', 0)} for x in f('first-pass').get('action_intelligence') or []] for f in (n, o))
        strong = [x['task'] for x in to if (x.get('confidence') or 0) >= .7]
        ac.append((pg, len(tn), len(to), matched([x['task'] for x in to], [x['task'] for x in tn]), len(strong), matched(strong, [x['task'] for x in tn])))
        ways.append((pg, round(same_way_up(R(pg) / 'derived/page.jpg', src / 'pages' / pg / 'derived/page.jpg'), 1)))
    print(f'\n== {run.name if run else "existing"}')
    if vs_ref: print(f' text vs reference ({len(vs_ref)}p): words {mean([x[1] for x in vs_ref])}, names+numbers {mean([x[2] for x in vs_ref])}, worst {min(vs_ref, key=lambda x: x[1])[:3]}')
    if a.detail and vs_ref: print('  ', [(x[0][5:], x[1], x[2]) for x in vs_ref])
    if not run: continue
    print(f' text vs existing: words {mean([x[1] for x in vs_old])}')
    print(f' dates same {sum(x[1] == x[2] for x in dates)}/{len(dates)}; differ {[x for x in dates if x[1] != x[2]]}')
    print(f' diagrams: pages new {sum(x[1] > 0 for x in dg)} old {sum(x[2] > 0 for x in dg)} both {sum(x[1] > 0 < x[2] for x in dg)}; nodes {sum(x[1] for x in dg)} vs {sum(x[2] for x in dg)}, old labels found {sum(x[3] for x in dg)}; sketches {sum(x[4] for x in dg)} vs {sum(x[5] for x in dg)}')
    print(f' actions: {sum(x[1] for x in ac)} vs {sum(x[2] for x in ac)}, old found {sum(x[3] for x in ac)}; strong old {sum(x[4] for x in ac)}, found {sum(x[5] for x in ac)}')
    print(f' photo differs from the known upright one (0 = same): max {max(ways, key=lambda x: x[1])}')
    if a.detail: print('  diagrams (new,old,found,sk new,old)', dg, '\n  actions (new,old,found,strong,found)', ac)
    calls = [json.loads(l) for l in (run / 'calls.ndjson').read_text().splitlines()]
    for t in sorted({c['task'] for c in calls}):
        c = [x for x in calls if x['task'] == t]
        print(f' {t:16} {c[0]["alias"]:7} n={len(c):3} in {mean([x["tokens_in"] for x in c]):.0f} out {mean([x["tokens_out"] for x in c]):.0f} think {mean([x["thinking"] or 0 for x in c]):.0f} {mean([x["seconds"] for x in c])}s  api ${sum(x["usd_api"] for x in c):.4f}')
    N = len(pages); tot = lambda k: sum(c[k] for c in calls) / N
    print(f' per page: Claude Code ${tot("usd_claude_code"):.4f}, API ${tot("usd_api"):.4f}, batch ${tot("usd_batch"):.4f}, model seconds {tot("seconds"):.1f}')
