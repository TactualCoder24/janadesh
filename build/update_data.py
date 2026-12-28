"""Monthly check of the facts that change between elections (run by .github/workflows/update-data.yml).

  python build/update_data.py --out DIR [--approve ls-now,cms]     compare with Wikipedia, write what may be published to source/ref/
  python build/update_data.py --issues DIR                         open a GitHub issue for everything that needs a person (uses gh)

Covers the sitting Lok Sabha, the Rajya Sabha, by-elections and chief ministers. Wikipedia can be wrong, so:
  - history is frozen: only the present is taken over (a new chief minister, a new by-election, seats that change hands)
  - a change must already have been on the page 24 hours ago; until then it waits for the next run
  - totals must add up, parties must be known, and text must look like a name
  - a change bigger than the limits below is not published: it becomes an issue, and is accepted with --approve
It also looks for announced dates of the next elections, which are never changed automatically.
"""
import os, re, sys, json, copy, shutil, hashlib, argparse, datetime, subprocess, unicodedata
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); REF = os.path.join(ROOT, 'source', 'ref')
sys.path.insert(0, HERE)
SETS = {'ls-now': ('fetch_ls_members.py', 'Lok Sabha members'), 'rajyasabha': ('fetch_rs.py', 'Rajya Sabha members'), 'bypolls': ('fetch_bypolls.py', 'By-elections'), 'cms': ('fetch_cms.py', 'Chief ministers')}
LIMIT = {'ls-now': 5, 'rajyasabha': 8, 'bypolls': 12, 'cms': 2}   # members, seats, by-elections, states
def load(p):
    with open(p, encoding='utf-8') as f: return json.load(f)
key = lambda s: re.sub(r'[^a-z]', '', unicodedata.normalize('NFKD', re.sub(r'\(.*?\)', '', s)).lower())
class Stop(Exception): """the page does not make sense: publish nothing from it"""

def need(ok, why):
    if not ok: raise Stop(why)
def clean(*texts):
    for s in texts: need(isinstance(s, str) and len(s) <= 120 and not re.search(r'[<>{}`|\\]|https?:|www\.', s), f'odd text: {s[:60]!r}')

# Each merge takes our data and the fetched data, and returns (new data, [what changed], how much changed)
def merge_ls(old, new, today):
    g0, g1 = dict(old['groups']), dict(new['groups'])
    need(sum(g1.values()) == 543 and set(g1) == set(g0) and all(v >= 0 for v in g1.values()), 'the groups do not add up to 543')
    need(old['asof'] <= new['asof'] <= today, f"date on the page: {new['asof']}")
    for p in new['parties']: clean(p['party'], p['leader'])
    clean(new['vacant']['seats'])
    P = lambda d: {(p['alliance'], p['party']): p['n'] for p in d['parties']}
    a, b = P(old), P(new); out = [f'{k}: {g0[k]} to {g1[k]}' for k in g1 if g0[k] != g1[k]]
    out += [f'{x[1]} ({x[0]}): {a.get(x, 0)} to {b.get(x, 0)}' for x in sorted(set(a) | set(b)) if a.get(x, 0) != b.get(x, 0)]
    if not out: return old, [], 0
    size = max(sum(abs(g0[k] - g1[k]) for k in g1), sum(abs(a.get(x, 0) - b.get(x, 0)) for x in set(a) | set(b))) / 2
    return new, out, size

def merge_rs(old, new, today):
    from collections import Counter
    n0, n1 = (sum(len(v) for v in d['states'].values()) for d in (old, new)); s = new['summary']
    need(abs(n1 - n0) <= 3 and set(new['states']) == set(old['states']), f'{n1} elected members in {len(new["states"])} states, was {n0}')
    need(s['NDA'] + s['INDIA'] + s['OTH'] <= 245 and s['NDA'] + s['INDIA'] + s['OTH'] >= 225, f'side totals {s}')
    known = {m['p'] for v in old['states'].values() for m in v} | set(old['sideOf']) | set(load(os.path.join(ROOT, 'source', 'data', 'index.json'))['parties']) | {''}
    out, size, who = [], 0, lambda p: p or 'vacant'
    for st in sorted(new['states']):
        for m in new['states'][st]: clean(m['name']); need(m['p'] in known, f"unknown party {m['p']} for {m['name']}")
        c0, c1 = (Counter((m['p'], m['end']) for m in d['states'][st]) for d in (old, new))
        gone, came = list((c0 - c1).elements()), list((c1 - c0).elements())
        if gone or came: out.append(f"{st}: {', '.join(f'{who(p)} until {e}' for p, e in gone) or 'nothing'} replaced by {', '.join(f'{who(p)} until {e}' for p, e in came) or 'nothing'}"); size += max(len(gone), len(came))
    for k in ('NDA', 'INDIA', 'OTH'):
        if old['summary'][k] != s[k]: out.append(f"{k} total: {old['summary'][k]} to {s[k]}"); size = max(size, abs(old['summary'][k] - s[k]))
    return (new, out, size) if out else (old, [], 0)

def merge_bypolls(old, new, today):
    d = datetime.date.fromisoformat; now = d(today); res = copy.deepcopy(old); out = []
    known = set(load(os.path.join(ROOT, 'source', 'data', 'index.json'))['parties'])
    for x in new['items']:
        if not (0 <= (now - d(x['date'])).days <= 200) or not x['winner'] or not x['winParty']: continue
        same = [y for y in res['items'] if y['kind'] == x['kind'] and y['state'] == x['state'] and key(y['seat']) == key(x['seat']) and abs((d(y['date']) - d(x['date'])).days) <= 15]
        if same: continue
        clean(x['seat'], x['state'], x['winner'], x['prev'], x['reason']); need(x['winParty'] in known, f"unknown party {x['winParty']} in {x['seat']}")
        res['items'].append(x); out.append(f"{x['date']} {x['seat']}, {x['state']}: {x['winner']} ({x['winParty']}), was {x['prevParty'] or 'unknown'}")
    if not out: return old, [], 0
    res['items'].sort(key=lambda x: (x['date'], x['state'], x['seat'])); return res, out, len(out)

def merge_cms(old, new, today):
    res = copy.deepcopy(old); out = []; parties = {t['party'] for v in old['states'].values() for t in v}
    latest = {}
    for e in load(os.path.join(ROOT, 'source', 'data', 'index.json'))['elections']:
        if e['kind'] == 'AE': latest[e['state']] = max(latest.get(e['state'], 0), e['year'])
    for st, terms in res['states'].items():
        n = [t for t in new['states'].get(st, []) if not t['to']]
        if not terms or not n: continue
        cur, last = n[-1], terms[-1]; name = lambda t: key(re.sub(r'^(Dr|Smt|Shri|Sri|Prof)\.? ', '', t['name']))
        if name(cur) == name(last) or not (last['from'] < cur['from'] <= today): continue
        party = re.sub(r'\s*\( .*$', '', cur['party']).strip(); clean(cur['name'], party); need(party in parties, f'{st}: unknown party {party!r}')
        end = next((t['to'] for t in new['states'][st] if name(t) == name(last) and t['from'][:7] == last['from'][:7] and t['to']), '') or cur['from']
        need(last['from'] <= end <= cur['from'], f'{st}: dates out of order')
        if not last['to']: last['to'] = end
        terms.append({'name': cur['name'], 'from': cur['from'], 'to': '', 'party': party, 'asm': latest.get(st)})
        out.append(f"{st}: {last['name']} followed by {cur['name']} ({party}) on {cur['from']}")
    return (res, out, len(out)) if out else (old, [], 0)
MERGE = {'ls-now': merge_ls, 'rajyasabha': merge_rs, 'bypolls': merge_bypolls, 'cms': merge_cms}

def switched(old, new):
    """parties of the Lok Sabha that moved to another alliance"""
    side = lambda d: {p['party']: p['alliance'] for p in d['parties'] if p['party'] != 'IND'}
    a, b = side(old), side(new); return [f'{p}: {a[p]} to {b[p]}' for p in sorted(b) if p in a and a[p] != b[p]]

def decide(name, old, now, before, today, approved=False):
    """('same' | 'publish' | 'wait' | 'ask', new data, lines); before() gives the data of 24 hours ago and is only read when something changed"""
    try: data, lines, size = MERGE[name](old, now, today)
    except Stop as e: return 'ask', old, [f'Not usable: {e}']
    if not lines: return 'same', old, []
    try: settled = MERGE[name](old, before(), today)[1] == lines
    except (Stop, subprocess.TimeoutExpired): settled = False
    if not settled: return 'wait', old, lines
    if size > LIMIT[name] and not approved: return 'ask', old, lines
    return 'publish', data, lines

def fetch(name, out, at):
    env = dict(os.environ, JANADESH_WIKI_CACHE=os.path.join(out, 'pages'), JANADESH_REF_OUT=os.path.join(out, 'ref'), JANADESH_RECENT='1', PYTHONIOENCODING='utf-8')
    if at: env['JANADESH_WIKI_AT'] = at
    os.makedirs(env['JANADESH_REF_OUT'], exist_ok=True)
    r = subprocess.run([sys.executable, os.path.join(HERE, SETS[name][0])], env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600)
    if r.returncode: raise Stop(f'{SETS[name][0]} failed: ' + ((r.stderr or r.stdout).strip().splitlines() or ['no message'])[-1][:200])
    return load(os.path.join(out, 'ref', name + '.json'))

DAY = re.compile(r'\b(\d{1,2})(?:\s*(?:,|and|&|–|-|to)\s*\d{1,2})*\s+(January|February|March|April|May|June|July|August|September|October|November|December)(?:[^.]{0,40}?)\s(20\d\d)\b')
def polling_date(html, year):
    """the first full date in the infobox of an election page, if it falls in that year"""
    from bs4 import BeautifulSoup
    box = BeautifulSoup(html, 'html.parser').find('table', class_='infobox')
    if not box: return None
    for bad in box.find_all(['sup', 'style']): bad.decompose()
    m = DAY.search(re.sub(r'\s+', ' ', box.get_text(' ', strip=True))[:500])
    return m.group(0) if m and m.group(3) == year else None
def calendar(cal, today, page):
    """issues about the election calendar: a date that seems to be announced, or an election that is over"""
    out = []; now = datetime.date.fromisoformat(today)
    for it in cal['items']:
        if it['kind'] == 'PRES': continue
        name = 'Lok Sabha' if it['kind'] == 'LS' else it['state']; y, m = map(int, it['from'].split('-')); start = datetime.date(y, m, 1)
        if it.get('date'):
            if (now - datetime.date.fromisoformat(it['date'])).days > 20: out.append((f'{name} {y}: polling is over, add the result', [f"Polling date in the calendar: {it['date']}", 'Add the result to the data, and the next election to source/ref/calendar.json.']))
            continue
        if (start - now).days > 120: continue
        d = polling_date(page(f'{y} Indian general election' if it['kind'] == 'LS' else f"{y} {it['state'].replace('&', 'and')} Legislative Assembly election"), str(y))
        if d: out.append((f'{name} {y}: a polling date seems to be announced', [f'Wikipedia shows: {d}', f"Check it on eci.gov.in, then set \"date\" for {it['id']} in source/ref/calendar.json and run python build/make_dist.py."]))
    return out

def main():
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)
    ap = argparse.ArgumentParser(); ap.add_argument('--out'); ap.add_argument('--approve', default=''); ap.add_argument('--issues'); a = ap.parse_args()
    if a.issues: return issues(load(os.path.join(a.issues, 'report.json')))
    out = os.path.abspath(a.out); shutil.rmtree(os.path.join(out, 'work'), ignore_errors=True)
    now = datetime.datetime.now(datetime.timezone.utc); today = now.date().isoformat(); at = (now - datetime.timedelta(hours=24)).strftime('%Y-%m-%dT%H:%M:%SZ')
    ok = {x.strip() for x in a.approve.split(',')}; report = {'published': [], 'waiting': [], 'issues': []}
    def one(name):
        try: return fetch(name, os.path.join(out, 'work', 'now', name), None)
        except (Stop, subprocess.TimeoutExpired) as e: return Stop(str(e))
    with ThreadPoolExecutor(4) as ex: got = dict(zip(SETS, ex.map(one, SETS)))
    for name, new in got.items():
        path = os.path.join(REF, name + '.json'); old = load(path); title = SETS[name][1]
        what, data, lines = ('ask', old, [str(new)]) if isinstance(new, Stop) else decide(name, old, new, lambda: fetch(name, os.path.join(out, 'work', 'before', name), at), today, name in ok)
        print(f'{title}: {what}'); [print('  ' + x) for x in lines]
        if what == 'publish':
            with open(path, 'w', encoding='utf-8', newline='\n') as f: json.dump(data, f, ensure_ascii=False, **({'indent': 1} if name == 'ls-now' else {'separators': (',', ':')}))
            report['published'].append([title, lines])
            moved = switched(old, data) if name == 'ls-now' else []
            if moved: report['issues'].append(['A party changed its alliance', moved + ['Update source/ref/alliances-now.json, which the simulator uses for the next elections.'], ''])
        elif what == 'wait': report['waiting'].append([title, lines])
        elif what == 'ask': report['issues'].append([f'{title}: check before publishing', lines, name])
    os.environ['JANADESH_WIKI_CACHE'] = os.path.join(out, 'work', 'now', 'calendar')
    import wiki
    try: report['issues'] += [[t, l, ''] for t, l in calendar(load(os.path.join(REF, 'calendar.json')), today, lambda t: wiki.page(t, 'el-' + key(t) + t[:4]))]
    except Exception as e: print('calendar check failed:', e)
    json.dump(report, open(os.path.join(out, 'report.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if report['published']: open(os.path.join(out, 'message.txt'), 'w', encoding='utf-8', newline='\n').write('Data update: ' + ', '.join(t for t, _ in report['published']) + '\n\n' + '\n'.join('- ' + x for _, l in report['published'] for x in l) + '\n\nSource: Wikipedia, checked by build/update_data.py\n')
    if os.environ.get('GITHUB_OUTPUT'): open(os.environ['GITHUB_OUTPUT'], 'a').write(f"changed={'true' if report['published'] else 'false'}\n")
    for t, l, _ in report['issues']: print('ISSUE', t, l[:3])

def issues(report):
    have = json.loads(subprocess.run(['gh', 'issue', 'list', '--state', 'all', '--limit', '300', '--json', 'body'], capture_output=True, text=True, check=True, encoding='utf-8').stdout)
    for title, lines, name in report['issues']:
        mark = 'data-check:' + hashlib.sha1(json.dumps([title, lines]).encode()).hexdigest()[:12]
        if any(mark in (i['body'] or '') for i in have): continue   # already reported, open or closed
        how = f'If this is right: Actions, "Monthly data update", Run workflow, and choose `{name}` under "Accept a large change". If it is wrong, close this issue; the site keeps the old data.' if name else ''
        body = 'The monthly data check found something it will not publish by itself.\n\n```text\n' + '\n'.join(lines[:80]).replace('```', '') + f'\n```\n\n{how}\n\n<!-- {mark} -->'
        subprocess.run(['gh', 'issue', 'create', '--title', title, '--body-file', '-'], input=body, text=True, check=True, encoding='utf-8')

if __name__ == '__main__':
    main()
