import json, tempfile, unittest
from pathlib import Path
import brief_old as b

P = [{'id': '2025-06-09-aaaa', 'date': '2025-06-09', 'n': 1, 'title': 'T', 'summary': 'Met Ana', 'projects': ['x'], 'text': 'Go with Netlify for now. Ana Example'},
     {'id': '2025-06-10-bbbb', 'date': '2025-06-10', 'n': 1, 'title': 'U', 'summary': '', 'projects': [], 'text': 'boxes'}]


def good():
    return {'summary': 'word ' * 20, 'themes': [{'theme': 'A', 'what': 'w', 'pages': [P[0]['id']]}],
            'decisions': [{'decision': 'd', 'quote': 'go with Netlify', 'page': P[0]['id']}], 'ideas': [],
            'people': [{'name': 'Ana Example', 'context': 'c', 'pages': [P[0]['id']]}]}


class T(unittest.TestCase):
    def bad(self, **kw):
        with self.assertRaises(ValueError):
            b.checker(P)({**good(), **kw})

    def test_checks(self):
        b.checker(P)(good())
        self.bad(themes=[{'theme': 'A', 'what': '', 'pages': ['2025-06-09-zzzz']}])
        self.bad(themes=[{'theme': 'A', 'what': '', 'pages': []}])
        self.bad(decisions=[{'decision': 'd', 'quote': 'go with Vercel', 'page': P[0]['id']}])
        self.bad(decisions=[{'decision': 'd', 'quote': 'go with Netlify', 'page': P[1]['id']}])
        self.bad(people=[{'name': 'Bo', 'context': '', 'pages': [P[0]['id']]}])
        self.bad(summary='seen on 2025-06-09-aaaa ' * 10)

    def test_weights_and_weeks(self):
        self.assertEqual([b.weigh(3, 5), b.weigh(2, 2), b.weigh(1, 1), b.weigh(3, 10)], ['primary', 'secondary', 'minor', 'secondary'])
        self.assertEqual(b.iso_week('2025-12-29'), '2026-W01')

    def test_tidy(self):
        who = lambda n: {'name': n, 'context': '', 'pages': [P[0]['id']]}
        P2 = [{**P[0], 'summary': 'Met Bo', 'text': 'Ana Example + F'}]
        dec, people = b.tidy([{'decision': 'd', 'quote': 'web wrapper?~~ **NO.**', 'page': P[0]['id']}],
                             [who('Ana Example'), who('F'), who('Bo')], P2)
        self.assertEqual(dec[0]['quote'], 'web wrapper? NO.')
        self.assertEqual([x['name'] for x in people], ['Ana Example'])
        self.assertEqual([b.count(1, 'day'), b.count(2, 'day')], ['1 day', '2 days'])

    def test_usage_log(self):
        row = dict(page='2025-W01', task='weekly', alias='opus', model='m', tokens_in=10, cache_read=3, cache_write=5,
                   cache_write_1h=5, tokens_out=7, seconds=1.5, at='x', error=False)
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / 'logs').mkdir()
            b.log_usage(Path(t), [row])
            d = json.loads((Path(t) / 'logs/llm-calls.ndjson').read_text())
        self.assertEqual((d['tokens']['input'], d['tokens']['output'], d['duration_ms']), (2, 7, 1500))

    def test_never_overwrites_and_has_no_tasks(self):
        out = b.shape(good(), P, 'm')
        self.assertEqual((out['total_pages'], out['days_with_data'], out['suggested_focus']), (2, 2, []))
        with tempfile.TemporaryDirectory() as t:
            b.write(Path(t), 'weekly', 'w', 'W', out)
            self.assertEqual(json.loads((Path(t) / 'weekly/w.json').read_text())['total_pages'], 2)
            with self.assertRaises(FileExistsError):
                b.write(Path(t), 'weekly', 'w', 'W', out)

    def test_duplicates_left_out(self):
        with tempfile.TemporaryDirectory() as t:
            for i, dup in (('2025-06-09-aaaa', ''), ('2025-06-09-cccc', 'duplicate_of: 2025-06-09-aaaa\n')):
                d = Path(t) / 'pages' / i
                d.mkdir(parents=True)
                (d / 'meta.yaml').write_text('id: x\n' + dup)
                (d / 'metadata.json').write_text('{"date": "2025-06-09"}')
                (d / 'transcribe.json').write_text('{"cleanedTranscript": "hi <!-- s1 -->"}')
            ps = b.load_pages(Path(t))
            self.assertEqual([(p['id'], p['text']) for p in ps], [('2025-06-09-aaaa', 'hi')])


if __name__ == '__main__':
    unittest.main()
