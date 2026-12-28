// Scenarios arrive from links, pasted codes, embeds and saved data, so they can hold anything. safeData() keeps plain data only: no markup
// characters in any text or key, finite numbers, colours that are colours. safeScenario() then forces the shape the simulator expects.
// Function declarations only: the page's state is set up with them before this file runs.
function safeText(s, max){ return String(s).replace(/[<>"`\\\u0000-\u001f]/g, '').slice(0, max || 200); }
function safeHex(c){ return typeof c === 'string' && /^#[0-9a-f]{6}$/i.test(c) ? c : null; }
function safeData(v, depth){
  depth = depth || 0;
  if(v === null || typeof v === 'boolean') return v;
  if(typeof v === 'number') return isFinite(v) ? v : 0;
  if(typeof v === 'string') return safeText(v, 400);
  if(typeof v !== 'object' || depth > 8) return null;
  if(Array.isArray(v)) return v.slice(0, 2000).map(x => safeData(x, depth + 1));
  const out = {};
  Object.keys(v).slice(0, 2000).forEach(k => { const q = safeText(k, 120); if(q === '__proto__' || q === 'constructor' || q === 'prototype') return; out[q] = safeData(v[k], depth + 1); });
  return out;
}
function safeParties(o){
  const out = {}; if(!o || typeof o !== 'object' || Array.isArray(o)) return out; o = safeData(o);
  for(const k in o){ const e = {}, c = o[k] && safeHex(o[k].c), n = o[k] && typeof o[k].n === 'string' ? o[k].n.slice(0, 80) : ''; if(c) e.c = c; if(n) e.n = n; if(c || n) out[k] = e; }
  return out;
}
function safeScenario(raw){
  if(!raw || typeof raw !== 'object' || typeof raw.eid !== 'string') return null;
  const s = safeData(raw), obj = v => v && typeof v === 'object' && !Array.isArray(v) ? v : {}, num = (v, lo, hi, d) => typeof v === 'number' ? Math.max(lo, Math.min(hi, v)) : d;
  const nums = (o, lo, hi) => { const r = {}; o = obj(o); for(const k in o) if(typeof o[k] === 'number') r[k] = num(o[k], lo, hi); return r; }, one = (v, list) => list.includes(v) ? v : list[0];
  const text = v => typeof v === 'string' ? v : '', texts = o => { const r = {}; o = obj(o); for(const k in o) if(typeof o[k] === 'string' || o[k] === null) r[k] = o[k]; return r; };
  const out = {v: 1, eid: s.eid, next: !!s.next, ahead: Math.round(num(s.ahead, 0, 10, 0)), mode: one(s.mode, ['party', 'alliance']), method: one(s.method, ['prop', 'unif', 'core']), wave: one(s.wave, ['none', 'mild', 'strong']),
    T: nums(s.T, 0, 100), locks: {}, regional: {}, reserved: {SC: nums(obj(s.reserved).SC, -100, 100), ST: nums(obj(s.reserved).ST, -100, 100)}, overrides: texts(s.overrides), allyEdit: texts(s.allyEdit),
    transfer: num(s.transfer, 0, 100, 100) || 100, fixNational: s.fixNational !== false, pool: !!s.pool, swing: {a: text(obj(s.swing).a) || null, b: text(obj(s.swing).b) || null, pts: num(obj(s.swing).pts, -100, 100, 0)}, lab: null, real: null};
  for(const k in obj(s.locks)) out.locks[k] = !!s.locks[k];
  for(const r in obj(s.regional)) out.regional[r] = nums(s.regional[r], -100, 100);
  if(s.partyEdit) out.partyEdit = safeParties(s.partyEdit);
  if(s.real && typeof s.real === 'object') out.real = {on: !!s.real.on, months: num(s.real.months, 0, 60, 24)};
  if(s.lab && typeof s.lab === 'object'){ const L = s.lab, np = obj(L.np), sp = obj(L.sp), to = obj(L.to), pen = obj(L.pen);
    out.lab = {mom: {on: !!obj(L.mom).on}, np: {on: !!np.on, name: text(np.name).slice(0, 80), share: num(np.share, 0, 60, 10), color: safeHex(np.color) || '#00A6A6', from: nums(np.from, 0, 1000), spread: num(np.spread, 0, 100, 40)},
      sp: {on: !!sp.on, key: text(sp.key), share: num(sp.share, 0, 100, 30), name: text(sp.name).slice(0, 80), spread: num(sp.spread, 0, 100, 30)}, to: {p: nums(to.p, -100, 100), r: nums(to.r, -100, 100)}, pen: {on: !!pen.on, pts: num(pen.pts, 0, 100, 5)}};
    if(safeHex(sp.color)) out.lab.sp.color = sp.color; }
  if(s.lang === 'en' || s.lang === 'hi') out.lang = s.lang;
  return out;
}
