"""Replace the estimated smaller-party votes of recent assembly elections with every candidate's official votes.

Source: sameerumralkar/india-lok-sabha-results (MIT), which parses the Election Commission's statistical reports. The file is downloaded
to dl/ (gitignored) at a pinned commit. Works on the packed files in source/data/, after apply_overrides.py, and is safe to re-run:
elections it has already filled carry "full": true and are skipped.

An election is only changed when the winner of every matched seat agrees with the winner list in build/seat_overrides/ (from Wikipedia,
a separate source). Seats missing from the report (returned unopposed, or lost in the PDF) keep what they had and are counted in "est".

  python build/apply_candidates.py
"""
import os, csv, gzip, json, collections, re, sys, urllib.request
import parties as P
from apply_overrides import repack, KTOP

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
D = os.path.join(ROOT, 'source', 'data')
N = os.path.join(ROOT, 'source', 'names')
EXTRA = os.path.join(HERE, 'names_extra')
COMMIT = 'b757b70c199fcdc8b79aef36585600688421dd1d'
URL = f'https://raw.githubusercontent.com/sameerumralkar/india-lok-sabha-results/{COMMIT}/data/ae_candidates.csv.gz'
SRC = os.path.join(ROOT, 'dl', 'ae-candidates', 'ae_candidates.csv.gz')

# Election Commission abbreviations -> the codes used in Janadesh
ALIAS = {
    'BLSP': 'RLM', 'RSHTLKM': 'RLM', 'VSIP': 'VIP', 'JNJP': 'JJP', 'JNSRJP': 'JSURAJ', 'BOPF': 'BPF', 'PHJSP': 'PJP', 'RJRD': 'RD',
    'ASMJTYP': 'AJP', 'HJCBL': 'HJC', 'RSHYVSWBHM': 'RYSP', 'JAKAP': 'JKAP', 'HALP': 'HLP', 'KTSTP': 'KSP', 'VOTPP': 'VPP',
    'AJSUP': 'AJSU', 'MCO': 'MCC', 'RPPRINAT': 'RPIA', 'RTRYDVBHMP': 'RDP', 'NSAM': 'NJSM', 'YSRCP': 'YSRCP',
}
STATE_ALIAS = {('Tripura', 'TMP'): 'TIPRA', ('Jammu & Kashmir', 'JPC'): 'JKPC'}
NAMES = {
    'JAPL': 'Jan Adhikar Party (Loktantrik)', 'BMUP': 'Bahujan Mukti Party', 'JASPA': 'Jai Samaikyandhra Party', 'TPLRSP': 'The Plurals Party',
    'PPID': 'Peoples Party of India (Democratic)', 'JNSKJNDL': 'Janshakti Janta Dal', 'RJBP': 'Rashtriya Jansambhavna Party',
    'OJM': 'Odisha Jan Morcha', 'RASLJP': 'Rashtriya Lok Janshakti Party', 'GJDS': 'Garib Janta Dal (Secular)', 'BHRTSBLP': 'Bhartiya Sablog Party',
    'HJCPV': 'Haryana Jan Chetna Party (V)', 'RJNJNP': 'Rashtriya Jan Jan Party', 'APOI': 'Ambedkarite Party of India', 'JTVP': 'Jantantrik Vikas Party',
    'YSRPP': 'Yekikrutha Sankshema Rashtriya Praja Party', 'DPAP': 'Democratic Progressive Azad Party', 'MASP': 'Mahajana Socialist Party',
    'JKNPPI': 'J&K National Panthers Party (India)', 'MBT': 'Majlis Bachao Tahreek', 'NPT': 'Navodayam Party', 'JRJP': 'Jagrook Janta Party',
    'SBBGP': 'Sambhaji Brigade Party', 'BAHUMP': 'Bahujan Maha Party', 'YTP': 'Yuva Telangana Party', 'SJDD': 'Samajwadi Janata Dal Democratic',
    'PREP': 'Panthers Republican Party', 'SASAPT': 'Samras Samaj Party', 'JKPDF': 'J&K Peoples Democratic Front (Secular)',
    'JKPDFS': 'J&K Peoples Democratic Front (Secular)', 'RSTJLKPS': 'Rashtrawadi Janlok Party (Satya)', 'RTRJP': 'Rashtriya Janta Party',
    'HRJNSVKP': 'Haryana Jan Sevak Party', 'LTSP': 'Loktanter Suraksha Party',
}

def fetch():
    if not os.path.exists(SRC):
        os.makedirs(os.path.dirname(SRC), exist_ok=True)
        req = urllib.request.Request(URL, headers={'User-Agent': 'janadesh-build'})
        with urllib.request.urlopen(req, timeout=300) as r, open(SRC + '.part', 'wb') as f:
            f.write(r.read())
        os.replace(SRC + '.part', SRC)

def code(state, year, raw):
    c = P.norm(raw)
    c = STATE_ALIAS.get((state, c)) or ALIAS.get(c, c)
    if c == 'SHS' and year >= 2023: c = 'SHS_SHINDE'      # the name and symbol went to the Shinde side in February 2023
    if c == 'JKPDFS': c = 'JKPDF'
    return c

def load(want):
    out = collections.defaultdict(lambda: collections.defaultdict(list))
    with gzip.open(SRC, 'rt', encoding='utf-8') as f:
        for x in csv.DictReader(f):
            state, year, no = x['state'], int(x['year']), int(x['ac_no'])
            if state == 'Andhra Pradesh' and year == 2014:   # the report covers both states: 1-119 are Telangana's seats
                if no <= 119: state = 'Telangana'
                else: no -= 119
            if (state, year) not in want or not x['votes']: continue
            c = code(state, year, x['party'])
            if c == 'NOTA': continue
            out[(state, year)][no].append((c, int(float(x['votes'])), x['candidate'], x['sex'][:1].upper(), int(x['age']) if x['age'].isdigit() else 0))
    return out

def clean(n):
    n = re.sub(r'\s+', ' ', n).strip(' .,')
    return n.title() if n.isupper() or n.islower() else n

def fill(cands):
    """same packing rules as build2.build_election: one entry per party (the best candidate), surplus independents go to others"""
    best, oth = {}, 0
    for c, v, *_ in cands:
        if c in best:
            if c in ('IND', 'OTH'): oth += v
        else: best[c] = v
    oth += best.pop('OTH', 0)
    items = sorted(best.items(), key=lambda x: -x[1])
    return items[:KTOP], oth + sum(v for _, v in items[KTOP:])

def main():
    fetch()
    index = json.load(open(f'{D}/index.json', encoding='utf-8'))
    todo = {(e['state'], e['year']): e for e in index['elections'] if e.get('partial')}
    if not todo:
        print('candidate votes: nothing to do'); return
    src = load(set(todo)); failed = False
    for f in sorted({e['file'] for e in todo.values()}):
        path = f'{D}/{f}.json'; els = json.load(open(path, encoding='utf-8'))
        names = json.load(open(f'{N}/{f}.json', encoding='utf-8')) if os.path.exists(f'{N}/{f}.json') else {}
        ef = f'{EXTRA}/{f}.json'; extra = json.load(open(ef, encoding='utf-8')) if os.path.exists(ef) else {}
        dirty = False
        for e in els:
            k = (e['state'], e['year'])
            if not e.get('partial') or e.get('full') or k not in src: continue
            got, seats, est, bad, recs, run2, shift = src[k], [], [], [], [], 0, []
            old = names.get(e['id']) or []
            for i, s in enumerate(e['seats']):
                fl = s[4]; res = [(e['parties'][fl[j]], fl[j + 1]) for j in range(0, len(fl), 2)]
                rec = {'no': s[0], 'name': s[1], 'cat': s[2], 'r': s[3], 'res': res, 'oth': s[5], 'extra': s[6:] or None}
                nm = list(old[i]) if i < len(old) and old[i] else ['', '']
                c = sorted(got.get(s[0], []), key=lambda x: -x[1])
                if not sum(x[1] for x in c):   # not in the report, or returned unopposed
                    est.append(s[1])
                else:
                    if c[0][0] != res[0][0] and res[0][0] != 'OTH': bad.append((s[0], s[1], c[0][0], res[0][0]))
                    r2 = c[1][0] if len(c) > 1 else ''
                    same2 = len(res) > 1 and r2 == res[1][0]
                    run2 += not same2
                    t0 = sum(v for _, v in res) + s[5]; t1 = sum(x[1] for x in c)
                    shift.append(abs(100 * res[0][1] / t0 - 100 * c[0][1] / t1))
                    rec['res'], rec['oth'] = fill(c)
                    nm = [nm[0] or clean(c[0][2]), (nm[1] if len(nm) > 1 and nm[1] and same2 else clean(c[1][2]) if len(c) > 1 else ''),
                          c[0][3] if c[0][3] in ('M', 'F') else '', c[0][4] if 18 <= c[0][4] <= 110 else 0]
                while nm and nm[-1] in ('', 0): nm.pop()
                recs.append(nm or None); seats.append(rec)
            print(f"{e['id']}: {len(seats) - len(est)}/{len(seats)} seats, runner-up party differs in {run2}, winner share moved {sum(shift) / len(shift):.2f} pts on average" + (f', kept: {", ".join(est)}' if est else ''))
            if bad:
                print('  NOT APPLIED, winners disagree:', bad[:8]); failed = True; continue
            repack(e, seats)
            e['partial'] = False; e['full'] = True; e['note'] = ''
            ent = todo[k]; ent['partial'] = False
            if est: e['est'] = ent['est'] = len(est)
            wins = collections.Counter(e['parties'][s[4][0]] for s in e['seats'] if s[4])
            ent['top'] = [list(x) for x in wins.most_common(3)]
            for c in e['parties']:
                if c not in index['parties']: index['parties'][c] = {'n': NAMES.get(c) or P.display(c), 'c': P.color(c)}
            names[e['id']] = extra[e['id']] = recs
            dirty = True
        if dirty:
            for p, o in ((path, els), (f'{N}/{f}.json', names), (ef, extra)):
                json.dump(o, open(p, 'w', encoding='utf-8', newline='\n'), separators=(',', ':'), ensure_ascii=False)
    json.dump(index, open(f'{D}/index.json', 'w', encoding='utf-8', newline='\n'), separators=(',', ':'), ensure_ascii=False)
    if failed: sys.exit(1)

if __name__ == '__main__':
    main()
