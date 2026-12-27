/* Helpers, the API, the pages and Present. */
/* ---------- helpers ---------- */
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const rs = n => (n < 0 ? '-' : '') + '₹' + Math.abs(n).toLocaleString('en-IN');
const wait = ms => new Promise(r => setTimeout(r, matchMedia('(prefers-reduced-motion:reduce)').matches ? 0 : ms));
const KW = 'SELECT|FROM|WHERE|AND|OR|NOT|IN|IS|NULL|AS|ON|JOIN|CROSS|LATERAL|GROUP BY|ORDER BY|HAVING|UNION ALL|UNION|WITH RECURSIVE|WITH|CYCLE|SET|USING|INSERT INTO|VALUES|UPDATE|DELETE|CREATE|TABLE|VIEW|INDEX|POLICY|FUNCTION|TRIGGER|CONSTRAINT|CHECK|PRIMARY KEY|FOREIGN KEY|REFERENCES|UNIQUE|DEFERRABLE|INITIALLY DEFERRED|FOR EACH ROW|FOR UPDATE|FOR SELECT|BEGIN|COMMIT|ROLLBACK|ISOLATION LEVEL|SERIALIZABLE|OVER|PARTITION BY|LANGUAGE|COALESCE|RETURNING|RANGE|PRECEDING|INTERVAL|LEAST|LAG|SUM|COUNT|MIN|DISTINCT|EXECUTE|FORMAT|RETURN QUERY|RETURNS|EXPLAIN|ANALYZE|BUFFERS|DO NOTHING|CONFLICT|LIMIT|EXISTS|AFTER|ALTER|ENABLE|ROW LEVEL SECURITY|TO|DESC';
const paint = sql => esc(sql).replace(new RegExp(`('(?:[^'\\n]|'')*')|(--[^\\n]*)|\\b(${KW})\\b`, 'g'), (m, q, c, k) => q || (c ? `<i>${c}</i>` : `<b>${k}</b>`));
const level = n => n >= 60 ? 'HIGH' : n >= 35 ? 'MEDIUM' : 'LOW';
const table = (cols, rows, num = []) => `<div class="scroll"><table><thead><tr>${cols.map((c, i) => `<th${num.includes(i) ? ' class="num"' : ''}>${c}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr>${r.map((c, i) => `<td${num.includes(i) ? ' class="num"' : ''}>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;

/* ---------- api: every answer comes from the database and carries the statement that ran and its time ---------- */
const call = async (method, path, body) => {
  let r;
  try { r = await fetch('/api' + path, {method, headers: {'X-User': $('#who').value, ...(body ? {'Content-Type': 'application/json'} : {})}, body: body && JSON.stringify(body)}); }
  catch { throw {error: 'The FraudTrace server is not running.', fix: 'venv\\Scripts\\python scripts\\start.py', off: 'server'}; }
  const d = await r.json().catch(() => ({error: 'The server sent an answer that this page cannot read.'}));
  if (!r.ok) throw d;
  return d;
};
const get = p => call('GET', p), post = (p, b) => call('POST', p, b);
const api = {
  status: () => get('/status'), schema: () => get('/schema'), results: () => get('/results'),
  theft: () => get('/theft'), newTheft: () => post('/theft/new'), step: n => post('/theft/' + n),
  attempt: k => post('/lab/break/' + k), balances: () => get('/lab/transfer'), transfer: crash => post('/lab/transfer', {crash}),
  race: m => post('/lab/race/' + m), pay: (key, amount) => post('/lab/pay', {key, amount}),
  detect: n => get('/lab/detect/' + n), trace: (round, rule) => get(`/lab/trace/${round}?time_rule=${rule}`),
  rules: () => get('/lab/rules'), rule: code => post('/lab/rule', {code}), index: s => post('/lab/index/' + s),
  cases: () => get('/cases'), audit: () => get('/audit'), verify: () => get('/audit/verify'), tamper: () => post('/lab/tamper'), untamper: () => post('/lab/untamper'),
  events: () => get('/lab/events'), sharedDevices: () => get('/lab/shared-devices')
};
/* Runs an action. If a database is off, the page says so in plain words and shows the command that starts it. */
const problem = e => { if (!e?.error) { console.error(e); e = {error: 'The page hit a problem. Reload it.'}; } const o = $('#off'); o.hidden = false; o.innerHTML = `<strong>${esc(e.error)}</strong> ${e.fix ? `Open Docker Desktop, then run this in the project folder: <code>${esc(e.fix)}</code>`.replace(e.off === 'server' ? 'Open Docker Desktop, then run' : '\0', 'Run') : ''}`; };
const guard = async f => { try { await f(); } catch (e) { problem(e); } };
const health = async () => { try { const s = await api.status(); if (!s.mongodb) problem({error: 'MongoDB is off, so only the MongoDB stop is missing.', fix: 'docker compose up -d'}); else if (s.balance_errors) problem({error: 'A balance differs from its ledger. Look at v_balance_check.'}); else $('#off').hidden = true; } catch (e) { problem(e); } };

/* ---------- home ---------- */
const STORY = [['The bank', 100, 0], ['Payment posts', 330, 1], ['Alert fires', 575, 3], ['Money is traced', 820, 4], ['Money is held', 1040, 5]];
const MAP_LINES = {purple: ['M52 62H72L100 90V372', 40], green: ['M282 62H302L330 90V432', 270], yellow: ['M527 62H547L575 90V378L609 412H786L820 378V176', 515], pink: ['M992 62H1012L1040 90V432', 980]};
const AT = {'er-model': [100, 134], 'normal-forms': [100, 206], constraints: [100, 372], 'acid-ledger': [330, 176], concurrency: [330, 368], 'safe-retries': [330, 432], 'detection-rules': [575, 176], 'dynamic-sql': [640, 412, 1], indexes: [756, 412, 1], 'recursive-trace': [820, 176], 'row-security': [1040, 176], 'audit-chain': [1040, 368], 'mongodb-events': [1040, 432]};
function home(el) {
  const colour = {purple: '#7a2a8f', green: '#00803c', yellow: '#f6b500', pink: '#cf2366'};
  el.innerHTML = `<div class="hero"><h1>Follow the stolen money</h1><div><p>₹2,00,000 leaves Ravi’s account and passes through five mule accounts in under an hour. The red line is the theft. The other lines are the database ideas that catch it.</p>
    <div class="row"><button class="go" id="startTheft">Start the theft</button><button id="practise">Practise with notes</button></div></div></div>
  <svg class="map wide" viewBox="0 40 1240 432" role="group" aria-label="Map of the theft and the 13 database stops">
    ${Object.entries(MAP_LINES).map(([k, [d]]) => `<path class="ln" d="${d}" stroke="${colour[k]}" stroke-width="13"/>`).join('')}
    <path class="ln" d="M24 290H1210" stroke="#d6001c" stroke-width="20"/>
    ${Object.entries(MAP_LINES).map(([k, [, x]]) => { const w = LINES[k].length * 9.4 + 26; return `<rect x="${x - 26}" y="46" width="${w}" height="32" rx="4" fill="${colour[k]}"/><text x="${x - 26 + w / 2}" y="68" text-anchor="middle" font-size="17" font-weight="700" fill="${k === 'yellow' ? '#000' : '#fff'}">${LINES[k]}</text>`; }).join('')}
    ${STOPS.map(s => { const [x, y, below] = AT[s.id]; return `<a href="#${s.id}"><rect x="${below ? x - 56 : x - 16}" y="${y - 18}" width="${below ? 112 : 196}" height="${below ? 66 : 42}" fill="transparent"/><circle cx="${x}" cy="${y}" r="10.5" fill="#fff" stroke="#000" stroke-width="4.5"/>
      <text class="n" x="${below ? x : x + 24}" y="${below ? y + 34 : y + 1}" ${below ? 'text-anchor="middle"' : ''}>${s.short || s.name}</text><text class="c" x="${below ? x : x + 24}" y="${below ? y + 52 : y + 19}" ${below ? 'text-anchor="middle"' : ''}>${s.cap}</text></a>`; }).join('')}
    ${STORY.map(([n, x]) => `<a href="#theft"><rect x="${x - 20}" y="250" width="214" height="62" fill="transparent"/><circle cx="${x}" cy="290" r="17" fill="#fff" stroke="#000" stroke-width="6.5"/><text class="story" x="${x + 28}" y="272">${n}</text></a>`).join('')}
  </svg>
  <div class="maplist"><section data-line="red"><a href="#theft">The theft<span>Post it, trace it, hold the money</span></a></section>${Object.entries(LINES).map(([k, n]) => `<section data-line="${k}"><h2>${n}</h2>${STOPS.filter(s => s.line === k).map(s => `<a href="#${s.id}">${s.name}<span>${s.cap}</span></a>`).join('')}</section>`).join('')}</div>
  <div class="ask"><h2>What the lab sheet asks for, and the stop that shows it</h2>${table(['The lab sheet asks for', 'Where to see it'], LAB_SHEET.map(([a, ids]) => [a, ids.map(i => `<a href="#${i}">${STOPS.find(s => s.id === i).name}</a>`).join(', ')]))}</div>`;
  $('#startTheft', el).onclick = () => location.hash = 'theft';
  $('#practise', el).onclick = () => present(0, true);
}

/* ---------- the theft ---------- */
let STATE = null, viewing = null, playing = null; // STATE is the last answer of /api/theft, viewing is the moment on the page
const loadTheft = async () => { STATE = await api.theft(); if (!STATE.run) STATE = await api.newTheft(); return STATE; };
/* Runs the missing steps in order. Posted payments are never undone. */
const playTo = n => playing = (playing || Promise.resolve()).catch(() => {}).then(async () => {
  await loadTheft();
  while (STATE.step < n) { try { STATE = await api.step(STATE.step + 1); } catch (e) { if (e.step === undefined) throw e; await loadTheft(); } }
});
async function theft(el) {
  await loadTheft(); if (!el.isConnected) return; if (viewing === null || viewing > STATE.step) viewing = STATE.step;
  document.body.dataset.line = 'red';
  el.innerHTML = `<div class="band"><div><h1>The theft</h1><p>Seven payments, one recursive query, one hold.</p></div><div class="row" id="steps"></div></div>
  <div class="stage"><div class="demo"><div id="mm"></div><div class="row"><button class="go" id="next"></button><span class="soft" id="run"></span></div><div id="lists"></div></div><aside>${asideHTML()}</aside></div>`;
  $('#steps', el).innerHTML = THEFT.map((x, i) => `<button data-i="${i}">${x.s}</button>`).join('');
  let live = {}, busy = false;
  const scores = k => { const r = {}; STATE.alerts.filter(a => a.step <= k).forEach(a => r[a.account] = Math.max(r[a.account] || 0, a.score)); return r; };
  const picture = k => ({text: {...labels(STATE.payments), e8: labels(STATE.refusals.map(x => ({from: 'M5', to: 'ATM', amount: x.amount}))).e8}, ages: STATE.ages, early: k >= 1 ? STATE.excluded[0] : null,
    posted: STATE.payments.filter(p => p.step <= k).map(p => p.edge), stolen: k >= 4 ? STATE.trail.map(x => edgeOf(x)?.id) : [], links: k >= 4 ? STATE.links : [], held: k >= 5 ? STATE.held : 0, blocked: k === 6 ? ['e8'] : null, risk: {...scores(k), ...live}});
  const draw = fresh => {
    const k = viewing, T = THEFT[k], risk = {...scores(k), ...live}, b = STATE.boards[k] || STATE;
    $('#next', el).textContent = T.b; $('#run', el).textContent = `Run ${STATE.run}, the theft was at ${STATE.times.start}`;
    $$('#steps button', el).forEach((x, i) => x.setAttribute('aria-pressed', i === k));
    const al = Object.entries(risk).sort((a, c) => a[0].localeCompare(c[0]));
    const pays = STATE.payments.filter(p => p.step <= k).map(p => [p.at, p.from, p.to, rs(p.amount), 'Posted']);
    if (k === 6) pays.push([STATE.times.atm, 'M5', 'ATM', picture(k).text.e8, '<strong>Refused</strong>']);
    $('#lists', el).innerHTML = `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:18px 36px"><div><h3>Payments</h3>${table(['Time', 'From', 'To', 'Amount', 'Result'], pays.reverse().slice(0, 5), [3])}${pays.length ? '' : '<p class="soft">None yet. Post the theft to begin.</p>'}</div><div><h3>Alerts</h3>${table(['Account', 'Score', 'Risk'], al.map(a => [a[0], a[1], `<span class="pill ${level(a[1])}">${level(a[1])}</span>`]), [1])}${al.length ? '' : '<p class="soft">None yet. A trigger adds them as payments post.</p>'}</div></div>`;
    note(T.say); board(b.sql, k === 4 ? TRACE_KEYS : k === 6 ? ['is on hold', 'v_from.balance - v_from.held_amount <'] : k === 5 ? 'held_amount = held_amount' : null, b.ms); $('#mm', el).innerHTML = moneyMap(picture(k));
    if (k === 4 && fresh) grow();
  };
  const grow = async () => { const st = picture(4); for (const h of [1, 2, 3]) { const mm = $('#mm', el); if (viewing !== 4 || !mm?.isConnected) return; const upTo = EDGES.filter(e => e.hop <= h).map(e => e.id); mm.innerHTML = moneyMap({...st, stolen: st.stolen.filter(x => upTo.includes(x)), fresh: EDGES.filter(e => e.hop === h).map(e => e.id), links: h === 3 ? st.links : []}); await wait(900); } };
  const go = async i => { if (busy) return; busy = true; try { if (i > STATE.step) await playTo(i); live = {}; viewing = i; if (el.isConnected) draw(true); } finally { busy = false; } };
  const again = async () => { if (busy) return; busy = true; try { STATE = await api.newTheft(); live = {}; viewing = 0; if (el.isConnected) draw(false); } finally { busy = false; } };
  $$('#steps button', el).forEach((b, i) => b.onclick = () => guard(() => go(i)));
  $('#next', el).onclick = () => guard(() => viewing === THEFT.length - 1 ? again() : go(viewing + 1));
  draw(false);
  return {step: go, alert: x => { if (busy && NODES[x.account]) { live[x.account] = x.score; draw(false); } }};
}
/* New alerts, pushed by PostgreSQL through NOTIFY and /api/stream */
let noticeTimer;
new EventSource('/api/stream').onmessage = m => {
  const x = JSON.parse(m.data), n = $('#notice'); if (x.account === 'Asha') return; // her alert belongs to the setup of a new run
  n.innerHTML = `<strong>${esc(x.account)}: score ${x.score}, ${x.severity}</strong>${esc(x.rule_name)}`; n.hidden = false;
  clearTimeout(noticeTimer); noticeTimer = setTimeout(() => n.hidden = true, 3500); actions.alert?.(x);
};

/* ---------- side panel: SQL board and notes ---------- */
const asideHTML = (s = {}) => `<div class="board"><h2>What the database runs <span id="ms"></span></h2><pre id="sql" tabindex="0" aria-label="SQL"></pre></div><div class="notes"><h2>Say this</h2><p class="say" id="say">${s.say || ''}</p>${s.q ? `<details><summary>If they ask: ${s.q}</summary><p>${s.a}</p></details>` : ''}</div>`;
/* key = text that marks the lines to point at while explaining. The third value is the time in ms, or where the text comes from */
const board = (sql, key, ms) => { const pre = $('#sql'); if (!pre) return; pre.innerHTML = paint(sql).split('\n').map(l => key && [].concat(key).some(k => l.replace(/<[^>]+>/g, '').includes(esc(k))) ? `<span class="key">${l}</span>` : l).join('\n');
  // show the marked lines: when they start low in the board, scroll them up
  const k = pre.querySelector('.key'), y = k ? k.getBoundingClientRect().top - pre.getBoundingClientRect().top + pre.scrollTop : 0; pre.scrollTop = y > pre.clientHeight * .6 ? y - pre.clientHeight * .3 : 0;
  $('#ms').textContent = typeof ms === 'number' ? ms + ' ms' : ms || ''; };
const note = t => { $('#say').textContent = t; };
function stopPage(el, s) {
  document.body.dataset.line = s.line;
  const mine = STOPS.filter(x => x.line === s.line), i = STOPS.indexOf(s), prev = STOPS[i - 1], next = STOPS[i + 1];
  el.innerHTML = `<div class="band"><div><h1>${s.name}</h1><p>${s.what}</p></div><nav class="strip" aria-label="Stops on the ${LINES[s.line]} line">${mine.map(x => `<a href="#${x.id}" title="${x.name}" aria-label="${x.name}" ${x === s ? 'aria-current="page"' : ''}></a>`).join('')}</nav></div>
  <div class="stage"><div class="demo" id="demo"></div><aside>${asideHTML(s)}</aside></div>
  <div class="stops">${prev ? `<a href="#${prev.id}">Back to ${prev.name}</a>` : '<a href="#map">Back to the map</a>'}${next ? `<a href="#${next.id}">Next: ${next.name}</a>` : '<a href="#results">Next: Results</a>'}</div>`;
  return DEMOS[s.id]($('#demo', el));
}

/* ---------- results: only what the scripts measured ---------- */
async function results(el) {
  document.body.dataset.line = 'red';
  const {results: R} = await api.results(); if (!el.isConnected) return;
  const E = R.evaluation, S = R.speed, pc = x => x === null || x === undefined ? '' : (x * 100).toFixed(1) + '%', cell = x => `${pc(x.recall_high)}<br><span class="soft">${pc(x.recall_medium)} medium or above<br>${x.innocent_high} innocent at high</span>`;
  const how = x => `<p class="soft">${esc(x.note)} Measured on ${esc(x.date)}, ${esc(x.cpu)}.</p>`;
  el.innerHTML = `<div class="band"><div><h1>Results</h1><p>Only numbers measured on this laptop appear here.</p></div></div><div class="demo">${E || S ? '' : '<div class="out"><strong>Nothing measured yet.</strong> Run scripts/evaluate.py and scripts/explain_study.py, then reload this page.</div>'}
  <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:28px 48px"><div><h2>How many mule accounts were caught</h2><p class="soft">The large number is the share that reached high.</p>${table(['Kind of ring', 'First rules', 'Improved rules'], E ? E.rings.map(r => [esc(r.name), cell(r.first), cell(r.improved)]) : ['Standard', 'Slow', 'Old accounts', 'Small withdrawals', 'No shared device', 'All together'].map(r => [r, '', '']), [1, 2])}${E ? how(E) : ''}</div><div><h2>Speed</h2>${table(['Query', 'No index', 'With index'], S ? S.queries.map(q => [esc(q.name), `${q.without.ms} ms<br><span class="soft">${q.without.blocks.toLocaleString('en-IN')} blocks</span>`, `${q.with.ms} ms<br><span class="soft">${q.with.blocks.toLocaleString('en-IN')} blocks</span>`]) : ['Trace a theft', 'Check one payment'].map(r => [r, '', '']), [1, 2])}${S ? how(S) : ''}</div></div></div>`;
}

/* ---------- present mode: the page changes, runs its demo and shows what to say ---------- */
const store = (k, v) => { try { if (v === undefined) return sessionStorage[k] ?? localStorage[k]; if (k === 'step') sessionStorage[k] = v; else localStorage[k] = v; } catch { /* storage is off: Present still works */ } };
let step = -1, actions = {}, withNotes = store('notes') === 'yes', pending = null, tampered = false;
function present(i, notes = withNotes) {
  withNotes = notes; step = i; store('notes', notes ? 'yes' : 'no'); store('step', i);
  const on = i >= 0; $('#present').hidden = !on; document.body.classList.toggle('presenting', on); if (!on) return;
  const [page, act, say] = SHOW[i];
  $('#present ol').innerHTML = SHOW.map((_, j) => `<li class="${j <= i ? 'done' : ''}"></li>`).join('');
  $('#present p').innerHTML = `<strong>Stop ${i + 1} of ${SHOW.length}</strong>${notes ? `<br>${say}` : ''}`;
  $('#pBack').disabled = i === 0; $('#pNext').disabled = i === SHOW.length - 1;
  pending = act; if (location.hash.slice(1) === page || (page === 'map' && !location.hash)) route(); else location.hash = page;
}

/* ---------- router ---------- */
let visit = 0;
async function route() {
  const me = ++visit, id = location.hash.slice(1) || 'map', s = STOPS.find(x => x.id === id), act = pending; pending = null;
  const el = document.createElement('div'); // a fresh box for each visit, so an old demo can never draw into a new page
  delete document.body.dataset.line; actions = {}; $('#view').replaceChildren(el);
  $$('header nav a').forEach(a => a.hash.slice(1) === id ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current')); scrollTo(0, 0);
  try {
    if (tampered && id !== 'audit-chain') { tampered = false; await api.untamper(); } // never leave the audit log changed
    if (me !== visit) return;
    const got = (await (s ? stopPage(el, s) : id === 'theft' ? theft(el) : id === 'results' ? results(el) : home(el))) || {};
    if (me !== visit) return;
    actions = got; if (act) await act(actions);
  } catch (e) {
    if (me !== visit) return;
    problem(e); const box = $('.demo', el) || el; if (!box.childElementCount) box.innerHTML = `<div class="demo"><div class="out bad"><strong>${esc(e?.error || 'This page could not load.')}</strong> ${e?.fix ? `Start it with <code>${esc(e.fix)}</code> and reload this page.` : 'Reload the page.'}</div></div>`;
  }
}
addEventListener('hashchange', route);
$('#presentBtn').onclick = () => present(0, false); $('#pNext').onclick = () => present(Math.min(step + 1, SHOW.length - 1)); $('#pBack').onclick = () => present(Math.max(step - 1, 0)); $('#pEnd').onclick = () => present(-1);
$('#notesBtn').onclick = () => { const q = document.body.classList.toggle('quiet'); $('#notesBtn').textContent = q ? 'Show my notes' : 'Hide my notes'; $('#notesBtn').setAttribute('aria-pressed', q); };
$('#who').onchange = e => location.hash === '#row-security' && actions.show && guard(() => actions.show(e.target.value));
addEventListener('keydown', e => { if (step < 0 || /SELECT|INPUT/.test(e.target.tagName)) return; if (['ArrowRight', 'PageDown', 'ArrowLeft', 'PageUp'].includes(e.key)) { e.preventDefault(); $(/Right|Down/.test(e.key) ? '#pNext' : '#pBack').click(); } if (e.key === 'Escape') present(-1); });
health(); setInterval(health, 20000);
const resume = +(store('step') ?? -1); if (resume >= 0 && resume < SHOW.length) present(resume); else route();
