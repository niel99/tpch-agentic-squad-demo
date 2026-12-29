/* New requirements page: register a requirement, launch its owning squad, watch it work, approve or send back.
   Uses the helpers app.js passes in; every rule (ownership, approval, scope) is enforced by the server and dp.py. */
window.Requirements = function (ctx) {
  const { $, $$, esc, api, badge, squadBadge, S, main, resolveDoc, fmtTime, refreshSystem, SQUAD_HEX } = ctx;
  const R = S.req = { data: null, sel: null, log: [], next: 0, logFor: null, note: {}, key: '' };
  const EXAMPLE = {
    product: 'returns_impact', owner: 'finance', title: 'Returns impact on net revenue',
    question: 'How much net revenue do we lose to returned lines each month, and which supplier nations drive it?',
    consumers: 'CFO, revenue planning',
    acceptance: 'Returned net revenue adds up to core for all returned lines.\nReturn rate = returned net revenue / total net revenue, between 0 and 1.\nOne row per order month and supplier nation, no duplicates.',
  };
  const STAGE = { spec: 'Write spec', build: 'Build & test', validate: 'Validate', approve: 'You approve', promote: 'Promote & release' };
  const STATUS = { new: ['not started', 'neutral'], running: ['running', 'published'], awaiting_approval: ['needs your approval', 'deprecated'], validation_failed: ['validation failed', 'bad'],
    failed: ['stopped on a problem', 'bad'], stopped: ['stopped', 'neutral'], delivered: ['delivered', 'ok'], rejected: ['rejected', 'neutral'] };
  const statusOf = r => r.run && r.run.status === 'running' ? 'running' : r.state === 'delivered' ? 'delivered' : r.state === 'rejected' ? 'rejected' : (r.run && r.run.status) || 'new';
  const onPage = () => !!$('#req-list');
  const current = () => R.data && R.data.requirements.find(r => r.id === R.sel);

  const HOWTO = `
    <ol class="howto">
      <li><b>Register.</b> Press <i>Load example</i>, then <i>Register requirement</i>. Point out that it now has an ID and one owning squad.</li>
      <li><b>Show strict ownership.</b> Choose <code>order_backlog</code> under Product: the owner locks to finance and cannot be changed. For the hard version, run this in a terminal and show it refused:<br>
        <code>python3 data_products/dp.py --as ops build order_backlog 9.9.9</code></li>
      <li><b>Launch.</b> Press <i>Launch finance squad</i>. The analyst writes the spec, the engineer builds and tests, a second analyst checks the numbers.</li>
      <li><b>Keep talking.</b> Tour Agents, Lineage or Dashboards while they work. The menu shows when your approval is needed.</li>
      <li><b>Review and approve.</b> Read the spec and the validator's findings, then press <i>Approve</i>. Until then nothing is current and readers see no change.</li>
      <li><b>Show the result.</b> Open Product registry, Lineage and Releases: the new version and release are there.</li>
    </ol>
    <p class="small muted" style="margin:8px 0 0">If something goes wrong: <i>Stop</i> then <i>Resume</i>, or <i>Send back</i> with a note. To start clean, restart with <code>--agents --reset</code>. Full guide: <code>demo/README.md</code>.</p>`;

  function page(arg) {
    if (arg) R.sel = arg;
    main.innerHTML = `
      <div class="page-head"><div><h1>New requirements</h1>
        <p>A request becomes a record locked to <b>one owning squad</b>. Launch it and that squad's agents write the spec, build and validate. Nothing is promoted until you approve it.</p></div></div>
      <div id="req-mode"></div>
      <div class="grid g2">
        <div class="panel"><div class="spread"><h2>Register a requirement</h2><button id="req-example" type="button">Load example</button></div><form id="req-form" class="req-form"></form></div>
        <div class="panel" style="margin-top:0"><h2>How to demo this</h2>${HOWTO}</div>
      </div>
      <div class="panel" style="margin-top:16px;padding:0"><div id="req-list"><div class="empty"><span class="spinner"></span></div></div></div>
      <div id="req-detail" style="margin-top:16px"></div>`;
    R.key = ''; R.logFor = null;
    refresh().then(form);
  }

  function form() {
    const d = R.data, f = $('#req-form');
    if (!d || !f) return;
    f.innerHTML = `
      <label>Product<select name="existing"><option value="">New data product…</option>${d.products.map(p => `<option value="${esc(p.name)}">Change ${esc(p.name)}</option>`).join('')}</select></label>
      <div class="two"><label id="f-name">New product name<input type="text" name="product" maxlength="60" placeholder="lower_case_name"></label>
        <label>Owning squad<select name="owner"><option>finance</option><option>ops</option></select><span id="f-lock" class="small"></span></label></div>
      <label>Title<input type="text" name="title" maxlength="200" required></label>
      <label>Business question<textarea name="question" rows="3" maxlength="4000" required></textarea></label>
      <label>Who will use it<input type="text" name="consumers" maxlength="500"></label>
      <label>How we know it is right<textarea name="acceptance" rows="3" maxlength="4000" placeholder="One check per line"></textarea></label>
      <div id="req-err"></div>
      <div class="row"><button class="primary" type="submit" ${d.agents_enabled ? '' : 'disabled style="cursor:not-allowed"'}>Register requirement</button></div>`;
    const el = f.elements, all = ['finance', 'ops'];
    const lock = () => {
      const p = d.products.find(x => x.name === el.existing.value);
      $('#f-name').style.display = p ? 'none' : '';
      el.owner.innerHTML = (p ? [p.owner] : all).map(o => `<option>${esc(o)}</option>`).join('');
      el.owner.disabled = !!p;
      $('#f-lock').innerHTML = p ? `🔒 Locked: <b>${esc(p.owner)}</b> owns ${esc(p.name)}` : 'Fixed once registered. Names of ops products start with <code>ops_</code>.';
    };
    el.existing.onchange = lock; lock();
    $('#req-example').onclick = () => { el.existing.value = ''; lock(); Object.entries(EXAMPLE).forEach(([k, v]) => el[k].value = v); };
    f.onsubmit = async e => {
      e.preventDefault();
      $('#req-err').innerHTML = '';
      try {
        const rec = await api('/api/requirement', { product: el.existing.value || el.product.value, owner: el.owner.value, title: el.title.value, question: el.question.value, consumers: el.consumers.value, acceptance: el.acceptance.value });
        f.reset(); lock(); select(rec.id);
        await refresh();
        $('#req-detail').scrollIntoView({ behavior: 'smooth' });
      } catch (x) { $('#req-err').innerHTML = `<div class="err">${esc(x.message)}</div>`; }
    };
  }

  function select(id) {
    R.sel = id; R.key = '';
    history.replaceState(null, '', '#requirements/' + id);
  }

  // ---- polling: also runs on the other pages, so the menu can say that approval is needed
  let busy = null;
  function refresh() { return busy || (busy = poll().finally(() => busy = null)); }
  async function poll() {
    const d = await api('/api/requirements');
    const sig = x => x ? x.requirements.map(r => [r.id, r.state, statusOf(r), r.run && r.run.stage, r.run && r.run.version].join()).join(';') : '';
    const changed = R.data && sig(R.data) !== sig(d);
    R.data = d;
    if (changed) await refreshSystem();
    const need = d.requirements.filter(r => statusOf(r) === 'awaiting_approval').length;
    $('#req-nav').innerHTML = need ? `<span class="nav-pill warn" title="Waiting for your approval">${need}</span>` : d.active ? '<span class="spinner" title="A squad is working"></span>' : '';
    if (!onPage()) return;
    $('#req-mode').innerHTML = d.agents_enabled ? '' : `<p class="callout info" style="margin:0 0 16px">This server is read-only. To register requirements and launch squads, restart it with <code>python3 demo/server.py --agents</code>. It then works in a separate demo copy, not in your project.</p>`;
    if (!current()) R.sel = d.requirements.length ? d.requirements[0].id : null;
    const key = JSON.stringify([d.requirements, d.active, R.sel]);
    if (key !== R.key) { R.key = key; list(); detail(); }
    await log();
  }

  function list() {
    const rs = R.data.requirements;
    $('#req-list').innerHTML = rs.length ? `<table class="t"><thead><tr><th>ID</th><th>Requirement</th><th>Product</th><th>Owner</th><th>Status</th><th>Registered</th></tr></thead><tbody>
      ${rs.map(r => { const [t, c] = STATUS[statusOf(r)]; return `<tr class="click ${r.id === R.sel ? 'sel' : ''}" data-id="${esc(r.id)}"><td class="mono">${esc(r.id)}</td><td><b>${esc(r.title)}</b></td>
        <td class="mono">${esc(r.product)} <span class="muted">${r.kind === 'new' ? 'new' : 'change'}</span></td><td>🔒 ${squadBadge(r.owner)}</td><td>${badge(t, c)}</td><td class="small muted">${fmtTime(r.created_at)}</td></tr>`; }).join('')}</tbody></table>`
      : '<div class="empty">No requirements yet. Load the example above to start.</div>';
    $$('#req-list tr.click').forEach(tr => tr.onclick = () => { select(tr.dataset.id); refresh(); });
  }

  function detail() {
    const r = current(), box = $('#req-detail');
    if (!r) { box.innerHTML = ''; return; }
    const run = r.run || { stages: {} }, st = statusOf(r), on = R.data.agents_enabled, other = R.data.active && R.data.active !== r.id;
    const steps = r.plan.flatMap(p => p.stage === 'promote' ? [{ stage: 'approve', agent: 'a person' }, p] : [p]);
    const state = s => s === 'approve' ? (['approved', 'delivered'].includes(r.state) ? 'done' : st === 'awaiting_approval' ? 'wait' : '') : (run.stages[s] || {}).status || '';
    const icon = { done: '✓', running: '<span class="spinner"></span>', failed: '✕', stopped: '■', wait: '!' };
    const v = run.version, val = run.stages.validate, B = (act, label, cls = '') => `<button data-act="${act}" class="${cls}" ${other ? 'disabled' : ''}>${label}</button>`;
    const next = (r.plan.find(p => (run.stages[p.stage] || {}).status !== 'done') || {}).stage;
    const actions = !on ? '' : {
      new: B('launch', `▶ Launch ${esc(r.owner)} squad`, 'primary') + B('reject', 'Reject'),
      running: '<button data-act="stop">■ Stop</button>',
      awaiting_approval: B('approve', `✓ Approve v${esc(v)} and promote`, 'primary') + B('send_back', '↩ Send back to engineer') + B('reject', 'Reject'),
      validation_failed: B('send_back', '↩ Send back to engineer', 'primary') + B('reject', 'Reject'),
      failed: B('launch', `▶ Resume at: ${esc(STAGE[next])}`, 'primary') + B('reject', 'Reject'),
      stopped: B('launch', `▶ Resume at: ${esc(STAGE[next])}`, 'primary') + B('reject', 'Reject'),
    }[st] || '';
    const built = S.sys.products[r.product];
    box.innerHTML = `<div class="panel">
      <div class="spread"><div class="row"><h2 style="margin:0"><span class="mono">${esc(r.id)}</span> ${esc(r.title)}</h2>${badge(...STATUS[st])}</div><span>🔒 owned by ${squadBadge(r.owner)}</span></div>
      <dl class="kv" style="margin:14px 0"><dt>Question</dt><dd>${esc(r.question)}</dd>${r.consumers ? `<dt>For</dt><dd>${esc(r.consumers)}</dd>` : ''}${r.acceptance ? `<dt>Must be true</dt><dd style="white-space:pre-line">${esc(r.acceptance)}</dd>` : ''}
        <dt>Product</dt><dd>${built ? `<a class="mono" href="#products/${esc(r.product)}">${esc(r.product)}</a>` : `<span class="mono">${esc(r.product)}</span>`}${r.spec ? ` · <a href="#docs/${encodeURIComponent(r.spec)}">spec</a>` : ''}${run.release ? ` · <a href="#release">release ${esc(run.release)}</a>` : ''}</dd></dl>
      <div class="steps" style="--sq:${SQUAD_HEX[r.owner]}">${steps.map((p, i) => { const x = run.stages[p.stage] || {}, c = state(p.stage); return `<div class="step ${c}"><div class="dot">${icon[c] || i + 1}</div><div class="nm">${STAGE[p.stage]}</div>
        <div class="who">${p.stage === 'approve' ? 'a person' : `<code>${esc(p.agent)}</code>`}</div><div class="small muted">${x.fact ? esc(x.fact) : ''}${x.seconds ? `<br>${Math.floor(x.seconds / 60)}m ${x.seconds % 60}s` : ''}</div></div>`; }).join('')}</div>
      ${r.owner === 'platform' ? '<p class="callout">The platform squad has one member, so nobody validates this independently. Check it yourself before approving.</p>' : ''}
      ${run.error && ['failed', 'stopped', 'validation_failed'].includes(st) ? `<div class="err">${esc(run.error)}</div>` : ''}
      ${run.blockers && run.blockers.length ? `<p class="callout">Promoted, but no new release yet:<br>${run.blockers.map(esc).join('<br>')}</p>` : ''}
      ${on && ['awaiting_approval', 'validation_failed'].includes(st) ? '<textarea id="req-note" rows="2" maxlength="4000" placeholder="Optional note for the engineer or the record"></textarea>' : ''}
      <div class="row" style="margin-top:10px">${actions}${other ? `<span class="small muted">${esc(R.data.active)} is running; one squad run at a time.</span>` : ''}</div><div id="req-act-err"></div>
      ${val && val.summary ? `<h3 style="margin-top:18px">What the validator found</h3><div class="md req-sum">${MD.render(val.summary, { resolve: h => resolveDoc(r.spec || 'docs/README.md', h) })}</div>` : ''}
      ${r.plan.filter(p => p.stage !== 'validate' && (run.stages[p.stage] || {}).summary).map(p => `<details><summary>${STAGE[p.stage]}: summary from <code>${esc(p.agent)}</code></summary><div class="md req-sum">${MD.render(run.stages[p.stage].summary, {})}</div></details>`).join('')}
      <h3 style="margin-top:18px">Activity <span class="small muted" style="font-weight:400">click a line to see all of it</span></h3><div id="req-log" class="req-log"></div></div>`;
    const note = $('#req-note');
    if (note) { note.value = R.note[r.id] || ''; note.oninput = () => R.note[r.id] = note.value; }
    $$('button[data-act]', box).forEach(b => b.onclick = async () => {
      const a = b.dataset.act, n = R.note[r.id] || '';
      $$('button[data-act]', box).forEach(x => x.disabled = true);
      try {
        await api('/api/' + (a === 'send_back' ? 'launch' : a), { id: r.id, note: n, send_back: a === 'send_back' });
        delete R.note[r.id];
      } catch (e) { R.key = ''; await refresh(); const t = $('#req-act-err'); if (t) t.innerHTML = `<div class="err" style="margin-top:10px">${esc(e.message)}</div>`; return; }
      R.key = ''; refresh();
    });
    $('#req-log').onclick = e => { const x = e.target.closest('.ev'); if (x && !String(getSelection())) x.classList.toggle('open'); };
    R.logFor = null;
  }

  async function log() {
    const id = R.sel, box = $('#req-log');
    if (!id || !box) return;
    const fresh = R.logFor !== id;
    if (fresh) { R.logFor = id; R.next = 0; box.innerHTML = ''; }
    const d = await api(`/api/run-log?id=${encodeURIComponent(id)}&after=${R.next}`);
    if (R.sel !== id || $('#req-log') !== box) return;
    const stick = fresh || box.scrollHeight - box.scrollTop - box.clientHeight < 40;
    R.next = d.next;
    box.insertAdjacentHTML('beforeend', d.events.map(e => `<div class="ev k-${esc(e.kind)}"><span class="t">${esc(e.at.slice(11, 19))}</span><span class="x">${esc(e.text)}</span></div>`).join(''));
    if (!R.next) box.innerHTML = '<div class="empty" style="padding:12px">Nothing yet. Activity appears here when the squad is launched.</div>';
    else if (stick) box.scrollTop = box.scrollHeight;
  }

  (function loop() { setTimeout(() => refresh().catch(() => {}).then(loop), S.sys && S.sys.agents_enabled ? 1500 : 15000); })();
  return { page };
};
