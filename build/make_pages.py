"""Static pages that search engines can read (the app itself lives behind # links, which they do not index separately):

  elections/                          upcoming elections, from source/ref/calendar.json
  elections/<state>-<year>/           one page per assembly election due in FEATURED (also in Hindi under hi/elections/)
  assembly/, assembly/<state>/        every assembly: past results and the seats of the latest election
  assembly/<state>/<seat>/            seat pages for the states voting in FEATURED (all states with --all-seats)
  lok-sabha/, lok-sabha/<state>/<seat>/   all 543 Lok Sabha seats
  sitemap.xml, robots.txt

Everything shown is a past official result or a window from the calendar file. No projections. Run by make_dist.py; links are relative,
so the pages work at a domain root and in a sub-folder (GitHub Pages).
"""
import os, re, sys, json, shutil, hashlib, collections
from html import escape as esc
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, 'source')
SITE = 'https://janadesh-smoky.vercel.app/'
FEATURED = '2027'
DIRS = ['elections', 'assembly', 'lok-sabha', 'hi']
rd = lambda p: json.load(open(os.path.join(SRC, p), encoding='utf-8'))

INDEX = rd('data/index.json'); META = INDEX['parties']; CAL = rd('ref/calendar.json'); NOW = rd('ref/alliances-now.json')
EL = sorted(INDEX['elections'], key=lambda e: (e['year'], e['label']))
i18n = open(os.path.join(HERE, 'i18n.js'), encoding='utf-8').read()
def js_map(name):
    body = i18n[i18n.index(f'const {name} = {{'):]; body = body[:body.index('};')]
    return {a or b or c: d for a, b, c, d in re.findall(r"""(?:'([^']+)'|"([^"]+)"|([\w]+))\s*:\s*'([^']*)'""", body)}
HI_STATE, HI_PARTY = js_map('HI_STATE'), js_map('HI_PARTY')

slug = lambda s: re.sub(r'^-|-$', '', re.sub(r'[^a-z0-9]+', '-', str(s).lower().replace('&', 'and')))
key = lambda s: re.sub(r'[^a-z]', '', re.sub(r'\((sc|st)\)', '', s.lower()))
def num(n):
    """Indian digit grouping: 12,34,567"""
    s = str(int(n)); head, tail = s[:-3], s[-3:]
    return re.sub(r'(?<=\d)(?=(\d\d)+$)', ',', head) + ',' + tail if head else tail
pct = lambda a, b: f'{100 * a / b:.1f}%' if b else ''
MONTHS = {'en': 'January February March April May June July August September October November December'.split(),
          'hi': 'जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर'.split()}
def window(it, lang='en'):
    if it.get('date'):
        y, m, d = it['date'].split('-'); return f"{int(d)} {MONTHS[lang][int(m) - 1]} {y}"
    (y1, m1), (y2, m2) = it['from'].split('-'), it['to'].split('-')
    a, b = MONTHS[lang][int(m1) - 1], MONTHS[lang][int(m2) - 1]; to = ' to ' if lang == 'en' else ' से '
    return f'{a} {y1}' if (y1, m1) == (y2, m2) else f'{a}{to}{b} {y2}' if y1 == y2 else f'{a} {y1}{to}{b} {y2}'

class Seat:
    def __init__(s, e, raw, names):
        s.e, s.no, s.name, s.cat, s.r = e, raw[0], raw[1], raw[2], e['regions'][raw[3]] if raw[3] >= 0 else ''
        s.res = [(e['parties'][raw[4][k]], raw[4][k + 1]) for k in range(0, len(raw[4]), 2)]
        s.oth = raw[5]; s.tot = sum(v for _, v in s.res) + s.oth
        n = (names or []) + ['', '']; s.wn, s.rn = n[0], n[1]
        s.w = s.res[0] if s.res else ('OTH', 0); s.ru = s.res[1] if len(s.res) > 1 else None
        s.margin = s.w[1] - (s.ru[1] if s.ru else 0); s.mp = 100 * s.margin / s.tot if s.tot else 0
BUN = {}
APP = {f'{x[2].lower()}/{slug(x[1])}/{slug(x[0])}' for x in rd('data/search.json')}
def app_seat(kind, state, name):
    """the app's address of a seat; its search list drops brackets such as 'Mahuva (Bhavnagar)'"""
    a, b = (f'{kind.lower()}/{slug(state)}/{slug(n)}' for n in (name, re.sub(r'\(.*?\)', '', name)))
    return a if a in APP else b
def bundle(f):
    if f not in BUN:
        nm = rd(f'names/{f}.json') if os.path.exists(f'{SRC}/names/{f}.json') else {}
        BUN[f] = [(e, [Seat(e, s, (nm.get(e['id']) or [None] * 999)[i]) for i, s in enumerate(e['seats'])])
                  for e in sorted(rd(f'data/{f}.json'), key=lambda e: (e['year'], e['label']))]
    return BUN[f]

def party(p, lang='en', short=False):
    if p == 'OTH': n = 'Others' if lang == 'en' else 'अन्य'
    elif lang == 'hi': n = HI_PARTY.get(p, META.get(p, {}).get('n', p))
    else: n = p if short else META.get(p, {}).get('n', p)
    return f'<i class="p" style="background:{META.get(p, {}).get("c", "#9aa0aa")}"></i>{esc(n)}'

CSSV = hashlib.md5(open(os.path.join(HERE, 'pages.css'), 'rb').read()).hexdigest()[:8]
URLS = []
def write(path, title, desc, body, crumbs, lang='en', alt=None):
    """path ends in '/'; crumbs: [(name, path)] from the top, without this page; alt: the same page in the other language"""
    up = '../' * path.count('/')
    def fix(m): return m.group(1) + up + m.group(2)
    body = re.sub(r'(href=")~/([^"]*)', fix, body)
    trail = [('Janadesh', '')] + crumbs
    ld = {'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement':
          [{'@type': 'ListItem', 'position': i + 1, 'name': n, 'item': SITE + p} for i, (n, p) in enumerate(trail + [(title, path)])]}
    hrefl = ''
    if alt:
        en, hi = (path, alt) if lang == 'en' else (alt, path)
        hrefl = f'<link rel="alternate" hreflang="en" href="{SITE}{en}"><link rel="alternate" hreflang="hi" href="{SITE}{hi}">'
    T = {'en': ('App', 'Upcoming elections', 'Lok Sabha seats', 'Assemblies', 'Simulation only.', 'Janadesh is a seat simulator, not a forecast. The results on this page are past official results.',
                'Results: Election Commission of India, through open datasets. Expected dates: Wikipedia and news reports.', 'Report a mistake'),
         'hi': ('ऐप', 'आने वाले चुनाव', 'लोकसभा सीटें', 'विधानसभाएँ', 'सिर्फ़ सिम्युलेशन।', 'जनादेश सीटों का सिम्युलेटर है, भविष्यवाणी नहीं। इस पन्ने के नतीजे पिछले आधिकारिक नतीजे हैं।',
                'नतीजे: भारत निर्वाचन आयोग, खुले डेटासेट के ज़रिए। संभावित तारीखें: विकिपीडिया और समाचार रिपोर्ट।', 'गलती बताएँ')}[lang]
    html = f'''<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} | Janadesh</title><meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{SITE}{path}">{hrefl}
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{SITE}{path}"><meta property="og:image" content="{SITE}logo/janadesh-social.png">
<link rel="icon" href="{up}logo/janadesh-icon-192.png"><link rel="stylesheet" href="{up}source/pages.css?v={CSSV}">
<script>try{{var t=JSON.parse(localStorage.getItem('janadesh:theme'));if(t==='dark'||t==='light')document.documentElement.setAttribute('data-theme',t)}}catch(e){{}}</script>
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False).replace('</', '<\\/')}</script></head>
<body><div class="w"><header><a class="b" href="{up}">{'Janadesh' if lang == 'en' else 'जनादेश'}</a><a href="{up}">{T[0]}</a><a href="{up}elections/">{T[1]}</a><a href="{up}lok-sabha/">{T[2]}</a><a href="{up}assembly/">{T[3]}</a>{f'<a href="{up}{alt}" lang="{"hi" if lang == "en" else "en"}">{"हिंदी" if lang == "en" else "English"}</a>' if alt else ''}</header>
<main><p class="crumb">{' › '.join(f'<a href="{up}{p}">{esc(n)}</a>' for n, p in trail)}</p>
<h1>{esc(title)}</h1>
{body}</main>
<footer><p class="sim"><b>{T[4]}</b> {T[5]}</p><p>{T[6]} <a href="https://github.com/TactualCoder24/janadesh/issues/new">{T[7]}</a></p></footer></div></body></html>
'''
    d = os.path.join(ROOT, *path.strip('/').split('/')); os.makedirs(d, exist_ok=True)
    open(os.path.join(d, 'index.html'), 'w', encoding='utf-8', newline='\n').write(html); URLS.append(path)

def tally(seats, e):
    c = collections.Counter(s.w[0] for s in seats); v = collections.Counter()
    for s in seats:
        for p, n in s.res: v[p] += n
        v['OTH'] += s.oth
    return c, v, sum(v.values())
def bar(c, n):
    return '<div class="bar" aria-hidden="true">' + ''.join(f'<i style="width:{100 * k / n:.2f}%;background:{META.get(p, {}).get("c", "#9aa0aa")}"></i>' for p, k in c.most_common()) + '</div>'
def slugs(seats, base):
    """seat -> path, unique inside its folder"""
    used, out = set(), {}
    for s in seats:
        g = slug(s.name) or str(s.no)
        if (s.r if base == 'lok-sabha/' else '', g) in used: g += f'-{s.no}'
        used.add((s.r if base == 'lok-sabha/' else '', g))
        out[s.no if base != 'lok-sabha/' else (s.r, s.name)] = (f'{base}{slug(s.r)}/{g}/' if base == 'lok-sabha/' else f'{base}{g}/')
    return out

def seat_page(kind, state, s, path, hist, crumbs, sim, near, twin=False):
    house = 'Lok Sabha' if kind == 'LS' else f'{state} assembly'
    y = s.e['label']; cat = {'SC': ', reserved for Scheduled Castes', 'ST': ', reserved for Scheduled Tribes'}.get(s.cat, '')
    who = f'{s.wn} of the ' if s.wn else 'The '
    wname = META.get(s.w[0], {}).get('n', s.w[0])
    if s.w[0] == 'IND': lead = f'{s.wn or "An independent"} won as an independent' if s.wn else 'An independent won'
    else: lead = f'{who}{wname} won'
    contest = f' by {num(s.margin)} votes ({s.mp:.1f}% of the votes)' + (f', ahead of {esc(s.rn + " of the " if s.rn and s.ru[0] != "IND" else s.rn + ", " if s.rn else "")}{esc("an independent" if s.ru[0] == "IND" else META.get(s.ru[0], {}).get("n", s.ru[0]))}' if s.ru else '') if s.ru and s.tot else ' without a contest'
    rows = ''.join(f'<tr><td>{party(p)}</td><td class="n">{num(v)}</td><td class="n">{pct(v, s.tot)}</td></tr>' for p, v in s.res) + (f'<tr><td>{party("OTH")}</td><td class="n">{num(s.oth)}</td><td class="n">{pct(s.oth, s.tot)}</td></tr>' if s.oth else '')
    h = ''.join(f'<tr><td>{esc(o.e["label"])}</td><td>{party(o.w[0], short=True)}{f"<br><span class=s>{esc(o.wn)}</span>" if o.wn else ""}</td><td class="n">{pct(o.w[1], o.tot)}</td><td>{party(o.ru[0], short=True) if o.ru else ""}</td><td class="n">{num(o.margin)}</td></tr>' for o in reversed(hist))
    app = f'~/#/seat/{app_seat(kind, s.r if kind == "LS" else state, s.name)}'
    body = f'''<p class="lede">{esc(s.name)} is {"a Lok Sabha constituency" if kind == "LS" else f"constituency {s.no} of the {esc(house)}"}{f" in {esc(s.r)}" if kind == "LS" else f" ({esc(s.r)} district)" if s.r else ""}{cat}. {esc(lead)} in {esc(y)}{contest}.</p>
<p><a class="go" href="{app}">See every election here</a><a class="go alt" href="~/#/sim/{sim}">Simulate the next election</a></p>
<h2>{esc(y)} result</h2><div class="tw"><table><thead><tr><th>Party</th><th class="n">Votes</th><th class="n">Share</th></tr></thead><tbody>{rows}</tbody></table></div>
<h2>Past winners</h2><div class="tw"><table><thead><tr><th>Year</th><th>Winner</th><th class="n">Share</th><th>Runner-up</th><th class="n">Margin (votes)</th></tr></thead><tbody>{h}</tbody></table></div>
<p class="s">General elections on the current boundaries. By-elections are not included.</p>
<h2>More seats</h2><ul class="cols">{near}</ul>'''
    t = f'{s.name} {"Lok Sabha" if kind == "LS" else "assembly"} constituency' + (f', {s.r}' if kind == 'LS' else f' {s.no}, {state}' if twin else f', {state}')
    write(path, t, f'{s.name} ({s.r if kind == "LS" else state}): {y} result, winner, margin and past winners, plus a simulator for the next election.', body, crumbs)

def near_links(order, s, paths, k):
    i = order.index(s); pick = [o for o in order[max(0, i - 4):i + 5] if o is not s]
    return ''.join(f'<li><a href="~/{paths[k(o)]}">{esc(o.name)}</a></li>' for o in pick)

HI = {'t': '{s} विधानसभा चुनाव {y}', 'exp': 'संभावित समय: <b>{w}</b>। तारीख़ का ऐलान निर्वाचन आयोग करता है; {d} तक घोषित नहीं हुई थी।', 'date': 'मतदान: <b>{w}</b>।', 'seats': 'सदन में {n} सीटें हैं और बहुमत के लिए {m} चाहिए।',
      'last': '{y} में {p} ने {n} सीटें जीतीं।', 'go': '{y} का सिम्युलेशन करें', 'prev': '{y} का नतीजा', 'party': 'दल', 'won': 'सीटें', 'votes': 'वोट', 'share': 'वोट %', 'close': '{y} की सबसे कांटे की सीटें',
      'ally': 'आज के गठबंधन', 'closes': 'इन {n} सीटों पर जीत का अंतर सबसे कम था। कुल {k} सीटें 5% से कम अंतर से तय हुईं।', 'seat': 'सीट', 'win': 'विजेता', 'ru': 'दूसरे स्थान पर', 'mar': 'अंतर (वोट)', 'hist': 'पिछले चुनाव', 'yr': 'साल', 'big': 'सबसे बड़ा दल', 'all': 'सभी सीटें', 'q': 'सीट के पन्ने पर पूरा नतीजा (अंग्रेज़ी में)', 'up': 'आने वाले चुनाव'}
EN = {'t': '{s} assembly election {y}', 'exp': 'Expected <b>{w}</b>. The Election Commission sets the date and had not announced it as of {d}.', 'date': 'Polling: <b>{w}</b>.', 'seats': 'The house has {n} seats, so a majority needs {m}.',
      'last': 'In {y} the largest party was the {p} with {n} seats.', 'go': 'Simulate {y}', 'prev': '{y} result', 'party': 'Party', 'won': 'Seats', 'votes': 'Votes', 'share': 'Vote share', 'close': 'Closest seats in {y}',
      'ally': 'Alliances today', 'closes': 'The {n} seats won by the smallest margins. In all, {k} seats were decided by less than 5% of the votes.', 'seat': 'Seat', 'win': 'Winner', 'ru': 'Runner-up', 'mar': 'Margin (votes)', 'hist': 'Past elections', 'yr': 'Year', 'big': 'Largest party', 'all': 'All seats', 'q': 'Each seat has its own page with the full result.', 'up': 'Upcoming elections'}
def asof(lang):
    y, m, d = CAL['asof'].split('-'); return f'{int(d)} {MONTHS[lang][int(m) - 1]} {y}'

def election_page(it, lang):
    X = EN if lang == 'en' else HI; st = it['state']; year = it['from'][:4]; f = 'ae-' + slug(st).replace('jammu-and-kashmir', 'jammu-kashmir')
    past = bundle(f); e, seats = past[-1]; c, v, tot = tally(seats, e); n = len(seats); paths = slugs(seats, f'assembly/{slug(st)}/')
    sn = st if lang == 'en' else HI_STATE.get(st, st); pn = lambda p: META.get(p, {}).get('n', p) if lang == 'en' else HI_PARTY.get(p, META.get(p, {}).get('n', p))
    top = c.most_common(1)[0]; when = X['date' if it.get('date') else 'exp'].format(w=window(it, lang), d=asof(lang))
    show = [p for p in sorted(v, key=lambda p: (-c[p], -v[p])) if p != 'OTH' and (c[p] or v[p] / tot >= .01)]
    rest = tot - sum(v[p] for p in show)
    rows = ''.join(f'<tr><td>{party(p, lang)}</td><td class="n">{c[p]}</td><td class="n">{num(v[p])}</td><td class="n">{pct(v[p], tot)}</td></tr>' for p in show) + f'<tr><td>{party("OTH", lang)}</td><td class="n">{n - sum(c[p] for p in show)}</td><td class="n">{num(rest)}</td><td class="n">{pct(rest, tot)}</td></tr>'
    close = sorted((s for s in seats if s.ru), key=lambda s: s.mp); k5 = sum(s.mp < 5 for s in close); m = min(15, len(close))
    cl = ''.join(f'<tr><td><a href="~/{paths[s.no]}">{esc(s.name)}</a></td><td>{party(s.w[0], lang, True)}</td><td>{party(s.ru[0], lang, True)}</td><td class="n">{num(s.margin)}<br><span class="s">{s.mp:.1f}%</span></td></tr>' for s in close[:m])
    hist = ''
    for e2, s2 in reversed(past[-6:]):
        c2, _, _ = tally(s2, e2); hist += f'<tr><td>{esc(e2["label"])}</td><td>{party(c2.most_common(1)[0][0], lang)}</td><td class="n">{c2.most_common(1)[0][1]} / {len(s2)}</td></tr>'
    al = NOW['elections'].get(e['id'])
    body = f'''<p class="lede">{when} {X['seats'].format(n=n, m=n // 2 + 1)} {esc(X['last'].format(y=e['label'], p=pn(top[0]), n=top[1]))}</p>
<p><a class="go" href="~/#/sim/{f}">{X['go'].format(y=year)}</a><a class="go alt" href="~/assembly/{slug(st)}/">{X['all']}</a></p>{f"<h2>{X['ally']}</h2><p>{esc(al[lang])}</p>" if al else ''}
<h2>{X['prev'].format(y=esc(e['label']))}</h2>{bar(c, n)}<div class="tw"><table><thead><tr><th>{X['party']}</th><th class="n">{X['won']}</th><th class="n">{X['votes']}</th><th class="n">{X['share']}</th></tr></thead><tbody>{rows}</tbody></table></div>
<h2>{X['close'].format(y=esc(e['label']))}</h2><p>{X['closes'].format(n=m, k=k5)}</p><div class="tw"><table><thead><tr><th>{X['seat']}</th><th>{X['win']}</th><th>{X['ru']}</th><th class="n">{X['mar']}</th></tr></thead><tbody>{cl}</tbody></table></div>
<h2>{X['hist']}</h2><div class="tw"><table><thead><tr><th>{X['yr']}</th><th>{X['big']}</th><th class="n">{X['won']}</th></tr></thead><tbody>{hist}</tbody></table></div>
<h2>{X['all']}</h2><p>{X['q']}</p><ul class="cols">{''.join(f'<li><a href="~/{paths[s.no]}">{s.no}. {esc(s.name)}</a></li>' for s in seats)}</ul>'''
    p = f'elections/{slug(st)}-{year}/'; me, other = (p, 'hi/' + p) if lang == 'en' else ('hi/' + p, p)
    d = {'en': f'{st} votes next in {window(it)}. Last result by party, the {m} closest seats, past winners and a seat-by-seat simulator.', 'hi': f'{sn} में अगला चुनाव {window(it, "hi")}। पिछला नतीजा, सबसे कांटे की सीटें और सीट-दर-सीट सिम्युलेटर।'}[lang]
    write(me, X['t'].format(s=sn, y=year), d, body, [(X['up'], 'elections/')], lang, other)

def main():
    all_seats = '--all-seats' in sys.argv
    for d in DIRS: shutil.rmtree(os.path.join(ROOT, d), ignore_errors=True)
    shutil.copy(os.path.join(HERE, 'pages.css'), os.path.join(SRC, 'pages.css'))
    ae = {}
    for e in EL:
        if e['kind'] == 'AE': ae[e['state']] = e
    feat = [i for i in CAL['items'] if i['kind'] == 'AE' and i['from'].startswith(FEATURED) and i['state'] in ae]
    for it in feat:
        for lang in ('en', 'hi'): election_page(it, lang)
    # upcoming elections
    fp = {i['id']: f"elections/{slug(i['state'])}-{FEATURED}/" for i in feat}
    def row(i):
        name = f"{i['state']} assembly" if i['kind'] == 'AE' else 'Lok Sabha' if i['kind'] == 'LS' else 'President of India'
        link = fp.get(i['id']) or (f"assembly/{slug(i['state'])}/" if i['kind'] == 'AE' else 'lok-sabha/' if i['kind'] == 'LS' else '#/rajyasabha')
        last = ae[i['state']] if i['kind'] == 'AE' else [e for e in EL if e['kind'] == 'LS'][-1] if i['kind'] == 'LS' else None
        return f"<tr><td><a href=\"~/{link}\">{esc(name)}</a></td><td>{window(i)}</td><td class=\"n\">{last['seats'] if last else ''}</td><td>{party(last['top'][0][0], short=True) + ' ' + str(last['top'][0][1]) + ' (' + last['label'] + ')' if last else ''}</td></tr>"
    head = '<div class="tw"><table><thead><tr><th>Election</th><th>Expected</th><th class="n">Seats</th><th>Largest party last time</th></tr></thead><tbody>'
    a = [i for i in CAL['items'] if i['from'].startswith(FEATURED)]; b = [i for i in CAL['items'] if not i['from'].startswith(FEATURED)]
    write('elections/', 'Upcoming elections in India', f'When each state assembly and the Lok Sabha vote next, starting with the {len(feat)} state elections of {FEATURED}, with past results and a seat simulator.',
          f'<p class="lede">{len(feat)} states are due to elect new assemblies in {FEATURED}. Dates are expected windows from each house\'s five-year term, as of {asof("en")}; the Election Commission announces the actual schedule.</p><h2>{FEATURED}</h2>{head}{"".join(map(row, a))}</tbody></table></div><h2>After {FEATURED}</h2>{head}{"".join(map(row, b))}</tbody></table></div>', [])
    # assemblies
    fstates = {i['state'] for i in feat}
    for st, ent in sorted(ae.items()):
        past = bundle(ent['file']); e, seats = past[-1]; c, v, tot = tally(seats, e); base = f'assembly/{slug(st)}/'; paths = slugs(seats, base); own = all_seats or st in fstates
        cr = [('Assemblies', 'assembly/')]
        hist = ''.join(f'<tr><td>{esc(e2["label"])}</td><td class="n">{len(s2)}</td><td>' + ', '.join(f'{party(p, short=True)} {k}' for p, k in tally(s2, e2)[0].most_common(3)) + '</td></tr>' for e2, s2 in reversed(past))
        link = lambda s: f'~/{paths[s.no]}' if own else f'~/#/seat/{app_seat("AE", st, s.name)}'
        sr = ''.join(f'<tr><td class="n">{s.no}</td><td><a href="{link(s)}">{esc(s.name)}</a></td><td>{party(s.w[0], short=True)}{f"<br><span class=s>{esc(s.wn)}</span>" if s.wn else ""}</td><td class="n">{num(s.margin)}</td></tr>' for s in seats)
        nxt = next((i for i in CAL['items'] if i['kind'] == 'AE' and i['state'] == st), None)
        t2 = c.most_common(1)[0]
        write(base, f'{st} assembly: results and seats', f'{st} assembly election results since {past[0][0]["label"]}, and the winner and margin in all {len(seats)} seats in {e["label"]}.',
              f'<p class="lede">{esc(META.get(t2[0], {}).get("n", t2[0]))} won {t2[1]} of {len(seats)} seats in {esc(e["label"])}, the latest election here.{f" The next one is expected {window(nxt)}." if nxt else ""}</p><p><a class="go" href="~/#/sim/{ent["file"]}">Simulate the next election</a>{f"""<a class="go alt" href="~/{fp[nxt["id"]]}">{FEATURED} election page</a>""" if nxt and nxt["id"] in fp else ""}</p><h2>Seats in {esc(e["label"])}</h2><div class="tw"><table><thead><tr><th class="n">No.</th><th>Seat</th><th>Winner</th><th class="n">Margin (votes)</th></tr></thead><tbody>{sr}</tbody></table></div><h2>Past elections</h2><div class="tw"><table><thead><tr><th>Year</th><th class="n">Seats</th><th>Top three parties</th></tr></thead><tbody>{hist}</tbody></table></div>', cr)
        if own:
            cur = [(e2, {s.no: s for s in s2}) for e2, s2 in past if e2['year'] >= 2008 and len(s2) == len(seats)]
            for s in seats:
                h = [m[s.no] for _, m in cur if s.no in m]
                seat_page('AE', st, s, paths[s.no], h, cr + [(st, base)], ent['file'], near_links(seats, s, paths, lambda o: o.no), sum(o.name == s.name for o in seats) > 1)
    write('assembly/', 'State assemblies of India', f'Election results of {len(ae)} state assemblies, seat by seat, with a simulator for the next election.',
          '<p class="lede">Past results and the winner of every seat, for each assembly in the data.</p><ul class="cols">' + ''.join(f'<li><a href="~/assembly/{slug(s)}/">{esc(s)}</a> <span class="s">{e["seats"]} seats</span></li>' for s, e in sorted(ae.items())) + '</ul>', [])
    # Lok Sabha
    past = bundle('ls'); e, seats = past[-1]; paths = slugs(seats, 'lok-sabha/'); by = collections.defaultdict(list); k = lambda s: (s.r, s.name)
    for s in seats: by[s.r].append(s)
    cur = [{(s.r, key(s.name)): s for s in s2} for e2, s2 in past if e2['year'] >= 2009]
    for r, ss in by.items():
        for s in ss:
            h = [m[(r, key(s.name))] for m in cur if (r, key(s.name)) in m]
            seat_page('LS', r, s, paths[k(s)], h, [('Lok Sabha seats', 'lok-sabha/')], 'ls', near_links(ss, s, paths, k) if len(ss) > 1 else '<li><a href="~/lok-sabha/">All Lok Sabha seats</a></li>')
    write('lok-sabha/', f'All {len(seats)} Lok Sabha seats', f'Every Lok Sabha constituency by state, with the {e["label"]} winner, margin and past results.',
          f'<p class="lede">Pick a constituency for its {esc(e["label"])} result, margin and past winners.</p><p><a class="go" href="~/#/sim/ls">Simulate the next Lok Sabha</a></p>' + ''.join(f'<h2>{esc(r)}</h2><ul class="cols">' + ''.join(f'<li><a href="~/{paths[k(s)]}">{esc(s.name)}</a> <span class="s">{esc(s.w[0])}</span></li>' for s in ss) + '</ul>' for r, ss in sorted(by.items())), [])
    assert len(URLS) == len(set(URLS)), 'two pages share an address'
    open(os.path.join(ROOT, 'sitemap.xml'), 'w', encoding='utf-8', newline='\n').write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + '\n'.join(f'<url><loc>{SITE}{u}</loc></url>' for u in [''] + sorted(URLS)) + '\n</urlset>\n')
    open(os.path.join(ROOT, 'robots.txt'), 'w', encoding='utf-8', newline='\n').write(f'User-agent: *\nAllow: /\nSitemap: {SITE}sitemap.xml\n')
    print('static pages:', len(URLS), 'incl.', len(feat), f'elections of {FEATURED}')

if __name__ == '__main__':
    main()
