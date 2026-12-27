/* The money map and the 13 demos. Each demo draws into el, shows its SQL with board(), and returns actions for Present.
   Only positions are typed here. Every name, amount, score and hash comes from the API. */

/* ---------- money map, used by the theft page and the trace stop ---------- */
const EDGES = [
  {id: 'e1', from: 'Ravi', to: 'M1', hop: 1, d: 'M52 180H200', x: 126, y: 160}, {id: 'e2', from: 'M1', to: 'M2', hop: 2, d: 'M200 180L320 60H400', x: 272, y: 88, a: 'end'}, {id: 'e3', from: 'M1', to: 'M3', hop: 2, d: 'M200 180H400', x: 318, y: 166}, {id: 'e4', from: 'M1', to: 'M4', hop: 2, d: 'M200 180L320 300H400', x: 272, y: 284, a: 'end'},
  {id: 'e5', from: 'M2', to: 'M5', hop: 3, d: 'M400 60H570L690 180', x: 622, y: 88, a: 'start'}, {id: 'e6', from: 'M3', to: 'M5', hop: 3, d: 'M400 180H690', x: 604, y: 166}, {id: 'e7', from: 'M4', to: 'M5', hop: 3, d: 'M400 300H570L690 180', x: 622, y: 284, a: 'start'}, {id: 'e8', from: 'M5', to: 'ATM', hop: 4, d: 'M690 180H816', x: 756, y: 156}];
const NODES = {Ravi: [52, 180, 52, 222, 'middle', 'victim'], M1: [200, 180, 208, 224, 'end'], M2: [400, 60, 424, 32, 'start'], M3: [400, 180, 400, 224, 'middle'], M4: [400, 300, 424, 334, 'start'], M5: [690, 180, 658, 238, 'start'], ATM: [816, 180, 816, 222, 'middle', 'cash-out']};
const edgeOf = p => EDGES.find(e => e.from === p.from && e.to === p.to);
/* Payments on the same line become one label: ₹2,00,000 or 4 × ₹48,000 */
const labels = pays => { const by = {}; pays.forEach(p => { const e = edgeOf(p); if (e) (by[e.id] ||= []).push(p.amount); }); return Object.fromEntries(Object.entries(by).map(([k, a]) => [k, a.length === 1 ? rs(a[0]) : a.every(x => x === a[0]) ? `${a.length} × ${rs(a[0])}` : rs(a.reduce((x, y) => x + y))])); };
/* state: {text: label per edge, posted, stolen, fresh, blocked: edge ids, links: from the API, held: amount, risk: {M1: 85}, ages: {M1: 3}, early: earlier payment, wrong: blame it} */
function moneyMap(st) {
  const on = (l, id) => (l || []).includes(id), touched = new Set(['Ravi']);
  EDGES.forEach(e => on(st.stolen, e.id) && touched.add(e.to));
  const shares = (a, b) => (st.links || []).some(l => (l.account === a && l.linked === b) || (l.account === b && l.linked === a)), V = '#7a2a8f';
  const caption = n => n === 'M5' && st.held ? `${rs(st.held)} on hold` : st.risk?.[n] ? `risk ${st.risk[n]}, ${level(st.risk[n]).toLowerCase()}` : NODES[n][5] || (st.ages?.[n] === undefined ? '' : `${st.ages[n]} days old`);
  return `<div class="scroll"><svg class="map" style="padding:0;min-width:640px" viewBox="8 8 852 352" role="img" aria-label="Accounts as stops, payments as lines">
  ${st.early ? `<path class="ln" d="M400 180L460 120H478" stroke="${st.wrong ? '#d6001c' : '#8b949d'}" stroke-width="7" stroke-dasharray="${st.wrong ? '' : '2 13'}"/><circle cx="480" cy="120" r="9" fill="#fff" stroke="#6b747d" stroke-width="4"/><text class="c" x="496" y="116" font-weight="700">${esc(st.early.to)}</text><text class="c" x="496" y="135">${rs(st.early.amount)} at ${st.early.at}</text>` : ''}
  ${shares('M2', 'M4') ? `<path class="ln" d="M400 60C312 110 312 250 400 300" stroke="${V}" stroke-width="5" stroke-dasharray="1 11"/><text x="336" y="114" text-anchor="end" font-size="16" fill="${V}" font-weight="700">same</text><text x="332" y="132" text-anchor="end" font-size="16" fill="${V}" font-weight="700">device</text>` : ''}
  ${shares('M3', 'M6') ? `<path class="ln" d="M400 180L460 240H478" stroke="${V}" stroke-width="5" stroke-dasharray="1 11"/><circle cx="480" cy="240" r="9" fill="#fff" stroke="${V}" stroke-width="4"/><text x="496" y="237" font-size="16" font-weight="700" fill="${V}">M6</text><text x="496" y="255" font-size="16" fill="${V}">M3’s phone</text>` : ''}
  ${EDGES.map(e => { const red = on(st.stolen, e.id), no = on(st.blocked, e.id), up = on(st.posted, e.id);
    return red || up || no ? `<path class="ln${red && on(st.fresh, e.id) ? ' draw' : ''}" pathLength="100" d="${e.d}" stroke="${red ? '#d6001c' : no ? '#000' : '#59626b'}" stroke-width="${red ? 13 : 8}" ${no ? 'stroke-dasharray="1.5 6"' : ''}/>` : `<path class="ln" d="${e.d}" stroke="#e4e7ea" stroke-width="6"/>`; }).join('')}
  ${EDGES.map(e => on(st.stolen, e.id) || on(st.posted, e.id) || on(st.blocked, e.id) ? `<text x="${e.x}" y="${e.y}" text-anchor="${e.a || 'middle'}" font-size="17" font-weight="700" stroke="#fff" stroke-width="5" paint-order="stroke">${st.text[e.id] || ''}</text>` : '').join('')}
  ${st.blocked ? '<path d="M742 167L768 193M768 167L742 193" stroke="#d6001c" stroke-width="8" stroke-linecap="round"/><text x="755" y="216" text-anchor="middle" font-size="17" font-weight="700" fill="#d6001c">Refused</text>' : ''}
  ${Object.entries(NODES).map(([n, [x, y, tx, ty, an]]) => `<circle cx="${x}" cy="${y}" r="15" fill="${touched.has(n) && st.stolen?.length ? '#d6001c' : '#fff'}" stroke="#000" stroke-width="6"/><text x="${tx}" y="${ty}" text-anchor="${an}" font-size="21" font-weight="800">${n}</text><text class="c" x="${tx}" y="${ty + 20}" text-anchor="${an}">${caption(n)}</text>`).join('')}
  </svg></div>`;
}

const TRACE_KEYS = ['FROM trail t', 'n.from_account = t.to_account', 'n.created_at > t.created_at'];
const WAITING = '-- Nothing has run yet.\n-- Use a button, and the exact statement appears here.';

/* ---------- design ---------- */
const ER_AT = {phone: [0, 0], customer_phone: [0, 1], customer: [0, 2], account_device: [0, 4], device: [0, 5], account_ip: [0, 6], ip_address: [0, 7], account: [1, 3], ledger_entry: [2, 1], txn: [2, 3], idempotency_key: [2, 5], detection_rule: [3, 1], alert: [3, 3], case_account: [3, 5], audit_log: [4, 0], investigator: [4, 1], fraud_case: [4, 3], case_note: [4, 5], decision: [4, 6]};
async function erDemo(el) {
  const {tables: T} = await api.schema(), W = 178, H = 52, bw = 160, bh = 36;
  const known = Object.keys(T).filter(n => ER_AT[n]), pos = n => [ER_AT[n][0] * W + 2, ER_AT[n][1] * H + 4];
  const links = known.flatMap(n => [...new Set(T[n].columns.filter(c => c.fk && c.fk !== n).map(c => c.fk))].map(t => [n, t]));
  const path = ([a, b]) => { const [x1, y1] = pos(a), [x2, y2] = pos(b), c = v => v + bw / 2, m = v => v + bh / 2, same = ER_AT[a][0] === ER_AT[b][0] && Math.abs(ER_AT[a][1] - ER_AT[b][1]) > 2, row = ER_AT[a][1] === ER_AT[b][1] && Math.abs(ER_AT[a][0] - ER_AT[b][0]) > 1;
    return same ? `M${x1 + bw} ${m(y1)}C${x1 + bw + 26} ${m(y1)} ${x1 + bw + 26} ${m(y2)} ${x2 + bw} ${m(y2)}` : row ? `M${c(x1)} ${m(y1)}C${c(x1)} ${m(y1) + 58} ${c(x2)} ${m(y2) + 58} ${c(x2)} ${m(y2)}` : `M${c(x1)} ${m(y1)}L${c(x2)} ${m(y2)}`; };
  el.innerHTML = `<div class="row soft"><span>Pick a table.</span><span><svg width="26" height="16" style="vertical-align:-2px"><rect x="1.5" y="1.5" width="23" height="13" fill="none" stroke="#000" stroke-width="2"/></svg> entity</span><span><svg width="26" height="16" style="vertical-align:-2px"><rect x="1" y="1" width="24" height="14" fill="none" stroke="#000" stroke-width="1.5"/><rect x="4" y="4" width="18" height="8" fill="none" stroke="#000" stroke-width="1.5"/></svg> weak entity</span><span><svg width="26" height="16" style="vertical-align:-2px"><rect x="1.5" y="1.5" width="23" height="13" rx="6.5" fill="none" stroke="#000" stroke-width="2"/></svg> many-to-many table</span></div><div class="scroll"><svg id="er" style="display:block;width:100%;min-width:700px" viewBox="0 0 900 408"></svg></div><div id="fields"></div>`;
  const pick = (n, focus) => {
    const near = new Set(links.filter(l => l.includes(n)).flat());
    $('#er', el).innerHTML = links.map(l => { const hot = l.includes(n); return `<path d="${path(l)}" fill="none" stroke="${hot ? '#7a2a8f' : '#d5dade'}" stroke-width="${hot ? 5 : 2.5}"/>`; }).join('') + known.map(t => { const [x, y] = pos(t), me = t === n, nb = near.has(t), kind = T[t].kind;
      return `<g data-t="${t}" tabindex="0" role="button" aria-label="${t}" aria-pressed="${me}" style="cursor:pointer"><rect x="${x}" y="${y}" width="${bw}" height="${bh}" rx="${kind === 'link' ? 17 : 2}" fill="${me ? '#7a2a8f' : nb ? '#f4eaf7' : '#fff'}" stroke="${me || nb ? '#7a2a8f' : '#000'}" stroke-width="2.5"/>${kind === 'weak' ? `<rect x="${x + 4}" y="${y + 4}" width="${bw - 8}" height="${bh - 8}" fill="none" stroke="${me ? '#fff' : nb ? '#7a2a8f' : '#000'}" stroke-width="1.5"/>` : ''}<text x="${x + bw / 2}" y="${y + 24}" text-anchor="middle" font-size="17" font-weight="${me ? 700 : 600}" fill="${me ? '#fff' : '#000'}">${t}</text></g>`; }).join('');
    $$('#er g', el).forEach(g => { g.onclick = () => pick(g.dataset.t); g.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(g.dataset.t, true); } }; });
    if (focus) $(`#er g[data-t="${n}"]`, el).focus();
    const c = T[n].columns, key = c.filter(x => x.pk).map(x => x.column).join(', '), to = [...new Set(c.filter(x => x.fk).map(x => x.fk))];
    $('#fields', el).innerHTML = `<h3>${n}</h3><p style="font-size:18px">${c.map(x => x.pk ? `<u style="text-underline-offset:4px;text-decoration-thickness:2px"><strong>${x.column}</strong></u>` : x.column).join(', ')}</p><p class="soft">${esc(T[n].comment)}. ${key} decides every other column, so the table is in BCNF.${to.length ? ` It points to ${to.join(', ')}.` : ''}</p>`;
    board(T[n].create, null, 'db/01_tables.sql');
  };
  pick('account'); return {pick};
}
async function nfDemo(el) {
  const {tables: T, severity_view} = await api.schema(), real = [
    '-- This sheet has no key that decides every column,\n-- so our database never stores it.\n-- Pick 1NF, 2NF or 3NF to see the real tables.', T.customer_phone.create, `${T.fraud_case.create}\n\n${T.case_account.create}`, severity_view];
  const show = i => {
    const s = FORMS[i];
    el.innerHTML = `<div class="row">${FORMS.map((x, j) => `<button data-j="${j}" aria-pressed="${i === j}">${x.t}</button>`).join('')}<span class="soft">A worked example, not bank data</span></div><p style="font-size:19px">${s.n}</p><div style="display:flex;flex-wrap:wrap;gap:20px 40px">${s.k.map(([n, c, r]) => `<div style="flex:1 1 ${c.length > 3 ? '100%' : '200px'}"><h3>${n}</h3>${table(c, r)}</div>`).join('')}</div>${i ? '' : '<div class="row"><button id="fix">Correct M1’s holder in one row only</button></div><div class="out" id="res">Try it, and see what goes wrong when a fact is stored twice.</div>'}`;
    $$('button[data-j]', el).forEach(b => b.onclick = () => { show(+b.dataset.j); $(`button[data-j="${b.dataset.j}"]`, el).focus(); }); board(real[i], i === 3 ? 'severity(risk_score)' : null, i ? 'our real SQL' : '');
    if (!i) $('#fix', el).onclick = () => { $$('mark', el).forEach(m => m.replaceWith(...m.childNodes)); const td = $('tbody tr td:nth-child(3)', el); td.innerHTML = '<mark>Arjun Rao</mark>'; $('tbody tr:nth-child(3) td:nth-child(3)', el).innerHTML = '<mark>Arjun</mark>'; const r = $('#res', el); r.className = 'out bad'; r.innerHTML = '<strong>Update anomaly.</strong> M1 now has two different holders, and the sheet cannot tell which is right.'; };
  };
  show(0); return {show};
}
function breakDemo(el) {
  const TRY = {negative: ['Pay minus ₹500', 'CHECK (amount'], self: ['Pay yourself', 'CHECK (from'], ghost: ['Open an account for nobody', 'REFERENCES'], unbalanced: ['Debit ₹10,000, credit ₹9,000', ['COMMIT;', 'DEFERRABLE']], delete: ['Delete a posted payment', 'BEFORE UPDATE']};
  el.innerHTML = `<div class="scroll"><table><thead><tr><th>Try to</th><th></th><th>What PostgreSQL answers</th></tr></thead><tbody>${Object.entries(TRY).map(([k, [t]]) => `<tr><td style="width:32%"><strong>${t}</strong></td><td style="width:90px"><button data-k="${k}" aria-label="Try: ${t}">Try</button></td><td id="r-${k}" class="soft">Not tried yet</td></tr>`).join('')}</tbody></table></div>`;
  const run = async k => { const b = await api.attempt(k), r = $('#r-' + k, el); if (!el.isConnected) return; board(b.sql, TRY[k][1], b.ms); r.className = ''; r.innerHTML = b.refused ? `<strong style="color:var(--bad)">Refused.</strong> ${esc(b.message)}<br><span class="soft">Stopped by: ${b.stopped_by}</span>` : '<strong>It was allowed.</strong> A rule is missing.'; };
  $$('button', el).forEach(b => b.onclick = () => guard(() => run(b.dataset.k))); board(WAITING); return {run};
}

/* ---------- transactions ---------- */
async function acidDemo(el) {
  const STEPS = ['BEGIN', 'Lock both accounts', 'Insert the payment', 'Insert the debit', 'Insert the credit', 'Update both balances', 'COMMIT'], KEYS = ['BEGIN', 'FOR UPDATE', 'INSERT INTO txn', "'DEBIT'", "'CREDIT'", 'UPDATE account', 'COMMIT'];
  let busy = false, now = await api.balances();
  el.innerHTML = `<div class="row"><button class="go" id="ok">Send ₹5,000</button><button id="cut">Send ₹5,000 and cut the power</button></div><div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px" id="bals"></div><div class="out" id="res">Send a payment and watch its seven steps.</div><ol id="st" style="list-style:none;padding:0;font-size:19px;columns:2 260px"></ol>`;
  const bals = b => $('#bals', el).innerHTML = [['Demo account', b.payer], ['Demo shop', b.shop], ['Total money', b.payer + b.shop]].map(([n, v]) => `<div><p class="soft">${n}</p><p style="font-size:clamp(20px,2.6vw,34px);font-weight:800;line-height:1.1">${rs(v)}</p></div>`).join('');
  const steps = (n, cut) => $('#st', el).innerHTML = STEPS.map((t, i) => `<li style="padding:5px 0 5px 34px;position:relative;break-inside:avoid;color:${i < n ? '#000' : '#6b747d'};${cut && i < n ? 'text-decoration:line-through' : ''}"><span style="position:absolute;left:6px;top:10px;width:16px;height:16px;border-radius:50%;border:4px solid ${i < n ? cut ? 'var(--bad)' : 'var(--ok)' : '#cdd2d8'};background:#fff"></span>${t}</li>`).join('');
  const run = async crash => {
    if (busy) return; busy = true;
    try {
      const res = $('#res', el), r = await api.transfer(crash); if (!el.isConnected) return; res.className = 'out'; res.textContent = 'These steps ran, one at a time';
      for (let i = 1; i <= r.steps.length; i++) { if (!el.isConnected) return; steps(i); board(r.sql, KEYS[i - 1], r.ms); if (i === 6) bals(r.after); await wait(420); }
      if (!el.isConnected) return;
      if (crash) { steps(r.steps.length, true); board(r.sql, ['pg_terminate_backend', 'ROLLBACK'], r.ms); $('#sql').scrollTop = 1e6; res.className = 'out bad'; res.innerHTML = r.saved ? '<strong>Something was saved.</strong> That should not happen.' : `<strong>Power cut after the debit, so PostgreSQL rolled back.</strong> The debit is gone, both balances are unchanged and no money was lost. There were ${r.before.entries.toLocaleString('en-IN')} ledger lines before and ${r.after.entries.toLocaleString('en-IN')} after.`; } else { res.className = 'out good'; res.innerHTML = '<strong>Committed.</strong> One debit, one credit, and the total is the same as before.'; }
      bals(r.after);
    } finally { busy = false; }
  };
  $('#ok', el).onclick = () => guard(() => run(false)); $('#cut', el).onclick = () => guard(() => run(true)); bals(now); steps(0); board(now.sql, null, now.ms); return {run};
}
function raceDemo(el) {
  const NAMES = {none: 'No lock', lock: 'Row lock', ser: 'SERIALIZABLE'}, done = {}; let busy = false;
  el.innerHTML = `<div class="row">${Object.entries(NAMES).map(([k, n]) => `<button data-m="${k}"${k === 'lock' ? ' class="go"' : ''}>${n}</button>`).join('')}</div><div id="grid" style="display:grid;grid-template-columns:repeat(25,minmax(0,1fr));gap:4px" role="img" aria-label="100 withdrawal requests"></div><p class="soft" id="cap">Each square is one request for ₹100. The account holds ₹1,000, so only 10 can be right.</p><div id="res"></div>`;
  const cells = (n, ok, bad) => $('#grid', el).innerHTML = Array.from({length: 100}, (_, i) => `<span style="aspect-ratio:1;background:${i >= n ? '#fff' : i < ok ? bad && i >= 10 ? 'var(--bad)' : 'var(--ok)' : '#aab2ba'};border:2px solid ${i >= n ? '#cdd2d8' : 'transparent'}"></span>`).join('');
  const rows = () => $('#res', el).innerHTML = table(['', 'Allowed', 'Stored balance', 'Ledger balance', 'Money from nowhere'], Object.entries(NAMES).map(([k, n]) => { const r = done[k]; return r ? [`<strong>${n}</strong>${r.retries ? `<br><span class="soft">${r.retries} retries</span>` : ''}`, r.allowed, rs(r.stored), rs(r.ledger), r.created ? `<strong style="color:var(--bad)">${rs(r.created)}</strong>` : '₹0'] : [`<strong>${n}</strong>`, '', '', '', '']; }), [1, 2, 3, 4]);
  const run = async m => {
    if (busy) return; busy = true;
    try {
      cells(0); $('#cap', el).textContent = 'Sending 100 requests with 40 threads.';
      const r = await api.race(m); if (!el.isConnected) return; board(r.sql, {none: 'SET balance = ', lock: 'FOR UPDATE', ser: 'ISOLATION LEVEL'}[m], r.ms);
      $('#cap', el).textContent = 'Each square is one request for ₹100. The account holds ₹1,000, so only 10 can be right.';
      for (let n = 10; n <= 100; n += 10) { if (!el.isConnected) return; cells(n, r.allowed, m === 'none'); await wait(70); } done[m] = r; rows();
    } finally { busy = false; }
  };
  $$('button', el).forEach(b => b.onclick = () => guard(() => run(b.dataset.m))); cells(0); rows(); board(WAITING); return {run, both: async () => { await run('none'); await wait(500); if (el.isConnected) await run('lock'); }};
}
function retryDemo(el) {
  const key = 'pay-' + Math.random().toString(16).slice(2, 8), rows = []; let n = 0, posted = 0;
  el.innerHTML = `<div class="row"><button class="go" id="pay">Pay ₹2,500 to the demo shop</button><button id="diff">Same key, but ₹9,000</button></div><div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;max-width:460px"><div><p class="soft">Requests sent</p><p id="rq" style="font-size:44px;font-weight:800;line-height:1">0</p></div><div><p class="soft">Payments posted</p><p id="po" style="font-size:44px;font-weight:800;line-height:1">0</p></div></div><div id="log"></div>`;
  const draw = () => { $('#rq', el).textContent = n; $('#po', el).textContent = posted; $('#log', el).innerHTML = rows.length ? table(['Request', 'Key', 'Answer'], rows.slice(-6).reverse()) : '<p class="soft">Tap Pay a few times, as if the network were slow.</p>'; };
  const pay = async amount => { const me = ++n, r = await api.pay(key, amount); if (!el.isConnected) return; board(r.sql, ['ON CONFLICT', 'RETURN v_old.txn_id'], r.ms); if (r.isNew) posted++; rows.push([me, key, r.error ? `<strong style="color:var(--bad)">Refused.</strong> ${esc(r.error)}` : r.isNew ? `<strong>Payment ${r.txn} posted</strong>` : `Payment ${r.txn} again, nothing new posted`]); draw(); };
  $('#pay', el).onclick = () => guard(() => pay(2500)); $('#diff', el).onclick = () => guard(() => pay(9000)); draw(); board(WAITING); return {pay};
}

/* ---------- queries ---------- */
function detectDemo(el) {
  const WHY = {
    M1: a => `M1 opened ${a.age_days} days ago, received ${rs(a.received)} and sent ${pct(a)} percent of it on within ${a.minutes} minutes.`,
    M5: a => a.rows.length ? `M5 opened ${a.age_days} days ago and received ${rs(a.received)}.` : `M5 received ${rs(a.received)} and has not moved the money yet, so only one rule fires. The rules alone would miss it. The trace will not.`,
    Asha: a => `Asha received ${rs(a.received)} and sent ${pct(a)} percent on, but her account is ${Math.floor(a.age_days / 365)} years old and she has paid these people for months.`};
  const pct = a => +(a.rows.at(-1).running / a.received * 100).toFixed(1);
  el.innerHTML = `<div class="row">${Object.keys(WHY).map(k => `<button data-a="${k}">${k}</button>`).join('')}</div><div id="d"></div>`;
  const show = async k => {
    const a = await api.detect(k); if (!el.isConnected) return; $$('button[data-a]', el).forEach(b => b.setAttribute('aria-pressed', b.dataset.a === k));
    board(a.sql, ['SUM(amount)', 'RANGE interval'], a.ms);
    if (!a.ready) { $('#d', el).innerHTML = `<div class="out">The theft has not got that far yet. ${k} looks suspicious only after the money has been split and collected.</div><div class="row" style="margin-top:14px"><button class="go" id="far">Run the theft to step 3</button></div>`; $('#far', el).onclick = () => guard(async () => { await playTo(3); await show(k); }); return; }
    $('#d', el).innerHTML = `<p style="font-size:19px">${WHY[k](a)}</p>${a.rows.length ? `<div style="position:relative;margin:26px 0 8px"><span style="position:absolute;left:80%;top:-24px;bottom:0;border-left:3px solid #000;padding-left:8px;font-weight:700;font-size:15px">80% limit</span>${a.rows.map(x => { const p = x.running / a.received * 100; return `<div style="margin-bottom:10px"><div class="row" style="justify-content:space-between;font-size:16px;padding-right:21%"><span>${x.at} to ${esc(x.to)}</span><strong>${rs(x.amount)}</strong></div><div style="background:var(--zone);height:30px"><div style="width:${Math.min(100, p)}%;height:100%;background:${p >= 80 ? 'var(--bad)' : '#59626b'};color:#fff;font-weight:700;font-size:15px;line-height:32px;padding-left:10px;white-space:nowrap">${rs(x.running)} so far</div></div></div>`; }).join('')}</div>` : ''}
      <div style="display:grid;grid-template-columns:minmax(0,1fr) auto;gap:6px 30px;align-items:end">${table(['Rule that fired', 'Points'], a.rules.map(r => [esc(r.name), r.weight]), [1])}<div style="text-align:right"><p style="font-size:52px;font-weight:800;line-height:1">${a.score}</p><span class="pill ${a.severity}">${a.severity}</span></div></div>`;
  };
  $$('button', el).forEach(b => b.onclick = () => guard(() => show(b.dataset.a)));
  return show('M1').then(() => ({show: async k => { const a = await api.detect(k); if (!a.ready) await playTo(3); await show(k); }}));
}
async function traceDemo(el) {
  let round = 0, rule = true; const all = await api.trace(3, true), NAME = ['Start', 'Round 1', 'Round 2', 'Round 3'], text = labels(all.rows), early = all.excluded[0];
  el.innerHTML = `<div class="row"><button class="go" id="nx"></button><button id="tr" aria-pressed="true">Time rule on</button><button id="rs">Start again</button></div><div id="mm"></div><div id="rw"></div>`;
  const draw = async fresh => {
    const r = await api.trace(round, rule); if (!el.isConnected) return;
    board(r.sql, rule ? TRACE_KEYS.slice(1) : 'time rule removed', r.ms);
    const found = r.rows.filter(edgeOf), wrong = r.rows.filter(x => x.to === early.to), ids = [...new Set(found.map(x => edgeOf(x).id))];
    $('#nx', el).textContent = round < 3 ? `Run round ${round + 1}` : 'No new rows, so it stops'; $('#nx', el).disabled = round >= 3;
    $('#tr', el).setAttribute('aria-pressed', rule); $('#tr', el).textContent = rule ? 'Time rule on' : 'Time rule off';
    $('#mm', el).innerHTML = moneyMap({text, ages: all.ages, early, posted: EDGES.map(e => e.id), stolen: ids, fresh: fresh ? EDGES.filter(e => e.hop === round + 1).map(e => e.id) : [], wrong: wrong.length > 0});
    const lines = ids.map(id => { const e = EDGES.find(x => x.id === id), rows = found.filter(x => edgeOf(x).id === id); return [e.hop, [NAME[e.hop - 1], e.from, e.to, rs(rows.reduce((s, x) => s + x.stolen, 0))]]; }).concat(wrong.map(x => [x.hop, [NAME[x.hop - 1], x.from, `<strong style="color:var(--bad)">${esc(x.to)}, wrongly blamed</strong>`, rs(x.stolen)]]));
    $('#rw', el).innerHTML = table(['Found in', 'From', 'To', 'Stolen money'], lines.sort((a, b) => a[0] - b[0]).map(x => x[1]).reverse().slice(0, 5), [3]);
  };
  $('#nx', el).onclick = () => guard(() => { if (round < 3) round++; return draw(true); }); $('#rs', el).onclick = () => guard(() => { round = 0; return draw(true); }); $('#tr', el).onclick = () => guard(() => { rule = !rule; return draw(false); });
  await draw(false); return {};
}
async function ruleDemo(el) {
  const list = await api.rules();
  el.innerHTML = `<div class="row"><select id="rc" aria-label="Rule">${list.rules.map(r => `<option>${r.rule_code}</option>`).join('')}</select><button class="go" id="rn">Run this rule</button><button id="inj">Try an SQL injection</button></div><div class="out" id="res">Pick a rule and run it.</div><div><h3>Rows of detection_rule</h3>${table(['rule_code', 'weight', 'sql_definition'], list.rules.map(r => [r.rule_code, r.weight, `<span class="soft">${esc(r.sql_definition.replace(/\s+/g, ' ').slice(0, 62))}…</span>`]), [1])}</div>`;
  const run = async code => {
    const r = await api.rule(code), o = $('#res', el); if (!el.isConnected) return; board(r.sql, ['RETURN QUERY', 'USING p_accounts'], r.ms);
    if (r.error) { o.className = 'out bad'; o.innerHTML = `<strong>Refused: ${esc(r.error)}</strong><br>The typed text was only looked up as a code. It never ran, and the payments table is still there.`; return; }
    o.className = 'out good'; o.innerHTML = r.hits.length ? `<strong>${r.hits.length} account${r.hits.length > 1 ? 's' : ''}:</strong> ${r.hits.map(esc).join(', ')}` : `<strong>No accounts.</strong> ${code === 'STRUCTURING' ? 'Nobody in this theft has withdrawn ₹45,000 to ₹49,999 three times in a day.' : 'Nobody in this theft fits this rule yet.'}`;
  };
  $('#rn', el).onclick = () => guard(() => run($('#rc', el).value)); $('#inj', el).onclick = () => guard(() => run("X'; DROP TABLE txn; --"));
  board(list.sql, 'sql_definition', list.ms); return {run};
}
function indexDemo(el) {
  const N = 288; let busy = false;
  el.innerHTML = `<div class="row"><button id="no">Without the index</button><button class="go" id="yes">With the index</button></div><div id="tree"></div><div id="bl" style="display:grid;grid-template-columns:repeat(36,minmax(0,1fr));gap:3px" role="img" aria-label="Blocks of the payments table"></div><div class="out" id="res">The squares are the payments table on disk. Choose how to search it.</div>`;
  const cells = (read, hit) => $('#bl', el).innerHTML = Array.from({length: N}, (_, i) => `<span style="aspect-ratio:1;background:${hit.has(i) ? 'var(--bad)' : i < read ? '#f6b500' : '#e4e7ea'}"></span>`).join('');
  const tree = r => $('#tree', el).innerHTML = r ? `<svg viewBox="0 0 760 118" style="display:block;width:100%;max-width:760px" role="img" aria-label="Path through the index"><g stroke="#000" stroke-width="3" fill="none"><path d="M380 30L190 60M380 30V60M380 30L570 60" opacity=".25"/><path d="M380 30V60M380 82L470 100" stroke="#d6001c" stroke-width="6"/></g>${[[302, 4, 'root'], [112, 58, 'smaller accounts'], [302, 58, `account ${r.account_id}`], [492, 58, 'larger accounts']].map(([x, y, t], i) => `<rect x="${x}" y="${y}" width="156" height="26" fill="${i === 0 || i === 2 ? '#d6001c' : '#fff'}" stroke="#000" stroke-width="2.5"/><text x="${x + 78}" y="${y + 18}" text-anchor="middle" font-size="15" font-weight="700" fill="${i === 0 || i === 2 ? '#fff' : '#000'}">${t}</text>`).join('')}<text x="480" y="112" font-size="15" font-weight="700">leaf: its payments in time order</text></svg>` : '';
  const run = async on => {
    if (busy) return; busy = true;
    try {
      const r = await api.index(on ? 'on' : 'off'); if (!el.isConnected) return; tree(on ? r : null); board(r.sql, ['PostgreSQL chose', 'DROP INDEX', 'ROLLBACK'], r.ms);
      const share = Math.min(1, r.blocks_read / r.blocks_total), lit = Math.round(share * N), hit = new Set(r.hit_blocks.map(b => Math.min(N - 1, Math.floor(b / r.blocks_total * N))));
      for (let n = 0; n <= lit; n += 24) { if (!el.isConnected) return; if (r.index) break; cells(n, new Set([...hit].filter(h => h < n))); await wait(60); }
      cells(r.index ? 0 : lit, hit);
      const o = $('#res', el); o.className = 'out ' + (r.index ? 'good' : 'bad');
      o.innerHTML = `<strong>PostgreSQL chose: ${r.plan}${r.index ? ` using ${r.index}` : ''}.</strong> It read ${r.blocks_read} blocks${r.index ? ', counting the index,' : ''} and the table has ${r.blocks_total}. It found ${r.rows} payments in ${r.time_ms} ms. ${r.index ? 'Red squares hold those payments.' : 'Yellow squares were read for nothing.'}`;
    } finally { busy = false; }
  };
  $('#no', el).onclick = () => guard(() => run(false)); $('#yes', el).onclick = () => guard(() => run(true)); cells(0, new Set()); board(WAITING); return {run};
}

/* ---------- security and NoSQL ---------- */
function rowDemo(el) {
  const NAMES = {kavya: 'Inspector Kavya', rohan: 'Analyst Rohan', auditor: 'Auditor'}, STATUS = {OPEN: 'Open', UNDER_REVIEW: 'Under review', CLOSED: 'Closed'};
  el.innerHTML = `<div class="row">${Object.entries(NAMES).map(([k, n]) => `<button data-w="${k}">${n}</button>`).join('')}</div><p style="font:600 18px/1.5 var(--mono)">SELECT * FROM fraud_case;</p><div id="rows"></div><div class="out" id="res"></div>`;
  const show = async w => {
    $('#who').value = w; const r = await api.cases(), c = r.cases, hidden = r.total - c.length; if (!el.isConnected) return; $$('button', el).forEach(b => b.setAttribute('aria-pressed', b.dataset.w === w));
    $('#rows', el).innerHTML = c.length ? table(['Case', 'Investigator', 'Account', 'Priority', 'Status'], c.slice(-6).map(x => [x.id, esc(x.investigator), x.account, `<span class="pill ${x.priority}">${x.priority}</span>`, STATUS[x.status]])) + (c.length > 6 ? `<p class="soft">The latest 6 of these ${c.length} cases.</p>` : '') : '<p class="soft">No rows. Trace the money on the theft page to open Kavya’s first case.</p>';
    $('#res', el).innerHTML = w === 'auditor' ? `<strong>All ${r.total} cases.</strong> The auditor can read everything and change nothing.` : `<strong>${c.length} of ${r.total} cases.</strong> ${NAMES[w].split(' ')[1]} cannot even tell that the other ${hidden === 1 ? 'one exists' : `${hidden} exist`}.`;
    board(r.sql, 'USING (investigator_id', r.ms); };
  $$('button', el).forEach(b => b.onclick = () => guard(() => show(b.dataset.w))); return show($('#who').value).then(() => ({show}));
}
async function chainDemo(el) {
  let state = await api.audit(), broken;
  el.innerHTML = `<div class="row"><button class="go" id="vf">Verify the chain</button><button id="tm"></button></div><div class="scroll"><ol id="ch" style="list-style:none;padding:6px 0;display:flex;align-items:stretch;min-width:690px"></ol></div><p class="soft">In each entry, the first code is the previous entry’s hash and the second is its own.</p><div class="out" id="res">These are the last five entries of the log. Change one behind the system’s back, then verify.</div>`;
  const detail = x => { const p = x.payload, amount = p.amount ?? null; return [x.account, p.score !== undefined ? `score ${p.score}` : null, amount !== null ? rs(amount) : null, p.case_id || x.entity_type === 'fraud_case' ? `case ${p.case_id || x.entity_id}` : null, x.entity_type === 'run' ? `run ${x.entity_id}` : null].filter(Boolean).map(esc).join(', '); };
  const draw = () => {
    const E = state.entries, at = E.findIndex(x => x.log_id === broken), last = E.length - 1;
    $('#ch', el).innerHTML = E.map((x, i) => { const b = i === at, after = at >= 0 && i > at, d = detail(x); return `<li style="flex:1;display:flex;align-items:center"><div style="flex:1;align-self:stretch;border:3px solid ${b ? 'var(--bad)' : '#000'};background:${b ? '#fdeaec' : '#fff'};padding:8px 9px;font-size:16px;color:${after ? '#6b747d' : '#000'}"><span class="soft">Entry ${x.log_id}</span><br><strong>${esc(ACTIONS[x.action] || x.action)}</strong><br>${state.tampered && i === 2 ? `<mark>${d}</mark>` : d}<br><span class="soft" style="font:14px/1.6 var(--mono)">${(x.previous_hash || 'start').slice(0, 7)}<br>${x.entry_hash.slice(0, 7)}</span></div>${i < last ? `<span style="width:14px;height:10px;flex:none;background:${at >= 0 && i >= at ? 'repeating-linear-gradient(90deg,var(--bad) 0 4px,#fff 4px 8px)' : '#cf2366'}"></span>` : ''}</li>`; }).join('');
    $('#tm', el).textContent = `${state.tampered ? 'Put back' : 'Secretly change'} entry ${E[2].log_id}`;
  };
  const verify = async () => { const r = await api.verify(), o = $('#res', el); if (!el.isConnected) return; broken = r.first_broken; draw(); board(r.sql, ['LAG(entry_hash)', 'WHERE entry_hash'], r.ms); o.className = 'out ' + (broken ? 'bad' : 'good'); o.innerHTML = broken ? `<strong>Entry ${broken} was changed.</strong> Its contents no longer give the stored hash, so everything after it is in doubt too.` : '<strong>The chain is intact.</strong> Every stored hash matches its contents.'; };
  const tamper = async always => { // always = true: make sure it is changed, for Present
    if (always === true && state.tampered) return;
    const r = await (state.tampered ? api.untamper() : api.tamper()); state = await api.audit(); tampered = state.tampered; broken = null; if (!el.isConnected) return; draw(); board(r.sql, 'SET payload', r.ms);
    const o = $('#res', el), n = state.entries[2].log_id; o.className = 'out'; o.textContent = state.tampered ? `Entry ${n} now says ${r.field} 0. Nothing looks wrong yet. Verify the chain.` : `Entry ${n} is back to what it was.`; };
  tampered = state.tampered;
  $('#vf', el).onclick = () => guard(verify); $('#tm', el).onclick = () => guard(tamper); draw(); board(state.sql, null, state.ms); return {verify, tamper};
}
async function mongoDemo(el) {
  const {events, sql, ms} = await api.events();
  const show = v => {
    const keys = [...new Set(events.flatMap(Object.keys))], val = x => x === undefined ? '<span style="color:#6b747d">NULL</span>' : esc(typeof x === 'object' ? JSON.stringify(x) : x);
    el.innerHTML = `<div class="row"><button data-v="docs" aria-pressed="${v === 'docs'}">As documents</button><button data-v="table" aria-pressed="${v === 'table'}">As one SQL table</button><button class="go" id="sd">Find shared devices</button></div>${v === 'docs' ? `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,210px),1fr));gap:14px">${events.map(e => `<pre style="margin:0;padding:14px;background:var(--wash);font:15px/1.6 var(--mono);white-space:pre-wrap;overflow-wrap:anywhere">${esc(JSON.stringify(e, null, 2)).replace(/&quot;(\w+)&quot;:/g, '<strong>$1</strong>:')}</pre>`).join('')}</div>` : table(keys, events.map(e => keys.map(k => val(e[k]))))}<div class="out" id="res">${v === 'docs' ? 'Three events, three shapes. Each document has only the fields it needs.' : `<strong>${events.reduce((n, e) => n + keys.length - Object.keys(e).length, 0)} of ${keys.length * events.length} cells are empty,</strong> and every new event type would add more columns.`}</div>`;
    $$('button[data-v]', el).forEach(b => b.onclick = () => { show(b.dataset.v); $(`button[data-v="${b.dataset.v}"]`, el).focus(); }); $('#sd', el).onclick = () => guard(find);
  };
  const find = async () => { const r = await api.sharedDevices(), o = $('#res', el); if (!el.isConnected) return; board(r.sql, ['$group', 'accounts.1'], r.ms); o.className = 'out good'; o.innerHTML = r.devices.length ? r.devices.map(d => `<strong>Device ${esc(d.device)} was used by ${d.accounts.join(' and ')}.</strong> `).join('') + 'Two “different” people, one device. That is a lead for the investigator, not proof.' : '<strong>No shared device.</strong> Start a new theft while MongoDB is running.'; };
  show('docs'); board(sql, null, ms); return {show, find};
}
const DEMOS = {'er-model': erDemo, 'normal-forms': nfDemo, constraints: breakDemo, 'acid-ledger': acidDemo, concurrency: raceDemo, 'safe-retries': retryDemo, 'detection-rules': detectDemo, 'dynamic-sql': ruleDemo, indexes: indexDemo, 'recursive-trace': traceDemo, 'row-security': rowDemo, 'audit-chain': chainDemo, 'mongodb-events': mongoDemo};
