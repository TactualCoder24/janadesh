import test from 'node:test';
import assert from 'node:assert/strict';
import {INDEX, bundle, makeEngine, seeded, pairs, json} from '../build/engine-node.mjs';
import {test as replayAll, summary, SIG} from '../build/backtest.mjs';
const X = makeEngine(), plain = v => JSON.parse(JSON.stringify(v));

test('with no swing, every election gives back its real winners', async () => {
  for(const e of INDEX.elections){
    await X.open(e.id); const w = X.winners(X.simulate(X.targets()), {}), raw = bundle(e.file).find(x => x.id === e.id);
    raw.seats.forEach((s, i) => { if(!s[4].length) return; const p = raw.parties[s[4][0]], u = X.U[w.win[i]];
      const tie = s[4].length > 3 && s[4][1] === s[4][3], small = X.U.at(-1).members.length > 1 && u.key === 'OTH';
      if(p !== 'OTH' && !tie && !small) assert.ok(u.members.some(k => raw.parties[k] === p), `${e.id} ${s[1]}: ${u.key} instead of ${p}`); });
  }
});
test('alliance view starts from the real result, also where partners stood against each other', async () => {
  const seats = () => Object.fromEntries(X.U.map(g => [g.key, g.baseSeats]));
  await X.open('ls-2024', {mode: 'alliance'}); assert.equal(seats()['A:NDA'], 293); assert.equal(seats()['A:INDIA'], 234); const share = X.U.find(g => g.key === 'A:INDIA').base;
  await X.open('ls-2024', {mode: 'alliance', pool: true}); assert.ok(seats()['A:INDIA'] > 234); assert.equal(X.U.find(g => g.key === 'A:INDIA').base, share);
  for(const e of INDEX.elections){ const raw = bundle(e.file).find(x => x.id === e.id); if(!Object.keys(raw.alliances || {}).length) continue;
    await X.open(e.id, {mode: 'alliance'}); const w = X.winners(X.simulate(X.targets()), {}).win;
    raw.seats.forEach((s, i) => { const p = raw.parties[s[4][0]], a = raw.alliances[p] ? 'A:' + raw.alliances[p] : p, u = X.U[w[i]].key; if(u !== 'OTH' && s[4][1] !== s[4][3]) assert.equal(u, a, `${e.id} ${s[1]}`); }); }
});
test('the fast odds engine agrees with the standard one when there is no error', async () => {
  for(const id of ['ls-2024', 'ls-1951', 'ae-uttar-pradesh-2022', 'ae-maharashtra-2024']) for(const method of ['prop', 'unif', 'core']) for(const wave of ['none', 'strong']) for(const mode of ['party', 'alliance']){
    await X.open(id, {mode, method, wave, mcSig: {nat: 0, reg: 0, seat: 0, n: 1, tol: .02}}); const b = X.targets();
    X.S.T = {[X.U[0].key]: b[0] - 4, [X.U[1].key]: b[1] + 4}; if(X.E.regions.length) X.S.regional = {[X.E.regions[0]]: {[X.U[0].key]: 6}}; X.S.reserved = {SC: {[X.U[1].key]: 3}, ST: {}}; X.S.overrides = {[X.E.seats[3].no]: X.U[1].key};
    const w = X.winners(X.simulate(X.targets()), X.S.overrides), r = X.mcKernel(X.mcInput(), seeded(1));
    assert.deepEqual(r.counts.map(c => c[0]), [...w.counts], `${id} ${method} ${wave} ${mode}`);
  }
});
test('odds go stale after any setting that changes the result', async () => {
  await X.open('ls-2024'); const base = JSON.stringify(X.sigOf());
  const changed = f => { const keep = Object.assign({}, X.S); f(X.S); const r = JSON.stringify(X.sigOf()) !== base; Object.assign(X.S, keep); return r; };
  assert.ok(changed(s => s.wave = 'strong')); assert.ok(changed(s => s.real = {on: true, months: 12})); assert.ok(changed(s => s.fixNational = false));
  assert.ok(changed(s => s.lab = {pen: {on: true, pts: 5}})); assert.ok(changed(s => s.mcSig = {nat: 1, reg: 1, seat: 1, n: 200})); assert.ok(changed(s => s.T = {BJP: 40}));
  assert.ok(!changed(() => {}));
});
test('odds respect realistic mode', async () => {
  await X.open('ls-2024'); X.setClamp(T => T.map(() => 1)); assert.ok(X.mcInput().T0.every(v => v === 1)); X.setClamp(null);
});
test('scenarios from links cannot carry markup, bad colours or odd types', () => {
  const evil = '"><img src=x onerror=alert(1)>';
  const s = plain(X.safeScenario({eid: 'ls-2024', mode: evil, method: evil, wave: evil, T: {BJP: '1', [evil]: 5, INC: 30}, transfer: evil, ahead: evil, swing: {a: evil, b: 7, pts: evil}, regional: {[evil]: {BJP: evil}},
    partyEdit: {BJP: {c: 'red' + evil, n: evil}, INC: {c: '#12ab9F'}}, allyEdit: {BJP: evil}, overrides: {1: evil}, lab: {np: {on: true, color: evil, share: evil, name: evil}, sp: {color: evil}, to: 5}, real: evil}));
  assert.ok(!/[<>]|\\"/.test(JSON.stringify(s)));
  assert.deepEqual([s.mode, s.method, s.wave, s.transfer, s.ahead], ['party', 'prop', 'none', 100, 0]);
  assert.equal(s.partyEdit.BJP.c, undefined); assert.equal(s.partyEdit.INC.c, '#12ab9F'); assert.equal(s.lab.np.color, '#00A6A6'); assert.equal(s.T.INC, 30); assert.equal(s.T.BJP, undefined);
  for(const bad of [null, 5, 'x', [], {}, {eid: 3}]) assert.equal(X.safeScenario(bad), null);
  assert.equal(({}).x, undefined); X.safeData(JSON.parse('{"__proto__":{"x":1}}')); assert.equal(({}).x, undefined);
});
test('a normal scenario survives the check unchanged', () => {
  const sc = {v: 1, eid: 'ls-2024', next: true, ahead: 1, mode: 'alliance', method: 'core', wave: 'mild', T: {'A:NDA': 44.5, 'A:INDIA': 40}, locks: {'A:NDA': true}, regional: {'Uttar Pradesh': {'A:NDA': 2}}, reserved: {SC: {'A:NDA': 1}, ST: {}},
    overrides: {12: 'A:NDA'}, allyEdit: {TDP: 'INDIA', JDU: ''}, transfer: 80, fixNational: false, pool: true, swing: {a: 'A:NDA', b: 'A:INDIA', pts: 3}, lab: null, real: {on: true, months: 24}, partyEdit: {BJP: {n: "People's & Co", c: '#ff0000'}}};
  assert.deepEqual(plain(X.safeScenario(sc)), sc);
});
test('accuracy on past elections has not slipped', async () => {
  const pub = json('source/ref/accuracy.json'), s = summary(await replayAll(pairs(pub.from), Object.assign({}, SIG, {n: 60}), 0, 3));   // a third of them, to stay quick
  assert.ok(s.n > 40); assert.ok(s.methods.prop.right >= 75, `largest party right ${s.methods.prop.right}%`); assert.ok(s.methods.prop.off <= 18, `seats off ${s.methods.prop.off}%`);
  assert.ok(s.cover >= 84 && s.cover <= 96, `90% range held ${s.cover}%`);
  assert.deepEqual(pub.sig, SIG);
});
