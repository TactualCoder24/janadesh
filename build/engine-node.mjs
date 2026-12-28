// Runs the page's own engine (build/engine.js) in Node, for the tests and for build/backtest.mjs. The few page helpers it needs are taken
// from the page's sources or stubbed, so there is no second copy of the model.
import fs from 'node:fs';
import vm from 'node:vm';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
export const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
export const read = p => fs.readFileSync(path.join(ROOT, p), 'utf8');
export const json = p => JSON.parse(read(p));
const line = (file, start) => { const l = read(file).split(/\r?\n/).find(x => x.startsWith(start)); if(!l) throw new Error(`${start} not found in ${file}`); return l; };

export const INDEX = json('source/data/index.json');
const files = new Map();
export const bundle = f => { if(!files.has(f)) files.set(f, json(`source/data/${f}.json`)); return files.get(f); };
export const byTime = (a, b) => a.year - b.year || a.label.localeCompare(b.label);

export function makeEngine(){
  const src = `'use strict'; let E = null, U = [], RES = null, LANG = 'en';
  const META = INDEX.parties, S = {partyEdit: {}};
  const t = k => k, pName = c => (META[c] && META[c].n) || c, pColor = c => (META[c] && META[c].c) || '#9aa0aa', allyName = a => a, allyColor = (n, m) => m.length ? pColor(m[0]) : '#9aa0aa';
  const renderResult = () => {}, undoNote = () => {}, cleanTouch = () => {}; let clamp = null; const realisticClamp = T => clamp ? clamp(T) : T;
  const entry = () => INDEX.elections.find(x => x.id === S.eid), bundle = async f => load(f);
  ${line('build/features/040-tools.js', 'const nameKey')}
  ${line('build/features/060-mapmodes.js', 'function seatKey')}
  ${read('build/engine.js')}
  ${read('build/features/005-safe.js')}
  const reset = o => Object.assign(S, {eid: null, mode: 'party', method: 'prop', fixNational: true, transfer: 100, pool: false, T: {}, locks: {}, regional: {}, reserved: {SC: {}, ST: {}}, overrides: {}, allyEdit: {}, partyEdit: {}, lab: null, wave: 'none', real: null, ahead: 0, mc: null, mcSig: {nat: 2, reg: 2, seat: 4, n: 200}}, o);
  async function open(id, o){ reset(Object.assign({eid: id}, o)); E = prepare((await bundle(entry().file)).find(e => e.id === id)); E.prev = await loadPrev(E.raw); buildUnits(); }
  ({S, open, buildUnits, simulate, winners, targets, coreShares, mcInput, mcKernel, mcSummary, sigOf, safeScenario, safeParties, safeData, setClamp: f => clamp = f, get E(){ return E; }, get U(){ return U; }})`;
  return vm.runInNewContext(src, {INDEX, load: bundle, console, Math, Float64Array, Int32Array, Uint8Array, Map, Set, Object, Array, JSON, isFinite});
}
// a small seeded generator (mulberry32), so results repeat
export const seeded = a => () => { a |= 0; a = a + 0x6D2B79F5 | 0; let x = Math.imul(a ^ a >>> 15, 1 | a); x = x + Math.imul(x ^ x >>> 7, 61 | x) ^ x; return ((x ^ x >>> 14) >>> 0) / 4294967296; };

// Pairs of consecutive elections of the same house, at least two years apart
export function pairs(from){
  const by = new Map(); INDEX.elections.forEach(e => { if(!by.has(e.file)) by.set(e.file, []); by.get(e.file).push(e); });
  const out = []; by.forEach(l => { l.sort(byTime); for(let i = 1; i < l.length; i++) if(l[i].year >= from && l[i].year - l[i - 1].year >= 2) out.push([l[i - 1], l[i]]); });
  return out;
}
// Open election a, set the vote shares that b really had, and return b's real seats per unit. Null when too many votes went to parties a did not have.
export async function replay(X, a, b, maxNew = 25){
  await X.open(a.id);
  const raw = bundle(b.file).find(x => x.id === b.id), votes = {}, seats = {}; let tot = 0, N = 0;
  raw.seats.forEach(s => { let top = null, best = -1; for(let k = 0; k < s[4].length; k += 2){ const p = raw.parties[s[4][k]], v = s[4][k + 1]; votes[p] = (votes[p] || 0) + v; tot += v; if(v > best){ best = v; top = p; } }
    tot += s[5] || 0; const m = s[6] || 1; N += m; if(top) seats[top] = (seats[top] || 0) + m; });
  let used = 0; const real = X.U.map(g => { if(g.key === 'OTH') return 0; const v = 100 * (votes[g.key] || 0) / tot; used += v; X.S.T[g.key] = v; return seats[g.key] || 0; });
  X.S.T.OTH = Math.max(0, 100 - used); real[real.length - 1] = N - real.reduce((x, y) => x + y, 0);
  return X.S.T.OTH > maxNew ? null : {real, N};
}
