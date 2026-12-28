#!/usr/bin/env python3
"""python3 test_import.py  (no model, no files)"""
import import_old as m
P = lambda n, d: {'n': n, 'date': d, 'flags': []}
ps = [P(1, '2024-02-03'), P(2, None), P(3, '2024-02-03'), P(4, None), P(5, '2024-02-09'), P(6, None), P(7, '2023-02-10'), P(None, None), P(5, '2024-02-09')]
m.date_pages(ps, [(8, '2024-02-12')], '2024-02')
assert ps[1]['final'] == '2024-02-03' and ps[1]['between'] == ['2024-02-03', '2024-02-03']
assert ps[3]['between'] == ['2024-02-03', '2024-02-09'] and ps[5]['between'] == ['2024-02-09', '2024-02-12']
assert ps[6]['between'] == ['2024-02-09', '2024-02-12'] and 'folder' in ps[6]['flags'][0]
assert ps[7]['between'] == ['2024-02-01', '2024-02-29'] and any('2 times' in f for f in ps[8]['flags'])
assert 'between' not in ps[0] and not ps[0]['flags']
odd = [P(1, '2024-03-02'), P(2, '2024-03-20'), P(3, '2024-03-04'), P(4, '2024-03-05'), P(5, None)]
m.date_pages(odd, [], '2024-03')
assert 'does not fit' in odd[1]['flags'][0] and odd[1]['between'] == ['2024-03-02', '2024-03-04'] and odd[4]['final'] == '2024-03-05'
two = [P(1, '2024-03-09'), P(2, '2024-03-02')]              # nothing says which is wrong: trust neither
m.date_pages(two, [], '2024-03'); assert all('between' in p for p in two)
same = [P(n, '2024-03-02') for n in (1, 2, 2, 3)]
m.date_pages(same, [], '2024-03'); assert not any('between' in p for p in same)
d = lambda s: m.day_in_month(s, '2024-02')
assert [d('Tue F. 27/24'), d('Fe 29/24'), d('Wed 21/2024'), d('Tue A[illegible] 27/24')] == ['2024-02-27', '2024-02-29', '2024-02-21', '2024-02-27']
assert [d("Feb ? '24"), d('Feb ?5/24'), d('Mon 27/24'), d('F 27/23'), d('F 31/24'), d(None)] == [None] * 6
c = [P(40, None), P(29, None), P(38, None), P(30, None), P(29, None), P(5, None), P(5, None)]
m.mend_numbers(c); assert [p['n'] for p in c] == [40, 39, 38, 30, 29, 5, 5] and c[1]['flags']
assert m.red_number('2-4b', '2024-02') == 46
assert m.red_number('2-24', '2024-02') == 24 and m.red_number('3-24', '2024-02') is None and m.red_number(None, '2024-02') is None
assert m.month_last('2024-12') == '2024-12-31' and m.month_last('2024-02') == '2024-02-29'
assert m.slugs_for(['Worksona', 'dante', 'x'], ['- worksona: Worksona', '- dante: Dante']) == ['worksona', 'dante']
assert len(m.short_id('2026-05-02|0123456789abcdef')) == 4
art = {'actions': {'actions': [{'task': 'a'}, {'task': 'b'}], 'x': 1}, 'first-pass': {'action_intelligence': [{'task': 'a'}]}}
m.close_actions(art)
assert art['actions']['actions'] == [] and len(art['actions']['old_actions']) == 2 and art['actions']['x'] == 1
assert [a['task'] for a in art['first-pass']['action_intelligence']] == ['a', 'b']
D = lambda n, c, d: {'n': n, 'daily': c, 'date': d, 'flags': []}
day = [D(20, 8, '2024-03-14'), D(21, 1, '2024-03-01'), D(22, 2, None), D(23, 3, '2024-03-19'), D(26, 6, '2024-03-19'), D(27, 7, '2024-03-16'), D(28, 0, None)]
m.same_day(day, '2024-03')
assert [p['date'] for p in day] == ['2024-03-14'] + ['2024-03-19'] * 5 + [None] and day[1]['flags'] and not day[2]['flags']
cut = [D(18, 0, '2024-03-16'), D(19, 0, '2024-03-16'), D(21, 1, '2024-03-01'), D(23, 3, '2024-03-19'), D(24, 4, '2024-03-01'), D(26, 6, '2024-03-19'), D(32, 0, '2024-03-20')]
m.same_day(cut, '2024-03'); assert [p['date'][8:] for p in cut] == ['16', '16', '19', '19', '19', '19', '20']   # a hole ate the 9
tie = [D(1, 1, '2024-03-02'), D(2, 2, '2024-03-02'), D(3, 3, '2024-03-05'), D(4, 4, '2024-03-05'), D(5, 5, None)]
m.same_day(tie, '2024-03'); assert tie[4]['date'] is None
eye = [P(1, '2024-03-21'), {**P(2, '2024-03-23'), 'checked': '2024-03-23'}, P(3, '2024-03-22')]
m.date_pages(eye, [], '2024-03'); assert eye[1]['final'] == '2024-03-23' and 'between' not in eye[1] and eye[2]['final'] == '2024-03-22'
H = lambda n: {'path': n, 'status': 'new', 'dhash': '00000000000000ff'}
assert len(m.hold_within([H('a.jpg'), H('b.jpg')], 6)) == 1 and len(m.hold_within([H('a.jpg'), H('b.jpg')], 6, ['b.jpg'])) == 2
nd = lambda s, mo='2024-04': m.numeric_date(s, mo)
assert [nd('05/04/24'), nd('22/04/24'), nd('04/05/24'), nd('4/4/2024'), nd('10/24', '2024-05')] == ['2024-04-05', '2024-04-22', '2024-04-05', '2024-04-04', '2024-05-10']
assert [nd('05/06/24'), nd('3/04/26'), nd('31/04/24'), nd('April 5/24'), nd('0?/04/24'), nd(None)] == [None] * 6
assert [m.folder_year(x, '2024-08') for x in ('Aug 10/26', 'Aug 2/2[illegible]', 'Aug 1[illegible], 24', 'July 3/24', 'Aug 40/24', None)] == ['2024-08-10', '2024-08-02', None, None, None, None]
assert m.other_month('2024-08-03', '8-10', '2024-09') == ('2024-08-03', 10) and m.other_month('2024-08-03', '9-10', '2024-09') is None
assert m.other_month('2024-09-03', '9-10', '2024-09') is None and m.red_number('12:58', '2024-12') == 58
assert m.other_month('2025-08-25', '8-135', '2024-08') is None      # a slip in the year, not another month
co = lambda *d: [p['daily'] for p in m.circled_order([{'daily': x} for x in d])]
assert co(5, 1, 3) == [1, 3, 5] and co(1, 2, 1) == [1, 2, 1] and co(3, 0, 1) == [3, 0, 1]
print('ok')
