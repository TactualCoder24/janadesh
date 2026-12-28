import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {ROOT, INDEX, bundle, json, read} from '../build/engine-node.mjs';
const walk = d => fs.readdirSync(path.join(ROOT, d), {withFileTypes: true}).flatMap(f => f.isDirectory() ? walk(d + '/' + f.name) : [d + '/' + f.name]);

test('election data is well formed and matches the index', () => {
  for(const ent of INDEX.elections){
    const e = bundle(ent.file).find(x => x.id === ent.id); assert.ok(e, ent.id);
    assert.equal(e.seats.reduce((a, s) => a + (s[6] || 1), 0), ent.seats, ent.id + ' seats'); assert.equal(!!e.partial, !!ent.partial, ent.id);
    assert.equal(new Set(e.seats.map(s => s[0])).size, e.seats.length, ent.id + ' has a seat number twice');
    for(const s of e.seats){ assert.ok(s[5] >= 0 && s[4].length % 2 === 0, ent.id + ' ' + s[1]);
      for(let k = 0; k < s[4].length; k += 2){ assert.ok(s[4][k] < e.parties.length && s[4][k + 1] >= 0, ent.id + ' ' + s[1]); assert.ok(k === 0 || s[4][k + 1] <= s[4][k - 1], `${ent.id} ${s[1]}: parties out of order`); } }
    e.parties.forEach(p => assert.ok(p === 'OTH' || INDEX.parties[p], `${ent.id}: no name for ${p}`));
  }
});
test('winners agree with the official lists in build/seat_overrides', () => {
  const same = (a, b) => a === b || b === 'OTH';
  for(const f of fs.readdirSync(path.join(ROOT, 'build/seat_overrides'))){
    const m = f.match(/^(.*)-(\d{4})\.csv$/), ent = INDEX.elections.find(e => e.state === m[1] && e.year === +m[2]), e = bundle(ent.file).find(x => x.id === ent.id), won = new Map(e.seats.map(s => [s[0], e.parties[s[4][0]]]));
    let off = 0, n = 0; read('build/seat_overrides/' + f).split(/\r?\n/).forEach(l => { const p = l.split(',').map(x => x.trim()); if(!/^\d+$/.test(p[0])) return; n++; if(INDEX.parties[p[2]] && !same(won.get(+p[0]), p[2])) off++; });
    assert.equal(off, 0, `${f}: ${off} of ${n} winners differ`);
  }
});
test('index.html is the current build', () => {
  const page = read('index.html').replace(/\r/g, '');
  for(const f of ['build/engine.js', 'build/i18n.js', ...walk('build/features')]) assert.ok(page.includes(read(f).replace(/\r/g, '').trim()), `${f} changed: run python build/make_dist.py`);
  assert.equal(read('source/pages.css').replace(/\r/g, ''), read('build/pages.css').replace(/\r/g, ''));
});
test('static pages: every link leads somewhere and every page is in the sitemap', () => {
  const pages = ['elections', 'assembly', 'lok-sabha', 'hi'].flatMap(walk), map = read('sitemap.xml'), seen = new Map(), titles = new Set();
  const exists = p => { if(!seen.has(p)) seen.set(p, fs.existsSync(path.join(ROOT, p))); return seen.get(p); };
  assert.ok(pages.length > 1000);
  for(const p of pages){
    const html = read(p), dir = path.posix.dirname(p); assert.ok(map.includes(`/${dir}/</loc>`), p + ' missing from the sitemap');
    const title = html.match(/<title>(.*?)<\/title>/)[1]; assert.ok(!titles.has(title), 'same title twice: ' + title); titles.add(title);
    for(const [, h] of html.matchAll(/(?:href|src)="([^"]*)"/g)){ if(/^https?:/.test(h)) continue; assert.ok(!h.startsWith('~'), p);
      const to = path.posix.normalize(path.posix.join(dir, h.split(/[?#]/)[0] || '.')); assert.ok(exists(to.endsWith('/') || to === '.' ? path.posix.join(to, 'index.html') : to), `${p} -> ${h}`); }
    assert.ok(!/undefined|NaN|>None</.test(html), p);
  }
});
test('links from the pages into the app open a real seat or election', () => {
  const slug = s => s.toLowerCase().replace(/&/g, 'and').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, ''), seats = new Set(json('source/data/search.json').map(i => `${i[2].toLowerCase()}/${slug(i[1])}/${slug(i[0])}`)), files = new Set(INDEX.elections.map(e => e.file)), bad = new Set();
  for(const p of ['elections', 'assembly', 'lok-sabha', 'hi'].flatMap(walk)) for(const [, kind, rest] of read(p).matchAll(/#\/(seat|sim)\/([^"]*)"/g)) if(!(kind === 'seat' ? seats : files).has(rest)) bad.add(rest);
  assert.deepEqual([...bad].slice(0, 10), []);
});
test('the service worker leaves the static pages alone', () => { assert.match(read('sw.js'), /app \? networkFirst\(new Request\('\.\/'\)/); });
test('the page does not reach for the browser history through its own history() function', () => {
  for(const f of ['build/template.html', ...walk('build/features')]) assert.ok(!/(^|[^.a-zA-Z])history\.(back|length|replaceState|pushState)/m.test(read(f)), f + ': use window.history');
});
test('today\'s alliances name real parties of the latest elections', () => {
  const now = json('source/ref/alliances-now.json').elections; assert.equal(now['ls-2024'].ally.SAD, 'NDA'); assert.equal(now['ae-punjab-2022'].ally.SAD, now['ae-punjab-2022'].ally.BJP);
  for(const [id, n] of Object.entries(now)){ const ent = INDEX.elections.find(e => e.id === id), e = bundle(ent.file).find(x => x.id === id);
    assert.ok(n.en && n.hi, id); for(const p in n.ally) assert.ok(e.parties.includes(p), `${id}: ${p}`); }
});
test('the sitting Lok Sabha adds up', () => {
  const d = json('source/ref/ls-now.json'); assert.equal(d.groups.reduce((a, g) => a + g[1], 0), 543); assert.equal(d.parties.reduce((a, p) => a + p.n, 0) + d.vacant.n, 543);
});
