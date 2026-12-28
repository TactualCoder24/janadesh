function prepare(raw){
  const P = raw.parties.length;
  const seats = raw.seats.map((s, i) => {
    const v = new Float64Array(P);
    const flat = s[4];
    for(let k=0;k<flat.length;k+=2) v[flat[k]] += flat[k+1];
    v[P-1] += s[5];
    let tot = 0; for(let k=0;k<P;k++) tot += v[k];
    if(!tot && flat.length){ v[flat[0]] = 1; tot = 1; }   // returned unopposed, no votes on record: a single token vote keeps the seat with its winner
    return {i, no:s[0], name:s[1], cat:s[2], r:s[3], v, tot, m:s[6]||1, m2:s[7]||null,
            key: raw.mapkeys ? raw.mapkeys[i] : (s[0] + (raw.mapoff||0))};
  });
  return {raw, P, seats, parties:raw.parties, regions:raw.regions||[], N: seats.reduce((a,s)=>a+s.m,0)};
}

function alliancesOf(){
  const a = Object.assign({}, E.raw.alliances, S.allyEdit);
  for(const k in a) if(!a[k]) delete a[k];
  return a;
}

// Partners in an alliance sometimes stand against each other in a seat (Trinamool and Congress in West Bengal in 2024). Their votes count for
// the alliance's share, but only the strongest of them can win the seat. For such seats this gives, per unit, the part of its vote that the
// strongest one has; null elsewhere. Parties the user has put into an alliance are taken to stand down for each other, and S.pool unites everyone.
function splitOf(s){
  if(S.mode !== 'alliance' || S.pool) return null;
  let out = null;
  U.forEach((g, u) => { if(!g.key.startsWith('A:') || g.members.length < 2) return;
    let own = 0, top = 0, moved = 0;
    g.members.forEach(k => { const c = E.parties[k]; if('A:' + E.raw.alliances[c] === g.key && S.allyEdit[c] == null){ own += s.v[k]; if(s.v[k] > top) top = s.v[k]; } else moved += s.v[k]; });
    if(own > top){ out = out || new Float64Array(U.length).fill(1); out[u] = (top + moved) / (own + moved); } });
  return out;
}
// seat shares as the voters saw them: the weaker partners' votes go to "Others"
function apart(s, x){
  if(!s.split) return x; const y = x.slice(), o = y.length - 1;
  for(let u = 0; u < o; u++) if(s.split[u] < 1){ const v = y[u] * (1 - s.split[u]); y[u] -= v; y[o] += v; }
  return y;
}
function buildUnits(){
  const P = E.P, codes = E.parties;
  const totAll = E.seats.reduce((a,s)=>a+s.tot,0);
  const pv = new Float64Array(P); E.seats.forEach(s => { for(let k=0;k<P;k++) pv[k]+=s.v[k]; });
  const pseats = new Float64Array(P);
  E.seats.forEach(s => { let b=-1,bi=-1; for(let k=0;k<P-1;k++) if(s.v[k]>b){b=s.v[k];bi=k;} if(bi>=0) pseats[bi]+=s.m; });
  const ally = S.mode === 'alliance' ? alliancesOf() : {};
  const groups = new Map();
  for(let k=0;k<P;k++){
    const c = codes[k];
    let key = c, name = pName(c);
    if(c !== 'OTH' && ally[c]){ key = 'A:'+ally[c]; name = allyName(ally[c]); }
    if(!groups.has(key)) groups.set(key, {key, name, members:[], vote:0, seats:0});
    const g = groups.get(key); g.members.push(k); g.vote += pv[k]; g.seats += pseats[k];
  }
  let list = [...groups.values()];
  list.forEach(g => g.members.sort((a,b)=>pv[b]-pv[a]));
  // small units fold into Others
  list.sort((a,b)=>b.vote-a.vote);
  const keep = [], oth = {key:'OTH', name:t('others'), members:[], vote:0, seats:0};
  list.forEach(g => {
    if(g.key === 'OTH'){ oth.members.push(...g.members); oth.vote += g.vote; oth.seats += g.seats; return; }
    const share = g.vote/totAll;
    if(g.seats > 0 || (keep.length < 14 && share >= 0.004)) keep.push(g);
    else { oth.members.push(...g.members); oth.vote += g.vote; oth.seats += g.seats; }
  });
  labExtraUnits().forEach(g => keep.push(g));
  keep.push(oth);
  keep.forEach(g => {
    g.base = 100*g.vote/totAll;
    g.color = g.key === 'OTH' ? 'var(--muted)' : (g.key.startsWith('A:') ? allyColor(g.name, g.members.map(k=>codes[k])) : pColor(g.key));
    g.hex = g.key === 'OTH' ? '#9aa0aa' : (g.key.startsWith('A:') ? allyColor(g.name, g.members.map(k=>codes[k])) : pColor(g.key));
    if(g.labKind) g.color = g.hex = labColor(g, keep);
  });
  U = keep;
  // unit index per party
  E.unitOf = new Int32Array(P);
  U.forEach((g,ui) => g.members.forEach(k => E.unitOf[k] = ui));
  // per-seat unit votes (alliance members merged, transfer applied to non-lead members)
  const tr = S.transfer/100;
  E.seats.forEach(s => {
    const u = new Float64Array(U.length);
    const lead = new Float64Array(U.length);
    U.forEach((g,ui) => { let mx=0,sum=0; g.members.forEach(k=>{ sum+=s.v[k]; if(s.v[k]>mx) mx=s.v[k]; }); lead[ui]=mx;
      u[ui] = g.key==='OTH' || !g.key.startsWith('A:') ? sum : mx + tr*(sum-mx); });
    let t=0; for(let k=0;k<u.length;k++) t+=u[k];
    s.u = u; s.ut = t || 1;
    s.full = u.map(x => x/(t||1));
    s.split = splitOf(s); s.base = apart(s, s.full);
  });
  // the real result (before any what-if from the lab): base seats and base winners always describe this
  E.hist = histShares();
  const bs = winners(E.seats.map(s=>s.base), null);
  labApply(bs.win);
  const totU = E.seats.reduce((a,s)=>a+s.ut,0);
  U.forEach((g,ui) => { g.base = 100*E.seats.reduce((a,s)=>a+s.u[ui],0)/totU; });
  U.forEach((g,ui)=> g.baseSeats = bs.counts[ui]);
  E.baseWin = bs.win;
  E.core = S.method === 'core' ? coreShares() : null;
}

// ---------- earlier elections, seat by seat ----------
async function loadPrev(raw){
  const list = (await bundle(entry().file)).slice().sort((a, b) => a.year - b.year || a.label.localeCompare(b.label)), i = list.findIndex(x => x.id === raw.id);
  return list.slice(Math.max(0, i - 3), Math.max(0, i)).reverse().map(p => ({raw: p, idx: new Map(p.seats.map((s, j) => [seatKey(p, s), j]))}));
}
function histShares(){
  const prev = E.prev || [], n = U.length, pc = E.parties;
  const keys = E.raw.seats.map(s => seatKey(E.raw, s));
  return E.seats.map((s, i) => prev.map(p => {
    const j = p.idx.get(keys[i]); if(j == null) return null;
    const ps = p.raw.seats[j], v = new Float64Array(n); let tot = 0;
    for(let k = 0; k < ps[4].length; k += 2){ const c = pc.indexOf(p.raw.parties[ps[4][k]]), ui = c >= 0 ? E.unitOf[c] : n - 1; v[ui] += ps[4][k + 1]; tot += ps[4][k + 1]; }
    v[n - 1] += ps[5] || 0; tot += ps[5] || 0;
    if(!(tot > 0)) return null;
    for(let k = 0; k < n; k++) v[k] /= tot;
    return v;
  }));
}
const MOM_W = [0.5, 0.25, 0.15, 0.10];
// core vote of a party in a seat: its floor over the last elections (a share of it, so a core is never the whole vote)
function coreShares(){
  const H = E.hist || [], n = U.length;
  return E.seats.map((s, i) => { const c = new Float64Array(n), hs = (H[i] || []).filter(Boolean);
    for(let u = 0; u < n; u++){ let m = s.full[u]; hs.forEach(h => { if(h[u] < m) m = h[u]; }); c[u] = (hs.length ? 0.85 : 0.5) * m; }
    return c; });
}

// ---------- what-if lab: reshapes each seat's vote shares before any swing (new party, split, turnout, sitting-member penalty) ----------
const hash01 = x => { const v = Math.sin(x * 12.9898 + 78.233) * 43758.5453; return v - Math.floor(v); };
function labTurnoutOn(L){ return !!(L && L.to && (Object.values(L.to.p || {}).some(v => v) || Object.values(L.to.r || {}).some(v => v))); }
function labActive(){ const L = S.lab; return !!(L && ((L.np && L.np.on) || (L.sp && L.sp.on) || (L.pen && L.pen.on) || (L.mom && L.mom.on) || labTurnoutOn(L))); }
function labExtraUnits(){
  const L = S.lab, out = []; if(!L) return out;
  if(L.sp && L.sp.on && L.sp.key) out.push({key:'SPLIT:' + L.sp.key, name:L.sp.name || (t('labFaction')), members:[], vote:0, seats:0, labKind:'split', parent:L.sp.key});
  if(L.np && L.np.on) out.push({key:'NEW:party', name:L.np.name || t('labNewName'), members:[], vote:0, seats:0, labKind:'new', hexOwn:L.np.color || '#00A6A6'});
  return out;
}
function mixHex(a, b, f){ const pa = a.replace('#',''), pb = b.replace('#',''); const r = i => Math.round(parseInt(pa.substr(i,2),16)*(1-f) + parseInt(pb.substr(i,2),16)*f).toString(16).padStart(2,'0'); return '#' + r(0) + r(2) + r(4); }
function labColor(g, list){
  if(g.labKind === 'new') return g.hexOwn;
  const par = list.find(x => x.key === g.parent); const ph = par && /^#[0-9a-f]{6}$/i.test(par.hex) ? par.hex : '#8A8F98';
  return (S.lab.sp && S.lab.sp.color) || mixHex(ph, '#8E5BD0', .55);
}
function labApply(origWin){
  const L = S.lab; if(!L || !labActive()) { S.labInfo = null; return; }
  const n = U.length, idx = k => U.findIndex(g => g.key === k), seats = E.seats, info = {};
  // 0. momentum baseline: a weighted average of the last elections instead of only the latest
  if(L.mom && L.mom.on && E.hist){
    seats.forEach((s, i) => { const hs = E.hist[i] || [], w = [MOM_W[0]], parts = [s.full]; hs.forEach((h, k) => { if(h){ w.push(MOM_W[k + 1]); parts.push(h); } });
      const ws = w.reduce((a, b) => a + b, 0), tot = s.u.reduce((a, b) => a + b, 0); if(parts.length < 2 || !(tot > 0)) return;
      for(let u = 0; u < n; u++){ let v = 0; parts.forEach((pt, k) => v += w[k] * pt[u]); s.u[u] = v / ws * tot; } });
    info.mom = true;
  }
  // 1. turnout: scale the votes of a party's voters everywhere, or of every voter in a state or district
  if(labTurnoutOn(L)){
    const fu = U.map(g => Math.max(0, 1 + ((L.to.p || {})[g.key] || 0) / 100));
    seats.forEach(s => { const rn = s.r >= 0 ? E.regions[s.r] : null, fr = Math.max(0, 1 + (((L.to.r || {})[rn]) || 0) / 100); for(let k = 0; k < n; k++) s.u[k] *= fu[k] * fr; });
  }
  // 2. split a party: a share of its voters goes to a new faction, a little differently in every seat
  if(L.sp && L.sp.on){
    const a = idx(L.sp.key), b = idx('SPLIT:' + L.sp.key);
    if(a >= 0 && b >= 0){ const f = Math.max(0, Math.min(1, (L.sp.share || 0) / 100)), v = (L.sp.spread || 0) / 100;
      seats.forEach(s => { const fi = Math.max(0, Math.min(1, f * (1 + v * (hash01(s.no * 31 + 7) - .5) * 2))), m = s.u[a] * fi; s.u[a] -= m; s.u[b] += m; }); }
  }
  // 3. a new party: it takes a fraction of each chosen party's voters (the weights say how much of whose), with local variation
  if(L.np && L.np.on){
    const nk = U.findIndex(g => g.labKind === 'new');
    if(nk >= 0){
      const w = new Float64Array(n), src = Object.entries(L.np.from || {}).filter(([, wt]) => wt > 0);
      if(src.length) src.forEach(([k, wt]) => { const j = idx(k); if(j >= 0 && j !== nk) w[j] = wt; }); else for(let k = 0; k < n; k++) if(k !== nk) w[k] = 1;
      const v = (L.np.spread == null ? 40 : L.np.spread) / 100, gi = seats.map(s => 1 + v * (hash01(s.no * 17 + 3) - .5) * 2);
      const totalV = seats.reduce((a, s) => a + s.u.reduce((x, y) => x + y, 0), 0), want = Math.max(0, Math.min(60, L.np.share || 0)) / 100 * totalV;
      const taken = lam => { let tot = 0; seats.forEach((s, i) => { for(let k = 0; k < n; k++) if(w[k]) tot += Math.min(1, lam * w[k] * gi[i]) * s.u[k]; }); return tot; };
      let lo = 0, hi = 1; while(taken(hi) < want && hi < 1e4) hi *= 2;
      for(let it = 0; it < 40; it++){ const mid = (lo + hi) / 2; if(taken(mid) < want) lo = mid; else hi = mid; }
      const lam = (lo + hi) / 2, gotV = taken(lam);
      seats.forEach((s, i) => { let got = 0; for(let k = 0; k < n; k++) if(w[k]){ const f = Math.min(1, lam * w[k] * gi[i]), m = s.u[k] * f; s.u[k] -= m; got += m; } s.u[nk] += got; });
      info.np = {asked: L.np.share || 0, got: 100 * gotV / totalV};
    }
  }
  // 4. sitting-member penalty: the party that holds a seat loses points there, not everywhere
  if(L.pen && L.pen.on && L.pen.pts > 0){
    seats.forEach((s, i) => { const w0 = origWin[i], tot = s.u.reduce((a, b) => a + b, 0); if(!(tot > 0) || s.u[w0] == null) return;
      const cut = Math.min(s.u[w0], L.pen.pts / 100 * tot), rest = tot - s.u[w0]; if(rest <= 0) return;
      s.u[w0] -= cut; for(let k = 0; k < n; k++) if(k !== w0) s.u[k] += cut * s.u[k] / rest; });
  }
  seats.forEach(s => { let t0 = 0; for(let k = 0; k < n; k++) t0 += s.u[k]; s.ut = t0 || 1; s.full = s.u.map(x => x / s.ut); s.base = apart(s, s.full); });
  S.labInfo = info;
}

// ---------- engine ----------
function winners(shares, overrides){
  const counts = new Float64Array(U.length), win = [], second = [];
  const othI = U.length-1;
  E.seats.forEach((s, i) => {
    const x = shares[i];
    let order = [...x.keys()].sort((a,b)=>x[b]-x[a]);
    // "Others" is a bundle of small parties; it can only win if it is genuinely a single party's lead
    if(order[0] === othI){
      const realTop = s.v.reduce((b,v,k)=> (k < E.P-1 && E.unitOf[k]===othI && v>b.v) ? {v,k} : b, {v:-1,k:-1});
      const topShare = realTop.v / s.tot;
      if(order.length > 1 && x[order[1]] > 0 && topShare < x[order[1]]) order = order.slice(1).concat(othI);
    }
    let w = order[0];
    if(overrides && overrides[s.no] != null){ const ui = U.findIndex(g=>g.key===overrides[s.no]); if(ui>=0) w = ui; }
    win[i] = w; second[i] = order[0] === w ? order[1] : order[0];
    counts[w] += 1;
    if(s.m > 1){
      // two-member seat: the winning party's second candidate takes the second seat if it out-polled every rival
      const r2 = order.find(k => k !== w);
      let w2 = r2;
      if(s.m2 && E.unitOf[s.m2[0]] === w){ const lv = s.v[s.m2[0]] || 1; if(x[w] * s.m2[1] / lv > x[r2]) w2 = w; }
      counts[w2] += s.m-1;
    }
  });
  return {counts, win, second};
}

function simulate(T){
  // T: target shares (percent) per unit; returns per-seat share arrays
  const n = U.length, method = S.method;
  const base = U.map(g=>g.base);
  const reg = S.regional, res = S.reserved;
  const regDelta = (r, ui) => { const o = reg[E.regions[r]]; return o && o[U[ui].key] ? o[U[ui].key]/100 : 0; };
  // core and swing voters: a swing first moves the swing pool, the core only moves with a wave
  const core = method === 'core' ? (E.core || (E.core = coreShares())) : null, wv = {none: 0, mild: .4, strong: 1}[S.wave || 'none'];
  let Cn = null, te = null, fc = null, fs = null;
  if(core){ Cn = new Float64Array(n); const tw = E.seats.reduce((a, s) => a + s.ut, 0); E.seats.forEach((s, i) => { for(let u = 0; u < n; u++) Cn[u] += core[i][u] * s.ut; }); for(let u = 0; u < n; u++) Cn[u] = 100 * Cn[u] / tw; te = T.slice(); fc = new Float64Array(n); fs = new Float64Array(n); }
  const coreFactors = () => { for(let u = 0; u < n; u++){ const B = base[u], C = Math.min(Cn[u], B), Sp = B - C, Tu = te[u];
      if(Tu >= B){ const den = Sp + wv * C; if(den > 1e-9){ const dl = (Tu - B) / den; fs[u] = 1 + dl; fc[u] = 1 + wv * dl; } else { fs[u] = fc[u] = B > 0 ? Tu / B : 1; } }
      else if(Tu >= C){ fc[u] = 1; fs[u] = Sp > 1e-9 ? (Tu - C) / Sp : 1; }
      else { fs[u] = 0; fc[u] = C > 0 ? Math.max(Tu / C, 1 - wv) : 1; } } };
  let f = T.map((t,ui) => base[ui] > 0 ? t/base[ui] : 0);      // proportional factors
  let d = T.map((t,ui) => (t-base[ui])/100);                    // uniform shifts
  let out;
  for(let pass=0; pass<5; pass++){
    if(core) coreFactors();
    out = E.seats.map((s, i) => {
      const x = new Float64Array(n);
      let sum = 0;
      for(let ui=0; ui<n; ui++){
        const b = s.full[ui];
        let y;
        if(method === 'prop') y = b * f[ui];
        else if(core){ const c0 = core[i][ui]; y = c0 * fc[ui] + (b - c0) * fs[ui]; }
        else y = b > 0 ? Math.max(0.0005, b + d[ui]) : 0;
        if(b > 0 || y > 0){
          if(s.r >= 0) y += regDelta(s.r, ui);
          if(s.cat === 'SC' && res.SC[U[ui].key]) y += res.SC[U[ui].key]/100;
          if(s.cat === 'ST' && res.ST[U[ui].key]) y += res.ST[U[ui].key]/100;
        }
        if(b === 0 && T[ui] > 0 && base[ui] === 0) y = Math.max(y, T[ui]/100 * 0.8); // new party with no history: spread evenly
        y = Math.max(0, y); x[ui] = y; sum += y;
      }
      if(sum > 0) for(let ui=0; ui<n; ui++) x[ui] /= sum;
      return x;
    });
    if(!S.fixNational) break;
    // recalibrate so national totals match the targets
    const tot = E.seats.reduce((a,s)=>a+s.ut,0);
    const cur = new Float64Array(n);
    out.forEach((x,i)=>{ const w = E.seats[i].ut; for(let ui=0;ui<n;ui++) cur[ui]+=x[ui]*w; });
    let err = 0;
    for(let ui=0; ui<n; ui++){
      const c = 100*cur[ui]/tot, t = T[ui];
      err = Math.max(err, Math.abs(c-t));
      if(c > 0){ f[ui] *= t/c; d[ui] += (t-c)/100; if(te) te[ui] = Math.max(0, te[ui] * t / c); }
    }
    if(err < 0.02) break;
  }
  return out.map((x, i) => apart(E.seats[i], x));
}

function targets(){ return U.map(g => S.T[g.key] != null ? S.T[g.key] : g.base); }

function run(){
  S.realHit = null;
  const T = realisticClamp(targets());
  const shares = simulate(T);
  const w = winners(shares, S.overrides);
  RES = {T, shares, ...w};
  renderResult();
  undoNote(); cleanTouch();
}

// ---------- Monte Carlo ----------
// Everything a run needs as plain arrays, so the loop can live in a web worker. Only the parties present in a seat are listed for it.
function mcInput(){
  const n = U.length, m = E.seats.length, core = S.method === 'core' ? (E.core || (E.core = coreShares())) : null, base = U.map(g => g.base), T0 = realisticClamp(targets());
  const start = new Int32Array(m + 1), unit = [], b = [], add = [], c = [], sp = [];
  const Cn = new Float64Array(n), ut = new Float64Array(m), reg = new Int32Array(m), over = new Int32Array(m), mem = new Int32Array(m), othTop = new Float64Array(m), sec = new Int32Array(m), secR = new Float64Array(m);
  const delta = (o, k) => o && o[k] ? o[k] / 100 : 0;
  let tw = 0;
  E.seats.forEach((s, i) => {
    for(let u = 0; u < n; u++){
      const k = U[u].key, fresh = base[u] === 0 && T0[u] > 0, x = s.full[u];
      if(!(x > 0 || fresh)) continue;
      unit.push(u); b.push(x); sp.push(s.split ? s.split[u] : 1); c.push(core ? core[i][u] : 0); if(core) Cn[u] += core[i][u] * s.ut;
      add.push(x > 0 ? (s.r >= 0 ? delta(S.regional[E.regions[s.r]], k) : 0) + (s.cat === 'SC' ? delta(S.reserved.SC, k) : s.cat === 'ST' ? delta(S.reserved.ST, k) : 0) : 0);
    }
    start[i + 1] = unit.length; ut[i] = s.ut; tw += s.ut; reg[i] = Math.max(0, s.r); mem[i] = s.m;
    over[i] = S.overrides[s.no] != null ? U.findIndex(g => g.key === S.overrides[s.no]) : -1;
    { let top = -1; for(let k = 0; k < E.P - 1; k++) if(E.unitOf[k] === n - 1 && s.v[k] > top) top = s.v[k]; othTop[i] = top / s.tot; }   // "Others" may only win a seat that one of its parties would lead alone
    sec[i] = s.m2 ? E.unitOf[s.m2[0]] : -1; secR[i] = s.m2 ? s.m2[1] / (s.v[s.m2[0]] || 1) : 0;
  });
  if(core) for(let u = 0; u < n; u++) Cn[u] = 100 * Cn[u] / tw;
  return {n, m, N: E.N, R: Math.max(1, E.regions.length), method: S.method, wv: {none: 0, mild: .4, strong: 1}[S.wave || 'none'], base, T0, Cn, tw, start, unit: Int32Array.from(unit), b: Float64Array.from(b), c: Float64Array.from(c), add: Float64Array.from(add), sp: Float64Array.from(sp),
    ut, reg, over, mem, othTop, sec, secR, sig: Object.assign({}, S.mcSig)};
}
// Self-contained on purpose: the worker gets this function as text. The same swing as simulate() + winners(), with one national error per run,
// one per region and one per seat. The errors stay fixed while the shares are rescaled to the run's national totals.
function mcKernel(D, rand, progress){
  const {n, m, start, unit, b, c, add, ut, base, Cn, wv, sig} = D, runs = sig.n, L = unit.length, maj = Math.floor(D.N / 2) + 1, core = D.method === 'core', prop = D.method === 'prop';
  let spare = null;
  const gauss = () => { if(spare !== null){ const v = spare; spare = null; return v; } let u = 0; while(!u) u = rand(); const r = Math.sqrt(-2 * Math.log(u)), a = 2 * Math.PI * rand(); spare = r * Math.sin(a); return r * Math.cos(a); };
  const counts = Array.from({length: n}, () => new Int32Array(runs)), seatWins = new Float64Array(m * n), majHits = new Float64Array(n), largest = new Float64Array(n); let hung = 0;
  const eps = new Float64Array(L), x = new Float64Array(L), rn = new Float64Array(D.R * n), T = new Float64Array(n), f = new Float64Array(n), d = new Float64Array(n), te = new Float64Array(n), fc = new Float64Array(n), fs = new Float64Array(n), cur = new Float64Array(n), cnt = new Int32Array(n);
  for(let it = 0; it < runs; it++){
    let st = 0; for(let u = 0; u < n; u++){ T[u] = Math.max(0, D.T0[u] + gauss() * sig.nat * Math.sqrt(Math.max(D.T0[u], .5) / 25) * (D.T0[u] > 0 ? 1 : 0)); st += T[u]; }
    for(let u = 0; u < n; u++){ T[u] *= 100 / st; te[u] = T[u]; f[u] = base[u] > 0 ? T[u] / base[u] : 0; d[u] = (T[u] - base[u]) / 100; }
    for(let k = 0; k < rn.length; k++) rn[k] = gauss() * sig.reg / 100;
    for(let i = 0; i < m; i++) for(let j = start[i]; j < start[i + 1]; j++) eps[j] = rn[D.reg[i] * n + unit[j]] + gauss() * sig.seat / 100;
    for(let pass = 0; pass < 5; pass++){
      if(core) for(let u = 0; u < n; u++){ const B = base[u], C = Math.min(Cn[u], B), Sp = B - C, Tu = te[u];
        if(Tu >= B){ const den = Sp + wv * C; if(den > 1e-9){ const dl = (Tu - B) / den; fs[u] = 1 + dl; fc[u] = 1 + wv * dl; } else fs[u] = fc[u] = B > 0 ? Tu / B : 1; }
        else if(Tu >= C){ fc[u] = 1; fs[u] = Sp > 1e-9 ? (Tu - C) / Sp : 1; }
        else { fs[u] = 0; fc[u] = C > 0 ? Math.max(Tu / C, 1 - wv) : 1; } }
      cur.fill(0);
      for(let i = 0; i < m; i++){
        let sum = 0; const a = start[i], z = start[i + 1];
        for(let j = a; j < z; j++){
          const u = unit[j], bj = b[j]; let y = prop ? bj * f[u] : core ? c[j] * fc[u] + (bj - c[j]) * fs[u] : bj > 0 ? Math.max(.0005, bj + d[u]) : 0;
          y += add[j]; if(y > 0) y += eps[j] * Math.sqrt(Math.max(y, .01) * 4);
          if(bj === 0) y = Math.max(y, T[u] / 100 * .8);
          if(y < 0) y = 0; x[j] = y; sum += y;
        }
        if(sum > 0) for(let j = a; j < z; j++){ x[j] /= sum; cur[unit[j]] += x[j] * ut[i]; }
      }
      let err = 0;
      for(let u = 0; u < n; u++){ const s = 100 * cur[u] / D.tw; err = Math.max(err, Math.abs(s - T[u])); if(s > 0){ f[u] *= T[u] / s; d[u] += (T[u] - s) / 100; te[u] = Math.max(0, te[u] * T[u] / s); } }
      if(err < (sig.tol || .1)) break;
    }
    cnt.fill(0);
    for(let i = 0; i < m; i++){
      let p = -1, q = -1, r = -1; const a = start[i], z = start[i + 1];   // the three best placed
      let rest = 0; for(let j = a; j < z; j++) if(D.sp[j] < 1){ const v = x[j] * (1 - D.sp[j]); x[j] -= v; rest += v; } if(rest && unit[z - 1] === n - 1) x[z - 1] += rest;
      for(let j = a; j < z; j++){ if(p < 0 || x[j] > x[p]){ r = q; q = p; p = j; } else if(q < 0 || x[j] > x[q]){ r = q; q = j; } else if(r < 0 || x[j] > x[r]) r = j; }
      if(p < 0) continue;
      if(unit[p] === n - 1 && q >= 0 && x[q] > 0 && D.othTop[i] < x[q]){ p = q; q = r; }
      let w = unit[p]; if(D.over[i] >= 0) w = D.over[i];
      cnt[w]++; seatWins[i * n + w]++;
      if(D.mem[i] > 1){ let w2 = unit[p] === w ? (q >= 0 ? q : p) : p; const xr = x[w2]; w2 = unit[w2];
        if(D.sec[i] === w){ let xw = 0; for(let j = a; j < z; j++) if(unit[j] === w) xw = x[j]; if(xw * D.secR[i] > xr) w2 = w; }
        cnt[w2] += D.mem[i] - 1; }
    }
    let best = 0, any = false; for(let u = 0; u < n; u++){ counts[u][it] = cnt[u]; if(cnt[u] >= maj){ majHits[u]++; any = true; } if(cnt[u] > cnt[best]) best = u; }
    largest[best]++; if(!any) hung++;
    if(progress && it % 50 === 49) progress((it + 1) / runs);
  }
  return {counts, seatWins, majHits, largest, hung};
}
function mcSummary(D, r){
  const N = D.sig.n, n = D.n, q = (a, p) => a[Math.min(N - 1, Math.floor(p * N))];
  return {n: N, units: r.counts.map((c, k) => { const a = c.slice().sort(); return {key: U[k].key, lo: q(a, .05), med: q(a, .5), hi: q(a, .95), pMaj: r.majHits[k] / N, pLargest: r.largest[k] / N, all: Array.from(c)}; }),
    hung: r.hung / N, seatP: E.seats.map((s, i) => Array.from(r.seatWins.subarray(i * n, i * n + n), v => v / N))};
}
function mcWorker(D, progress){
  return new Promise((ok, no) => {
    const url = URL.createObjectURL(new Blob([`onmessage = e => postMessage({r: (${mcKernel})(e.data, Math.random, p => postMessage({p}))})`], {type: 'text/javascript'}));
    let w; const end = () => { if(w) w.terminate(); URL.revokeObjectURL(url); };
    try{ w = new Worker(url); }catch(e){ end(); no(e); return; }
    w.onmessage = e => { if(e.data.r){ end(); ok(e.data.r); } else if(progress) progress(e.data.p); };
    w.onerror = e => { end(); no(e); }; w.postMessage(D);
  });
}
// Resolves to false when the scenario was replaced by another one while the runs were going.
async function runMC(progress){
  const D = mcInput(), sig = JSON.stringify(sigOf()), e0 = E, u0 = U; let r;
  try{ r = await mcWorker(D, progress); }catch(e){ console.warn('odds: no worker, running on the page', e); r = mcKernel(D, Math.random); }
  if(E !== e0 || U !== u0) return false;
  S.mc = Object.assign(mcSummary(D, r), {sig}); return true;
}
function sigOf(){ return [S.eid, S.mode, S.method, targets().map(x=>+x.toFixed(2)), S.regional, S.reserved, S.overrides, S.transfer, S.allyEdit, S.wave || 'none', S.real && S.real.on ? S.real : null, S.fixNational, !!S.pool, labActive() ? S.lab : null, S.ahead, [S.mcSig.nat, S.mcSig.reg, S.mcSig.seat]]; }

// ---------- rendering ----------
