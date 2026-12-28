"""The rules that decide what the monthly data update may publish by itself: python -m unittest discover -s tests"""
import copy, os, sys, unittest
from importlib.util import find_spec
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'build'))
import update_data as u
DAY = '2030-01-10'
ref = lambda n: u.load(os.path.join(u.REF, n + '.json'))
def run(name, change, before='same', approved=False):
    old = ref(name); new = copy.deepcopy(old); change(new)
    return old, u.decide(name, old, new, lambda: new if before == 'same' else before, DAY, approved)

class Guard(unittest.TestCase):
    def move(self, n):
        def f(d):
            g = dict(d['groups']); g['OTH'] -= n; g['NDA'] += n; d['groups'] = [[k, g[k]] for k, _ in d['groups']]
            p = {x['party']: x for x in d['parties']}; p['BJP']['n'] += n; p['DMK']['n'] -= n
        return f
    def test_nothing_new(self):
        for n in u.SETS: self.assertEqual(run(n, lambda d: None)[1][0], 'same', n)
    def test_small_change_is_published(self): self.assertEqual(run('ls-now', self.move(1))[1][0], 'publish')
    def test_change_of_today_waits(self): self.assertEqual(run('ls-now', self.move(1), before=ref('ls-now'))[1][0], 'wait')
    def test_large_change_asks(self):
        self.assertEqual(run('ls-now', self.move(9))[1][0], 'ask'); self.assertEqual(run('ls-now', self.move(9), approved=True)[1][0], 'publish')
    def test_wrong_total_is_never_published(self):
        def f(d): d['groups'][0][1] += 1
        old, (what, data, _) = run('ls-now', f, approved=True); self.assertEqual((what, data), ('ask', old))
    def test_markup_is_never_published(self):
        def f(d): self.move(1)(d); d['parties'][0]['leader'] = '<script>'
        self.assertEqual(run('ls-now', f, approved=True)[1][0], 'ask')
    def test_party_that_switches_is_noticed(self):
        new = ref('ls-now'); next(p for p in new['parties'] if p['party'] == 'TDP')['alliance'] = 'INDIA'
        self.assertEqual(u.switched(ref('ls-now'), new), ['TDP: NDA to INDIA'])
    def test_by_elections_only_grow(self):
        x = dict(ref('bypolls')['items'][-1], date='2030-01-05', seat='Testpur')
        old, (what, data, _) = run('bypolls', lambda d: d.update(items=[x])); self.assertEqual(what, 'publish'); self.assertEqual(len(data['items']), len(old['items']) + 1)
        self.assertEqual(run('bypolls', lambda d: d.update(items=[dict(x, date='2030-02-05')]))[1][0], 'same')   # in the future
        self.assertEqual(run('bypolls', lambda d: d.update(items=[dict(x, winParty='NOPE')]))[1][0], 'ask')
    def test_new_chief_minister(self):
        new = {'name': 'Test Person', 'from': '2030-01-02', 'to': '', 'asm': None}
        def f(party):
            def g(d): t = d['states']['Kerala']; t[-1]['to'] = '2030-01-02'; t.append(dict(new, party=party))
            return g
        old, (what, data, _) = run('cms', f('Indian National Congress')); self.assertEqual(what, 'publish')
        self.assertEqual([t['name'] for t in data['states']['Kerala'][-2:]], [old['states']['Kerala'][-1]['name'], 'Test Person'])
        self.assertEqual({k: v for k, v in data['states'].items() if k != 'Kerala'}, {k: v for k, v in old['states'].items() if k != 'Kerala'})
        self.assertEqual(run('cms', f('Party of Vandals'))[1][0], 'ask')
    @unittest.skipUnless(find_spec('bs4'), 'needs beautifulsoup4')
    def test_calendar(self):
        cal = {'items': [{'id': 'ae-goa', 'kind': 'AE', 'state': 'Goa', 'from': '2027-02', 'to': '2027-03', 'date': None}]}
        page = lambda s: lambda t: f'<table class="infobox"><tr><td>{s}</td></tr></table>'
        self.assertEqual(u.calendar(cal, '2027-01-05', page('14 February 2022 February 2027')), [])
        self.assertEqual(len(u.calendar(cal, '2027-01-05', page('14 February 2027'))), 1)
        cal['items'][0]['date'] = '2027-02-14'; self.assertEqual(len(u.calendar(cal, '2027-04-01', None)), 1)

if __name__ == '__main__': unittest.main()
