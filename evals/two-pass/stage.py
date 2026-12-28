#!/usr/bin/env python3
"""Copy a random sample of old photos into a staging folder two_pass.py can read.

    python3 stage.py --photos ~/Documents/NOM/notes --facility ~/Documents/notella --out <folder> \
        --take 2024=16 2025=4 --seed 1

Photos live in <year>/<MM-YY>/. The folder gives the year for stamps that have none, and a month to
check the date against. Photos already in the facility (same bytes) are skipped. Both sources are only read."""
import argparse, hashlib, json, random, re, shutil, sys
from pathlib import Path
ap = argparse.ArgumentParser()
for n in ('photos', 'facility', 'out'): ap.add_argument('--' + n, type=Path, required=True)
ap.add_argument('--take', nargs='+', required=True); ap.add_argument('--seed', type=int, default=1); a = ap.parse_args()
photos, fac, out = (p.expanduser().resolve() for p in (a.photos, a.facility, a.out))
if any(out == r or r in out.parents for r in (photos, fac)): sys.exit('--out must be outside the photos and the facility')
have = {}                                        # size first, bytes only when sizes agree
for p in fac.glob('pages/*/raw/*'): have.setdefault(p.stat().st_size, []).append(p)
sha = lambda p: hashlib.sha256(p.read_bytes()).digest()
known = lambda p: any(sha(p) == sha(q) for q in have.get(p.stat().st_size, []))
rng, ids = random.Random(a.seed), []
for spec in a.take:
    year, n = spec.split('=')
    months = {d: rng.sample(sorted(d.glob('*.jpg')), len(list(d.glob('*.jpg')))) for d in sorted((photos / year).iterdir())
              if re.fullmatch(r'\d\d-\d\d', d.name)}
    order, got = list(months), 0
    rng.shuffle(order)
    while got < int(n) and any(months.values()):  # one per month in turn, so every month is seen
        for d in order:
            while months[d] and known(months[d][-1]): months[d].pop()
            if not months[d] or got >= int(n): continue
            p = months[d].pop(); got += 1
            pid = f'{year}-{d.name[:2]}_{p.stem}'; f = out / 'pages' / pid
            (f / 'raw').mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, f / 'raw' / 'page.jpg')
            (f / 'meta.yaml').write_text(f'id: {pid}\nsource_filename: {p.name}\npage_date_year: {year}\nfolder_month: {year}-{d.name[:2]}\n')
            ids.append(pid)
shutil.copyfile(fac / 'manifest.yaml', out / 'manifest.yaml')
(out / 'ids.json').write_text(json.dumps(sorted(ids)))
print(len(ids), *sorted(ids), sep='\n')
