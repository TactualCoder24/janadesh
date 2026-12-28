// How well does the simulator turn votes into seats? For every pair of consecutive elections since 1990, start from the earlier one, enter the
// vote shares of the later one, and compare the simulated seats with the real ones. Writes source/ref/accuracy.json for the accuracy page.
//   node build/backtest.mjs            (about a minute; uses up to 4 cores)
import {Worker, isMainThread, parentPort, workerData} from 'node:worker_threads';
import fs from 'node:fs';
import path from 'node:path';
import {ROOT, makeEngine, pairs, replay, seeded} from './engine-node.mjs';
export const SIG = {nat: 5, reg: 3, seat: 6, n: 150};   // the Odds tab's starting values (template.html, mcSig), with fewer runs
const METHODS = ['prop', 'unif', 'core'], FROM = 1990;

export async function test(list, sig, first = 0, step = 1){
  const X = makeEngine(), out = [];
  for(let i = first; i < list.length; i += step){
    const [a, b] = list[i], r = await replay(X, a, b); if(!r){ out.push({id: b.id, kind: b.kind, label: b.label, skip: true}); continue; }
    const top = v => v.indexOf(Math.max(...v)), row = {id: b.id, kind: b.kind, year: b.year, label: b.label};
    for(const m of METHODS){ X.S.method = m; const c = X.winners(X.simulate(X.targets()), {}).counts;
      row[m] = {off: 50 * c.reduce((s, v, k) => s + Math.abs(v - r.real[k]), 0) / r.N, right: top([...c]) === top(r.real)}; }
    X.S.method = 'prop'; X.S.mcSig = sig;
    const D = X.mcInput(), s = X.mcSummary(D, X.mcKernel(D, seeded(1000 + i))); row.in = 0; row.of = 0;
    X.U.forEach((g, k) => { if(g.key === 'OTH' || Math.max(r.real[k], g.baseSeats) < .05 * r.N) return; row.of++; if(r.real[k] >= s.units[k].lo && r.real[k] <= s.units[k].hi) row.in++; });
    out.push(row);
  }
  return out;
}
export function summary(rows){
  const ok = rows.filter(r => !r.skip), r1 = v => Math.round(v * 10) / 10, sum = f => ok.reduce((s, r) => s + f(r), 0), m = {};
  METHODS.forEach(k => { m[k] = {off: r1(sum(r => r[k].off) / ok.length), right: r1(100 * sum(r => +r[k].right) / ok.length)}; });
  return {n: ok.length, skipped: rows.length - ok.length, methods: m, cover: r1(100 * sum(r => r.in) / sum(r => r.of)), parties: sum(r => r.of),
    ls: ok.filter(r => r.kind === 'LS').sort((a, b) => a.year - b.year).map(r => ({id: r.id, y: r.label, prop: r1(r.prop.off), unif: r1(r.unif.off), core: r1(r.core.off)}))};
}
if(!isMainThread && workerData && workerData.backtest) test(pairs(FROM), SIG, workerData.i, workerData.of).then(r => parentPort.postMessage(r));
else if(process.argv[1] && path.resolve(process.argv[1]) === path.join(ROOT, 'build', 'backtest.mjs')){
  const of = 4, parts = await Promise.all(Array.from({length: of}, (_, i) => new Promise((ok, no) => { const w = new Worker(new URL(import.meta.url), {workerData: {backtest: true, i, of}}); w.on('message', ok); w.on('error', no); })));
  const s = Object.assign({v: 1, from: FROM, sig: SIG}, summary(parts.flat()));
  fs.writeFileSync(path.join(ROOT, 'source', 'ref', 'accuracy.json'), JSON.stringify(s) + '\n'); console.log(JSON.stringify(s, null, 1));
}
