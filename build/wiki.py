"""Wikipedia pages for the fetch_*.py scripts, cached in dl/wiki/ (delete a file there to read it again).

Set by update_data.py: JANADESH_WIKI_CACHE (another cache folder), JANADESH_REF_OUT (write there instead of source/ref/) and JANADESH_WIKI_AT (an ISO time: read each page as it stood then).
"""
import os, json, time, urllib.request, urllib.parse, urllib.error
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.environ.get('JANADESH_WIKI_CACHE') or os.path.join(ROOT, 'dl', 'wiki')
AT = os.environ.get('JANADESH_WIKI_AT')
REF = os.environ.get('JANADESH_REF_OUT') or os.path.join(ROOT, 'source', 'ref')
UA = os.environ.get('JANADESH_UA') or 'janadesh-build/1.0 (https://github.com/TactualCoder24/janadesh)'

def api(**q):
    url = 'https://en.wikipedia.org/w/api.php?' + urllib.parse.urlencode(dict(q, format='json', formatversion=2))
    for attempt in range(5):
        try:
            data = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=90)); time.sleep(1); return data
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503): raise
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(5 * (attempt + 1))
    raise RuntimeError('Wikipedia did not answer')

def page(title, name):
    """The rendered HTML of a page ('' when it does not exist); name is its file name in the cache."""
    f = os.path.join(CACHE, name + '.json')
    if not os.path.exists(f):
        os.makedirs(CACHE, exist_ok=True)
        q = {'page': title, 'redirects': 1}
        if AT:
            p = api(action='query', prop='revisions', titles=title, redirects=1, rvprop='ids', rvlimit=1, rvstart=AT)['query']['pages'][0]
            if p.get('revisions'): q = {'oldid': p['revisions'][0]['revid']}
        data = api(action='parse', prop='text', **q)
        if 'parse' not in data and data.get('error', {}).get('code') != 'missingtitle': raise RuntimeError(str(data.get('error')))
        json.dump(data, open(f, 'w', encoding='utf-8'))
    j = json.load(open(f, encoding='utf-8'))
    return j['parse']['text'] if 'parse' in j else ''
