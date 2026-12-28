// Alliances as they stand today (source/ref/alliances-now.json). They apply when the next election is simulated and on the pages about today;
// past elections keep the alliances people voted on.
addI18n('en', {badgeAllyNow: 'Alliances as of {d}', allyNowOn: 'Use today\'s alliances ({d})'});
addI18n('hi', {badgeAllyNow: 'गठबंधन {d} के अनुसार', allyNowOn: 'आज के गठबंधन इस्तेमाल करें ({d})'});
let ALLYNOW = null;
async function allyToday(){ if(!ALLYNOW){ try{ ALLYNOW = await getJSON('ref/alliances-now.json'); }catch(e){ return {elections: {}}; } } return ALLYNOW; }   // not kept when it fails, so the next load tries again
const allyNowEntry = () => (S.next && ALLYNOW && ALLYNOW.elections[S.eid]) || null;
function todayAllies(){ const e = allyNowEntry(); return e ? Object.assign({}, e.ally) : {}; }
function allyNowOn(){ const e = allyNowEntry(); return !!e && Object.keys(e.ally).every(k => S.allyEdit[k] === e.ally[k]); }
function allyNowText(){ const e = allyNowEntry(); return e ? L2(e.en, e.hi) : ''; }
function allyNowDate(){ return new Date(ALLYNOW.asof + 'T00:00:00').toLocaleDateString(LANG === 'hi' ? 'hi-IN' : 'en-IN', {day: 'numeric', month: 'long', year: 'numeric'}); }
function allyNowBox(){ return allyNowEntry() ? `<label class="row"><input type="checkbox" id="allyNow" ${allyNowOn() ? 'checked' : ''}> <b>${esc(t('allyNowOn', {d: allyNowDate()}))}</b></label><p class="hint" style="margin:0">${esc(allyNowText())}</p>` : ''; }
// alliances of an election with today's changes
async function alliesTodayOf(raw){ const n = (await allyToday()).elections[raw.id], a = Object.assign({}, raw.alliances, n && n.ally); for(const k in a) if(!a[k]) delete a[k]; return a; }
