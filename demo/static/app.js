/* Data Product Platform demo: single-page app over demo/server.py (read-only unless started with --agents). */
(function () {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = s => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const main = $('#main');
  const S = { sys: null, dash: null, schema: {}, explorer: { target: 'release', sql: '', result: null }, dashTab: 'finance' };

  // ---- formatting ----
  const fmtMoney = v => {
    if (v == null) return 'n/a';
    const a = Math.abs(v);
    if (a >= 1e12) return (v / 1e12).toFixed(2) + 'tn';
    if (a >= 1e9) return (v / 1e9).toFixed(2) + 'bn';
    if (a >= 1e6) return (v / 1e6).toFixed(2) + 'm';
    if (a >= 1e3) return (v / 1e3).toFixed(1) + 'k';
    return (+v).toFixed(2);
  };
  const fmtAxisMoney = v => v === 0 ? '0' : fmtMoney(v).replace(/(\.\d*?)0+(?=[a-z])/, '$1').replace(/\.(?=[a-z])/, '');
  const fmtInt = v => v == null ? 'n/a' : Math.round(v).toLocaleString('en-US');
  const fmtPct = (v, d = 1) => v == null ? 'n/a' : (v * 100).toFixed(d) + '%';
  const fmtBytes = b => b >= 1e9 ? (b / 1e9).toFixed(2) + ' GB' : b >= 1e6 ? (b / 1e6).toFixed(1) + ' MB' : (b / 1e3).toFixed(0) + ' kB';
  const fmtTime = t => t ? t.replace('T', ' ').replace('Z', ' UTC') : '';
  const fmtCell = (v, type) => {
    if (v == null) return '<span class="muted">NULL</span>';
    if (typeof v === 'number') return /DECIMAL|DOUBLE|FLOAT/.test(type || '') ? v.toLocaleString('en-US', { maximumFractionDigits: 6 }) : v.toLocaleString('en-US');
    if (typeof v === 'boolean') return v ? 'true' : 'false';
    if (typeof v === 'object') return esc(JSON.stringify(v));
    return esc(v);
  };
  const SQUAD_COLOR = { platform: 'var(--platform)', finance: 'var(--finance)', ops: 'var(--ops)', raw: 'var(--raw)' };
  const SQUAD_HEX = { platform: '#6741d9', finance: '#0c8599', ops: '#e8590c', raw: '#495057' };
  const SQUAD_SOFT = { platform: '#f1ecff', finance: '#e3f7fa', ops: '#fff1e6', raw: '#f1f3f5' };
  const badge = (txt, cls) => `<span class="badge b-${cls}">${esc(txt)}</span>`;
  const statusBadge = s => badge(s, s);
  const squadBadge = s => badge(s, s || 'neutral');
  const initials = n => n.split('-').map(w => w[0]).join('').toUpperCase().slice(0, 2);

  async function api(path, body) {
    const r = await fetch(path, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {});
    const j = await r.json();
    if (!r.ok) throw new Error(j.error || r.statusText);
    return j;
  }

  // ---- drawer ----
  function openDrawer(title, html, onClose) {
    $('#drawer-title').innerHTML = title; $('#drawer-body').innerHTML = html; $('#drawer-body').scrollTop = 0;
    $('#drawer').classList.add('open'); $('#drawer-bg').classList.add('open');
    S.onDrawerClose = onClose;
  }
  function closeDrawer() {
    $('#drawer').classList.remove('open'); $('#drawer-bg').classList.remove('open');
    if (S.onDrawerClose) { const f = S.onDrawerClose; S.onDrawerClose = null; f(); }
  }
  $('#drawer-close').onclick = closeDrawer; $('#drawer-bg').onclick = closeDrawer;
  document.addEventListener('keydown', e => { if (e.key === 'Escape') closeDrawer(); });

  function dataTable(rows, cols) {
    if (!rows.length) return '<div class="empty">No rows</div>';
    cols = cols || Object.keys(rows[0]).filter(k => !k.startsWith('__'));
    return `<div class="scroll"><table class="t"><thead><tr>${cols.map(c => `<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>` +
      rows.map(r => '<tr>' + cols.map(c => `<td class="${typeof r[c] === 'number' ? 'num' : ''}">${fmtCell(r[c], typeof r[c] === 'number' && !Number.isInteger(r[c]) ? 'DOUBLE' : '')}</td>`).join('') + '</tr>').join('') +
      '</tbody></table></div>';
  }

  // ================================================================ OVERVIEW
  function currentVersions() {
    return Object.values(S.sys.products).map(p => p.versions.find(v => v.version === p.current)).filter(Boolean);
  }

  function pageOverview() {
    const sys = S.sys, prods = Object.values(sys.products);
    const vers = prods.flatMap(p => p.versions), cur = currentVersions();
    const tests = cur.reduce((a, v) => a + (v.tests_run || 0), 0), allPass = cur.every(v => v.tests_passed);
    const rel = sys.releases.find(r => r.current);
    const defined = sys.agents.filter(a => a.defined).length;
    const reqs = sys.docs.filter(d => d.startsWith('data_products/requirements/') && !d.endsWith('README.md')).length;
    const sqlFiles = new Set(prods.flatMap(p => p.sql)).size;
    const stages = [
      ['Requirements', ['financial-analyst', 'operations-manager'], 'Business question, KPIs with exact formulas, grain and SQL-testable acceptance criteria.', `${reqs} requirement docs`, 'finance'],
      ['Profile', ['data-analyst'], 'Profiles the raw data first so requirements and models rest on facts, not guesses.', 'analysis/profile.md', 'finance'],
      ['Build', ['data-engineer', 'platform-engineer', 'ops-data-engineer'], 'Layered SQL: staging → conformed core → marts. Each squad builds only what it owns.', `${sqlFiles} SQL scripts`, 'platform'],
      ['Test gate', ['dp.py build'], 'Product tests run inside the build. Any failure means nothing is published.', `${tests} tests on current versions`, 'raw'],
      ['Registry', ['store/registry.json'], 'Each version is an immutable read-only file with a checksum and pinned upstreams.', `${vers.length} versions · ${prods.length} products`, 'raw'],
      ['Validate & promote', ['data-analyst', 'owning squad'], 'Analyst re-derives the numbers from raw. Only the owning squad can move `current`.', 'analysis/validation.md', 'finance'],
      ['Release', ['platform-engineer'], 'Cross-product tests on one consistent set of versions. Readers get one snapshot.', rel ? `${rel.id} · ${rel.tests_run} release tests` : 'no release', 'platform'],
    ];
    main.innerHTML = `
      <div class="page-head"><div>
        <h1>Multi-agent data product platform</h1>
        <p>${defined} Claude Code agents, organised in ${Object.keys(sys.squads).length} squads, turn the raw TPC-H database into <b>versioned, tested, squad-owned data products</b>.
        Everything on this page is read live from <code>data_products/store/</code> through <code>dp.py</code>.</p>
      </div><div class="row">${rel ? badge('release ' + rel.id, 'current') : ''}${badge(allPass ? 'all tests passing' : 'test failures', allPass ? 'ok' : 'bad')}</div></div>

      <div class="grid g5">
        <div class="tile"><div class="lbl">Agents</div><div class="val">${defined}</div><div class="sub">defined in .claude/agents · ${sys.agents.length - defined} more squad roles</div></div>
        <div class="tile"><div class="lbl">Squads</div><div class="val">${Object.keys(sys.squads).length}</div><div class="sub">${Object.keys(sys.squads).join(' · ')}</div></div>
        <div class="tile"><div class="lbl">Data products</div><div class="val">${prods.length}</div><div class="sub">${vers.length} immutable versions</div></div>
        <div class="tile"><div class="lbl">Product tests</div><div class="val">${tests}</div><div class="sub">on current versions, ${allPass ? 'all passed' : 'some FAILED'}</div></div>
        <div class="tile"><div class="lbl">Current release</div><div class="val">${rel ? rel.id : '–'}</div><div class="sub">${rel ? `${Object.keys(rel.products).length} products · ${rel.tests_run} cross-product tests` : ''}</div></div>
      </div>

      <div class="panel" style="margin-top:16px">
        <div class="spread"><h2>How work flows through the agents</h2><span class="muted small">Click a stage to jump to it</span></div>
        <div class="pipeline">${stages.map((s, i) => `
          <div class="stage" data-go="${['requirements', 'docs/data_products%2Fanalysis%2Fprofile.md', 'lineage', 'products', 'products', 'docs/data_products%2Fanalysis%2Fvalidation.md', 'release'][i]}" style="cursor:pointer">
            <div class="num" style="background:${SQUAD_HEX[s[4]]}">${i + 1}</div>
            <div class="title">${s[0]}</div>
            <div class="who">${s[1].map(w => `<code>${esc(w)}</code>`).join(' ')}</div>
            <div class="what">${s[2].replace(/`([^`]+)`/g, '<code>$1</code>')}</div>
            <div class="art">${esc(s[3])}</div>
          </div>`).join('')}
        </div>
      </div>

      <div class="panel">
        <div class="spread"><h2>Headline numbers from release ${rel ? rel.id : ''}</h2><a href="#dashboards">Open dashboards →</a></div>
        <div id="ov-kpis" class="grid g5"><div class="empty"><span class="spinner"></span> querying the release…</div></div>
        <p class="callout" style="margin:14px 0 0">Source data is <b>synthetic</b> (TPC-H SF1). The agents flagged artifacts that shouldn't be read as performance, such as the 64.9% margin and the post-cutoff backlog. Their caveats are shown next to each number.</p>
      </div>

      <div class="grid g4" style="margin-top:16px">
        ${[['Ownership', 'Every product has one owning squad. Only it can build, promote, deprecate or withdraw. Others raise change requests.'],
           ['Immutability', 'A published version is a read-only DuckDB file (mode 0444) with a SHA-256 in the registry. A rebuild is always a new version.'],
           ['Pins', 'Each version records the exact upstream versions it was built on. A newer core never silently changes a published mart.'],
           ['Releases', 'A release is one version per product with matching pins, gated by cross-product tests. Readers see one consistent snapshot.']]
          .map(([h, t]) => `<div class="tile"><div class="lbl">${h}</div><div class="sub" style="font-size:13px;margin-top:6px">${t}</div></div>`).join('')}
      </div>`;
    $$('.stage', main).forEach(s => s.onclick = () => location.hash = s.dataset.go);
    withDash(d => {
      const pre = d.backlog_scope.find(r => r.backlog_scope === 'pre_cutoff'), post = d.backlog_scope.find(r => r.backlog_scope !== 'pre_cutoff');
      $('#ov-kpis').innerHTML = `
        <div class="tile"><div class="lbl">Net revenue</div><div class="val">${fmtMoney(d.totals.net_revenue)}</div><div class="sub">sales_margin_pnl · 1992 to 1998-08</div></div>
        <div class="tile warn"><div class="lbl">Gross margin</div><div class="val">${fmtPct(d.totals.gross_margin / d.totals.net_revenue)}</div><div class="sub">estimated cost · synthetic artifact, do not benchmark</div></div>
        <div class="tile"><div class="lbl">Genuine backlog</div><div class="val">${fmtMoney(pre.net_revenue)}</div><div class="sub">pre-cutoff · plus ${fmtMoney(post.net_revenue)} post-cutoff artifact</div></div>
        <div class="tile"><div class="lbl">On-time receipt</div><div class="val">${fmtPct(d.ontime_overall.on_time_rate)}</div><div class="sub">ops_delivery_performance · ${fmtInt(d.ontime_overall.lines)} lines</div></div>
        <div class="tile"><div class="lbl">Inventory value</div><div class="val">${fmtMoney(d.inventory.inventory_value)}</div><div class="sub">${fmtPct(d.inventory.overstock_inventory_value / d.inventory.inventory_value)} of value flagged overstock</div></div>`;
    }, '#ov-kpis');
  }

  function withDash(fn, errTarget) {
    if (S.dash) return fn(S.dash);
    api('/api/dashboard').then(d => { S.dash = d; fn(d); }).catch(e => { const t = $(errTarget); if (t) t.innerHTML = `<div class="err">${esc(e.message)}</div>`; });
  }

  // ================================================================ AGENTS
  function pageAgents() {
    const sys = S.sys;
    const owned = sq => Object.values(sys.products).filter(p => p.owner === sq);
    main.innerHTML = `
      <div class="page-head"><div><h1>Agents &amp; squads</h1>
        <p>Each agent is a Claude Code subagent defined in <code>.claude/agents/*.md</code>, with its own role, model and tool set. Squads (<code>data_products/squads.json</code>) group them and own data products. The registry enforces that ownership.</p></div></div>
      <div class="grid g3">${Object.entries(sys.squads).map(([sq, d]) => `
        <div class="squad-col" style="border-top:3px solid ${SQUAD_HEX[sq]}">
          <header><span class="sw" style="background:${SQUAD_HEX[sq]}"></span><b>${esc(sq)}</b><span class="muted small">squad</span></header>
          <p>${esc(d.description)}</p>
          ${d.members.map(m => agentCard(sys.agents.find(a => a.name === m) || { name: m, defined: false, squad: sq })).join('')}
          <div class="small muted" style="margin-top:6px">Owns</div>
          <div class="owned">${owned(sq).map(p => `<a href="#products/${p.name}">${p.name}</a>`).join('') || '<span class="muted small">nothing yet</span>'}</div>
        </div>`).join('')}
      </div>
      <div class="panel" style="margin-top:16px">
        <div class="spread"><h2>Hand-offs between agents</h2><span class="muted small">From the agent definitions' responsibilities</span></div>
        <div id="handoffs"></div>
      </div>`;
    $$('.agent', main).forEach(c => c.onclick = () => showAgent(c.dataset.name));
    drawHandoffs($('#handoffs'));
  }

  function agentCard(a) {
    return `<div class="agent ${a.defined ? '' : 'undef'}" data-name="${esc(a.name)}">
      <div class="top"><div class="avatar" style="background:${a.defined ? SQUAD_HEX[a.squad] : '#adb5bd'}">${initials(a.name)}</div>
        <div><div class="nm">${esc(a.name)}</div>
        <div class="row" style="gap:6px">${a.defined ? badge(a.model, 'neutral') + badge(a.tools.length + ' tools', 'neutral') : badge('role, no agent file', 'neutral')}</div></div></div>
      <div class="ds">${esc((a.description || '').split('. ').slice(0, 2).join('. ').replace(/\.?$/, '.'))}</div>
    </div>`;
  }

  function showAgent(name) {
    const a = S.sys.agents.find(x => x.name === name);
    const sq = a.squad;
    const owned = Object.values(S.sys.products).filter(p => p.owner === sq);
    const secs = Object.entries(a.sections || {}).map(([h, items]) =>
      `<h3>${esc(h)}</h3><ul class="detail-list">${items.map(t => `<li>${MD.render(t).replace(/^<p>|<\/p>$/g, '')}</li>`).join('')}</ul>`).join('');
    openDrawer(`<div class="row"><div class="avatar" style="background:${a.defined ? SQUAD_HEX[sq] : '#adb5bd'}">${initials(a.name)}</div><div><b class="mono">${esc(a.name)}</b><div>${squadBadge(sq)}</div></div></div>`,
      `${a.defined ? `<dl class="kv"><dt>Definition</dt><dd class="mono">${esc(a.file)}</dd><dt>Model</dt><dd>${esc(a.model)}</dd><dt>Tools</dt><dd>${a.tools.map(t => badge(t, 'neutral')).join(' ')}</dd>
        <dt>Squad owns</dt><dd>${owned.map(p => `<a class="mono" href="#products/${p.name}">${p.name}</a>`).join(', ')}</dd></dl>
        <p style="margin-top:16px">${esc(a.description)}</p>${a.intro ? `<div class="md">${MD.render(a.intro)}</div>` : ''}${secs}`
        : `<p class="callout info">${esc(a.description)}</p><p>Squad <b>${esc(sq)}</b> owns ${owned.map(p => `<a class="mono" href="#products/${p.name}">${p.name}</a>`).join(', ')}. In the registry and audit log this role is the actor for that squad's state changes, e.g. <code>platform-engineer</code> cut release r1.</p>`}`);
  }

  function drawHandoffs(container) {
    // three rows: finance flow, shared platform + registry, ops flow
    const nodes = {
      'financial-analyst': [130, 100, 'finance'], 'data-engineer': [480, 100, 'finance'], 'data-analyst': [830, 100, 'finance'],
      'platform-engineer': [480, 250, 'platform'], 'registry': [830, 250, 'raw'],
      'operations-manager': [130, 400, 'ops'], 'ops-data-engineer': [480, 400, 'ops'],
    };
    // [from, to, label, dashed (feedback), offset px (parallel pair), arc height (curve), label dy]
    const edges = [
      ['financial-analyst', 'data-engineer', 'requirements + KPI definitions', false, 0, 0, -8],
      ['data-engineer', 'data-analyst', 'built product to validate', false, -9, 0, -8],
      ['data-analyst', 'data-engineer', 'feedback: expected vs actual', true, -9, 0, 16],
      ['data-analyst', 'financial-analyst', 'findings + numbers for business review', true, 0, -95, -6],
      ['data-engineer', 'platform-engineer', 'change requests to core', false, 0, 0, 4],
      ['data-engineer', 'registry', 'dp.py build (tests gate)', false, 0, 0, -6],
      ['platform-engineer', 'registry', 'core builds, release cut', false, 0, 0, -8],
      ['operations-manager', 'ops-data-engineer', 'ops requirements + handoff note', false, 0, 0, -8],
      ['ops-data-engineer', 'registry', 'build / promote ops products', false, 0, 0, 16],
    ];
    const W = 960, H = 440, BW = 92, BH = 24;
    const clip = (x, y, dx, dy) => { const t = Math.min(dx ? (BW + 4) / Math.abs(dx) : Infinity, dy ? (BH + 4) / Math.abs(dy) : Infinity); return [x + dx * t, y + dy * t]; };
    let s = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto"><defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0L10,5L0,10z" fill="#9aa1b0"/></marker></defs>`;
    edges.forEach(([a, b, lbl, dashed, off, arc, ldy]) => {
      let [x1, y1] = nodes[a], [x2, y2] = nodes[b];
      const len = Math.hypot(x2 - x1, y2 - y1), nx = -(y2 - y1) / len, ny = (x2 - x1) / len;
      const o = off;   // a reversed pair has opposite normals, so equal offsets separate the two arrows
      x1 += nx * o; y1 += ny * o; x2 += nx * o; y2 += ny * o;
      let d, mx, my;
      if (arc) {
        const cx = (x1 + x2) / 2, cy = Math.min(y1, y2) + arc;
        const [sx, sy] = clip(x1, y1, cx - x1, cy - y1), [ex, ey] = clip(x2, y2, cx - x2, cy - y2);
        d = `M${sx},${sy}Q${cx},${cy} ${ex},${ey}`; mx = cx; my = (sy + 2 * cy + ey) / 4;
      } else {
        const [sx, sy] = clip(x1, y1, x2 - x1, y2 - y1), [ex, ey] = clip(x2, y2, x1 - x2, y1 - y2);
        d = `M${sx},${sy}L${ex},${ey}`; mx = (sx + ex) / 2; my = (sy + ey) / 2;
      }
      s += `<path d="${d}" stroke="#b4bac6" stroke-width="1.6" fill="none" marker-end="url(#ah)" ${dashed ? 'stroke-dasharray="5 4"' : ''}/>`;
      const vertical = Math.abs(x2 - x1) < 1;
      s += `<text x="${mx + (vertical ? 8 : 0)}" y="${my + ldy}" text-anchor="${vertical ? 'start' : 'middle'}" font-size="11" fill="#4a5160" paint-order="stroke" stroke="#fff" stroke-width="4">${esc(lbl)}</text>`;
    });
    Object.entries(nodes).forEach(([n, [x, y, sq]]) => {
      const def = S.sys.agents.find(a => a.name === n);
      const dashed = n !== 'registry' && !(def && def.defined);
      s += `<g class="hnode" data-name="${n}" style="cursor:${n === 'registry' ? 'default' : 'pointer'}"><rect x="${x - 92}" y="${y - 24}" width="184" height="48" rx="10" fill="${SQUAD_SOFT[sq]}" stroke="${SQUAD_HEX[sq]}" stroke-width="1.5" ${dashed ? 'stroke-dasharray="4 3"' : ''}/>
        <text x="${x}" y="${y - 2}" text-anchor="middle" font-size="13" font-weight="650" font-family="var(--mono)" fill="#171a21">${n === 'registry' ? 'dp.py + registry' : n}</text>
        <text x="${x}" y="${y + 14}" text-anchor="middle" font-size="11" fill="#7b8293">${n === 'registry' ? 'versioned store' : sq + ' squad' + (dashed ? ' · role' : '')}</text></g>`;
    });
    container.innerHTML = s + '</svg><div class="legend"><span>— hand-off</span><span>- - - feedback loop</span><span>dashed box: squad role with no agent file</span></div>';
    $$('.hnode', container).forEach(g => { if (g.dataset.name !== 'registry') g.onclick = () => showAgent(g.dataset.name); });
  }

  // ================================================================ PRODUCTS
  function pageProducts(sel) {
    const sys = S.sys;
    const rows = sys.build_order.map(n => sys.products[n]);
    main.innerHTML = `
      <div class="page-head"><div><h1>Product registry</h1>
        <p>Every product version is its own immutable DuckDB file. <code>store/registry.json</code> records its status, checksum, row counts, test results and pinned upstreams. Click a product to inspect it, re-run its tests or verify its checksum.</p></div>
        <button id="verify-all">Verify all checksums</button></div>
      <div class="panel" style="padding:0"><table class="t">
        <thead><tr><th>Product</th><th>Layer</th><th>Owner</th><th>Current</th><th>Versions</th><th class="num">Tests</th><th class="num">Rows (largest table)</th><th class="num">Size</th><th>Depends on</th></tr></thead>
        <tbody>${rows.map(p => {
          const c = p.versions.find(v => v.version === p.current) || {};
          const big = Object.entries(c.row_counts || {}).sort((a, b) => b[1] - a[1])[0] || ['', 0];
          return `<tr class="click" data-p="${p.name}"><td><b class="mono">${p.name}</b><div class="small muted">${esc(p.description)}</div></td>
            <td>${badge(p.layer, 'neutral')}</td><td>${squadBadge(p.owner)}</td><td class="mono">${p.current || '–'}</td>
            <td>${p.versions.map(v => `<span title="${v.status}">${statusBadge(v.version)}</span>`).join(' ')}</td>
            <td class="num">${!p.current ? '–' : c.tests_passed ? '✓ ' : '✗ '}${c.tests_run ?? ''}</td>
            <td class="num">${fmtInt(big[1])}<div class="small muted mono">${esc(big[0])}</div></td><td class="num">${c.size_bytes ? fmtBytes(c.size_bytes) : ''}</td>
            <td class="mono small">${p.deps.join(', ') || '<span class="muted">raw</span>'}</td></tr>`;
        }).join('')}</tbody></table></div>
      <div id="verify-out"></div>`;
    $$('tr.click', main).forEach(tr => tr.onclick = () => location.hash = 'products/' + tr.dataset.p);
    $('#verify-all').onclick = () => runVerify(null, null, $('#verify-all'), $('#verify-out'));
    if (sel) showProduct(sel);
  }

  async function runVerify(product, version, btn, out) {
    const old = btn.innerHTML; btn.disabled = true; btn.innerHTML = '<span class="spinner"></span> Hashing files…';
    try {
      const r = await api('/api/verify', { product, version });
      const bad = r.results.filter(x => !x.checksum_ok || !x.read_only).length;
      out.innerHTML = `<div class="panel" style="margin-top:16px"><div class="spread"><h3>Checksum verification</h3>${badge(bad ? bad + ' problem(s)' : 'all ' + r.results.length + ' OK', bad ? 'bad' : 'ok')}</div>
        <ul class="res-list">${r.results.map(x => `<li><span>${badge(x.checksum_ok && x.read_only ? 'OK' : 'BAD', x.checksum_ok && x.read_only ? 'ok' : 'bad')}</span>
          <span><b class="mono">${x.product}</b> v${x.version} · sha256 ${x.checksum_ok ? 'matches registry' : 'MISMATCH'} · ${x.read_only ? 'file is read-only' : 'file is WRITABLE'}</span>
          <span class="d" title="${x.actual}">${x.actual.slice(0, 16)}… · ${x.ms} ms</span></li>`).join('')}</ul></div>`;
    } catch (e) { out.innerHTML = `<div class="err">${esc(e.message)}</div>`; }
    btn.disabled = false; btn.innerHTML = old;
  }

  async function runTests(product, version, btn, out) {
    const old = btn.innerHTML; btn.disabled = true; btn.innerHTML = '<span class="spinner"></span> Running tests…';
    try {
      const r = await api('/api/test', { product, version });
      out.innerHTML = testResults(r.results, `${product} v${version} · ${r.elapsed_ms} ms against the published file + raw`);
    } catch (e) { out.innerHTML = `<div class="err">${esc(e.message)}</div>`; }
    btn.disabled = false; btn.innerHTML = old;
  }

  function testResults(results, caption) {
    const fails = results.filter(r => !r.ok).length;
    return `<div style="margin-top:10px"><div class="spread"><span class="small muted">${esc(caption)}</span>${badge(fails ? fails + ' failed' : results.length + '/' + results.length + ' passed', fails ? 'bad' : 'ok')}</div>
      <ul class="res-list">${results.map(t => `<li><span>${badge(t.ok ? 'PASS' : 'FAIL', t.ok ? 'ok' : 'bad')}</span><span>${esc(t.name)}</span><span class="d" title="${esc(t.detail)}">${esc(t.detail)}</span></li>`).join('')}</ul></div>`;
  }

  function showProduct(name) {
    const p = S.sys.products[name];
    if (!p) return;
    const tabs = ['Versions', 'Contract', 'Requirement', 'SQL & tests', 'Consumers'];
    openDrawer(`<div><b class="mono" style="font-size:15px">${p.name}</b> <span style="margin-left:6px">${squadBadge(p.owner)} ${badge(p.layer, 'neutral')} ${p.current ? badge('current ' + p.current, 'current') : ''}</span></div>`,
      `<p style="margin-top:0">${esc(p.description)}</p><div class="tabs">${tabs.map((t, i) => `<button data-t="${i}" class="${i ? '' : 'on'}">${t}</button>`).join('')}</div><div id="ptab"></div>`,
      () => { if (location.hash.startsWith('#products/')) history.replaceState(null, '', '#products'); });
    const show = i => {
      $$('.tabs button', $('#drawer')).forEach(b => b.classList.toggle('on', +b.dataset.t === i));
      const box = $('#ptab');
      if (i === 0) {
        box.innerHTML = [...p.versions].reverse().map(v => `
          <div class="panel" style="margin-bottom:12px">
            <div class="spread"><div class="row"><b class="mono">v${v.version}</b>${statusBadge(v.status)}${v.tests_passed ? badge(v.tests_run + ' tests passed', 'ok') : badge('tests failed', 'bad')}</div>
              <div class="row"><button class="primary" data-act="test" data-v="${v.version}">▶ Run tests</button><button data-act="verify" data-v="${v.version}">Verify checksum</button><button data-act="query" data-v="${v.version}">Query</button></div></div>
            <p class="small" style="margin:8px 0">${esc(v.change_notes)}</p>
            <dl class="kv"><dt>Built</dt><dd>${fmtTime(v.built_at)} · ${v.build_seconds}s · DuckDB ${esc(v.duckdb_version)}</dd>
              <dt>Promoted</dt><dd>${v.promoted_at ? fmtTime(v.promoted_at) : '<span class="muted">never (not current)</span>'}</dd>
              <dt>Pinned upstream</dt><dd>${Object.entries(v.upstream || {}).map(([d, dv]) => `<a class="mono" href="#products/${d}">${d}</a> <b>${dv}</b>`).join(', ') || '<span class="muted">raw tpch_sf1.duckdb</span>'}</dd>
              <dt>File</dt><dd class="mono small">store/${esc(v.file)} · ${fmtBytes(v.size_bytes)}</dd>
              <dt>SHA-256</dt><dd class="mono small">${esc(v.checksum_sha256)}</dd>
              <dt>Build scripts</dt><dd class="mono small">${(v.build_script || []).join(', ')}</dd></dl>
            <table class="t" style="margin-top:10px"><thead><tr><th>Table</th><th class="num">Rows</th></tr></thead><tbody>
              ${Object.entries(v.row_counts || {}).map(([t, n]) => `<tr><td class="mono">${t}</td><td class="num">${fmtInt(n)}</td></tr>`).join('')}</tbody></table>
            <div class="out"></div>
          </div>`).join('');
        $$('button[data-act]', box).forEach(b => b.onclick = () => {
          const out = b.closest('.panel').querySelector('.out');
          if (b.dataset.act === 'test') runTests(p.name, b.dataset.v, b, out);
          if (b.dataset.act === 'verify') runVerify(p.name, b.dataset.v, b, out);
          if (b.dataset.act === 'query') { S.explorer.target = `${p.name}@${b.dataset.v}`; S.explorer.sql = ''; closeDrawer(); location.hash = 'explorer'; }
        });
      } else if (i === 1 || i === 2) {
        const path = i === 1 ? p.contract : p.requirement;
        if (!path) { box.innerHTML = `<div class="empty">No ${i === 1 ? 'contract' : 'requirement'} document for this product${i === 2 && p.layer !== 'marts' ? ' (shared platform layer, built to serve the marts)' : ''}.</div>`; return; }
        box.innerHTML = '<span class="spinner"></span>';
        api('/api/doc?path=' + encodeURIComponent(path)).then(d => box.innerHTML = `<div class="small muted mono" style="margin-bottom:8px">${esc(path)} · <a href="#docs/${encodeURIComponent(path)}">open in docs</a></div><div class="md">${MD.render(d.text, { resolve: h => resolveDoc(path, h) })}</div>`);
      } else if (i === 3) {
        box.innerHTML = '<span class="spinner"></span>';
        api('/api/sql?product=' + p.name).then(d => box.innerHTML = d.files.map(f => `<h3 class="mono">${esc(f.path)}</h3><div class="md"><pre><code>${esc(f.text)}</code></pre></div>`).join(''));
      } else {
        box.innerHTML = p.consumers.length ? `<p class="small muted">Every registered version that pins <b class="mono">${p.name}</b>. A new version of ${p.name} reaches them only when their owning squad rebuilds with <code>--upstream</code>.</p>
          <table class="t"><thead><tr><th>Consumer</th><th>Version</th><th>Owner</th><th>Pins</th><th>Status</th><th>In release</th></tr></thead><tbody>
          ${p.consumers.map(c => `<tr><td><a class="mono" href="#products/${c.consumer}">${c.consumer}</a></td><td class="mono">${c.version}</td><td>${squadBadge(c.owner)}</td><td class="mono">${p.name} ${c.pins}</td><td>${statusBadge(c.status)}</td><td>${c.in_release ? '✓' : ''}</td></tr>`).join('')}</tbody></table>`
          : '<div class="empty">No product pins this one. It is a leaf (consumed by people, dashboards and reports).</div>';
      }
    };
    $$('.tabs button', $('#drawer')).forEach(b => b.onclick = () => show(+b.dataset.t));
    show(0);
  }

  // ================================================================ LINEAGE
  function pageLineage() {
    const sys = S.sys;
    main.innerHTML = `<div class="page-head"><div><h1>Lineage</h1>
      <p>Layers flow from raw TPC-H, through staging and the shared core owned by the platform squad, to the marts owned by the finance and ops squads. Each edge is a <b>pin</b>: the exact upstream version a product was built against. Click a node to inspect it.</p></div></div>
      <div class="panel"><div id="lin"></div>
      <div class="legend" style="margin-top:10px">${['platform', 'finance', 'ops', 'raw'].map(s => `<span><i style="background:${SQUAD_HEX[s]}"></i>${s === 'raw' ? 'raw source (not versioned)' : s + ' squad'}</span>`).join('')}</div></div>`;
    const cols = { raw: 0, staging: 1, core: 2, marts: 3 };
    const W = 1100, colX = [10, 290, 570, 840], nw = 250, nh = 66;
    const byLayer = { raw: [{ name: 'tpch_sf1', raw: true }] };
    sys.build_order.forEach(n => { const p = sys.products[n]; (byLayer[p.layer] = byLayer[p.layer] || []).push(p); });
    const maxN = Math.max(...Object.values(byLayer).map(a => a.length));
    const H = maxN * (nh + 22) + 40;
    const pos = {};
    Object.entries(byLayer).forEach(([layer, list]) => {
      const total = list.length * (nh + 22) - 22, y0 = (H - total) / 2;
      list.forEach((p, i) => pos[p.name] = [colX[cols[layer]], y0 + i * (nh + 22)]);
    });
    let s = `<svg class="lineage" viewBox="0 0 ${W} ${H}">`;
    ['raw', 'staging', 'core', 'marts'].forEach((l, i) => s += `<text x="${colX[i] + nw / 2}" y="16" text-anchor="middle" font-size="11" fill="#7b8293" letter-spacing=".08em">${l.toUpperCase()}</text>`);
    const edge = (a, b, label) => {
      const [x1, y1] = pos[a], [x2, y2] = pos[b];
      const sx = x1 + nw, sy = y1 + nh / 2, ex = x2, ey = y2 + nh / 2, mx = (sx + ex) / 2;
      s += `<path d="M${sx},${sy}C${mx},${sy} ${mx},${ey} ${ex},${ey}" fill="none" stroke="#c3c9d6" stroke-width="2"/>`;
    };
    sys.build_order.forEach(n => {
      const p = sys.products[n], cur = p.versions.find(v => v.version === p.current) || {};
      if (!p.deps.length) edge('tpch_sf1', n, null);
      p.deps.forEach(d => edge(d, n, (cur.upstream || {})[d]));
    });
    Object.entries(pos).forEach(([n, [x, y]]) => {
      if (n === 'tpch_sf1') {
        s += `<g><rect x="${x}" y="${y}" width="${nw}" height="${nh}" rx="10" fill="${SQUAD_SOFT.raw}" stroke="${SQUAD_HEX.raw}" stroke-width="1.5"/>
          <text x="${x + 14}" y="${y + 24}" font-size="13" font-weight="650" font-family="var(--mono)">tpch_sf1.duckdb</text>
          <text x="${x + 14}" y="${y + 44}" font-size="11.5" fill="#4a5160">8 raw tables · ${fmtBytes(sys.raw.size_bytes)} · read-only</text></g>`;
        return;
      }
      const p = sys.products[n], cur = p.versions.find(v => v.version === p.current) || {};
      const tables = Object.keys(cur.row_counts || {}).length;
      s += `<g class="node" data-p="${n}"><rect x="${x}" y="${y}" width="${nw}" height="${nh}" rx="10" fill="#fff" stroke="${SQUAD_HEX[p.owner]}" stroke-width="1.5"/>
        <rect x="${x}" y="${y}" width="6" height="${nh}" rx="3" fill="${SQUAD_HEX[p.owner]}"/>
        <text x="${x + 16}" y="${y + 22}" font-size="12" font-weight="650" font-family="var(--mono)">${n}</text>
        <text x="${x + 16}" y="${y + 40}" font-size="11.5" fill="#4a5160">${p.current ? 'v' + p.current : 'not promoted yet'} · ${p.owner} · ${tables} tables${Object.keys(cur.upstream || {}).length ? ' · pins ' + Object.entries(cur.upstream).map(([d, v]) => d.split('_')[0] + ' ' + v).join(', ') : ''}</text>
        <text x="${x + 16}" y="${y + 56}" font-size="11" fill="${!p.current ? '#7b8293' : cur.tests_passed ? '#2b8a3e' : '#c92a2a'}">${!p.current ? 'awaiting approval' : (cur.tests_passed ? '✓ ' : '✗ ') + cur.tests_run + ' tests'}${p.versions.length > 1 ? ` · ${p.versions.length} versions` : ''}</text></g>`;
    });
    $('#lin').innerHTML = s + '</svg>';
    $$('.node', main).forEach(g => g.onclick = () => location.hash = 'products/' + g.dataset.p);
  }

  // ================================================================ RELEASE & AUDIT
  function pageRelease() {
    const sys = S.sys, rel = sys.releases.find(r => r.current);
    main.innerHTML = `<div class="page-head"><div><h1>Releases &amp; audit</h1>
      <p>A release is a consistent snapshot: exactly one version per product, every pin matching the core in the release, and all cross-product tests passing before readers can see it. <code>dp.connect_release()</code> serves it as one read-only connection.</p></div></div>
      <div class="grid g2">
        <div class="stack">
          ${sys.releases.slice().reverse().map(r => `<div class="panel">
            <div class="spread"><div class="row"><h2 style="margin:0">Release ${r.id}</h2>${r.current ? badge('current', 'current') : ''}${r.tests_passed ? badge(r.tests_run + ' release tests passed', 'ok') : ''}</div>
              ${r.current ? '<button class="primary" id="rel-test">▶ Re-run release tests</button>' : ''}</div>
            <p class="small" style="margin:8px 0">${esc(r.notes)}</p>
            <dl class="kv"><dt>Created</dt><dd>${fmtTime(r.created_at)} by <code>${esc(r.created_by.actor)}</code> (${esc(r.created_by.squad)} squad)</dd><dt>Previous</dt><dd>${r.previous || '–'}</dd></dl>
            <table class="t" style="margin-top:10px"><thead><tr><th>Product</th><th>Version</th><th>Owner</th><th>Pins</th><th>Consistent</th></tr></thead><tbody>
            ${Object.entries(r.products).map(([p, v]) => {
              const e = sys.products[p].versions.find(x => x.version === v) || {};
              const ok = Object.entries(e.upstream || {}).every(([d, dv]) => r.products[d] === dv);
              return `<tr><td><a class="mono" href="#products/${p}">${p}</a></td><td class="mono">${v}</td><td>${squadBadge(sys.products[p].owner)}</td>
                <td class="mono small">${Object.entries(e.upstream || {}).map(([d, dv]) => `${d} ${dv}`).join(', ') || 'raw'}</td><td>${ok ? badge('✓', 'ok') : badge('pin mismatch', 'bad')}</td></tr>`;
            }).join('')}</tbody></table>
            ${r.current ? '<div id="rel-out"></div>' : ''}
          </div>`).join('')}
          <div class="panel"><h3>Try it in code</h3><div class="md"><pre><code>import sys; sys.path.insert(0, 'data_products'); import dp
con = dp.connect_release()              # one consistent snapshot
con.sql("SELECT * FROM release_info")
con.sql("SELECT * FROM marts.sales_margin_pnl_year")</code></pre></div>
          <button id="rel-explore">Open release in SQL explorer →</button></div>
        </div>
        <div class="panel"><div class="spread"><h2>Activity timeline</h2><span class="small muted">registry timestamps + store/audit.log</span></div>
          <ul class="timeline">${sys.timeline.slice().reverse().map(e => `<li class="${e.action}">
            <div class="when">${fmtTime(e.at)} · ${esc(e.source)}</div>
            <div class="what"><b>${esc(e.action)}</b> ${e.product ? `<a class="mono" href="#products/${e.product}">${e.product}</a>` : ''} ${e.version ? `<span class="mono">${esc(e.version)}</span>` : ''} ${e.squad ? squadBadge(e.squad) : ''} ${e.actor ? `<code>${esc(e.actor)}</code>` : ''}</div>
            <div class="det">${esc(e.detail)}</div></li>`).join('')}</ul></div>
      </div>`;
    const b = $('#rel-test');
    if (b) b.onclick = async () => {
      const old = b.innerHTML; b.disabled = true; b.innerHTML = '<span class="spinner"></span> Running…';
      try {
        const r = await api('/api/release-tests', {});
        $('#rel-out').innerHTML = (r.problems.length ? `<div class="err">${r.problems.map(esc).join('\n')}</div>` : '<p class="small" style="margin:12px 0 0">Consistency check: every pin matches the release ✓</p>') +
          testResults(r.results, `release ${r.release} · cross-product tests (tests/release/*.sql) · ${r.elapsed_ms} ms`);
      } catch (e) { $('#rel-out').innerHTML = `<div class="err">${esc(e.message)}</div>`; }
      b.disabled = false; b.innerHTML = old;
    };
    $('#rel-explore').onclick = () => { S.explorer.target = 'release'; location.hash = 'explorer'; };
  }

  // ================================================================ DASHBOARDS
  function chartCard(id, title, src, note) {
    return `<div class="panel"><div class="chart-title"><h3>${title}</h3><span class="row" style="gap:8px"><span class="src">${src}</span><button class="chip" data-table="${id}">Table</button></span></div>
      <div id="${id}"></div>${note ? `<p class="small muted" style="margin:8px 0 0">${note}</p>` : ''}</div>`;
  }

  function pageDashboards() {
    main.innerHTML = `<div class="page-head"><div><h1>Dashboards</h1>
      <p>Built only from the published data products in the current release. Every number is a live query against the immutable files, and every chart has its caveat next to it.</p></div>
      <div class="row" id="dash-rel"></div></div>
      <div class="tabs"><button data-d="finance">Finance squad</button><button data-d="ops">Ops squad</button></div>
      <div id="dash"><div class="empty"><span class="spinner"></span> querying the release…</div></div>`;
    $$('.tabs button', main).forEach(b => { b.classList.toggle('on', b.dataset.d === S.dashTab); b.onclick = () => { S.dashTab = b.dataset.d; pageDashboards(); }; });
    withDash(d => {
      $('#dash-rel').innerHTML = badge('release ' + d.release[0].release_id, 'current') + ' ' + d.release.filter(r => S.dashTab === 'finance' ? r.owner === 'finance' : r.owner === 'ops').map(r => badge(`${r.product} ${r.version}`, 'neutral')).join(' ');
      S.dashTables = {};
      (S.dashTab === 'finance' ? financeDash : opsDash)(d);
      $$('[data-table]', main).forEach(b => b.onclick = () => openDrawer(`<b>${esc(b.closest('.panel').querySelector('h3').textContent)}</b>`, dataTable(S.dashTables[b.dataset.table])));
    }, '#dash');
  }

  function financeDash(d) {
    const pre = d.backlog_scope.find(r => r.backlog_scope === 'pre_cutoff'), post = d.backlog_scope.find(r => r.backlog_scope !== 'pre_cutoff');
    const orders = d.pnl_year.reduce((a, r) => a + r.order_count, 0);
    const conc = k => (d.concentration.find(r => r.metric === k) || {}).value_ratio;
    $('#dash').innerHTML = `
      <div class="grid g4">
        <div class="tile"><div class="lbl">Net revenue</div><div class="val">${fmtMoney(d.totals.net_revenue)}</div><div class="sub">${fmtInt(orders)} orders · ${fmtInt(d.totals.lines)} lines</div></div>
        <div class="tile warn"><div class="lbl">Estimated gross margin</div><div class="val">${fmtMoney(d.totals.gross_margin)}</div><div class="sub">${fmtPct(d.totals.gross_margin / d.totals.net_revenue)}: synthetic artifact, don't benchmark</div></div>
        <div class="tile"><div class="lbl">Genuine backlog (pre-cutoff)</div><div class="val">${fmtMoney(pre.net_revenue)}</div><div class="sub">${fmtPct(d.order_status[0].pre_cutoff_backlog_share, 2)} of net revenue · as of ${d.params.as_of_date}</div></div>
        <div class="tile"><div class="lbl">Top 10% of ordering customers</div><div class="val">${fmtPct(conc('top_decile_of_ordering_customers'))}</div><div class="sub">of revenue · top 10 customers ${fmtPct(conc('top_10'), 3)} (flat by construction)</div></div>
      </div>
      <div class="grid g2" style="margin-top:16px">
        ${chartCard('c-year', 'Annual P&amp;L', 'marts.sales_margin_pnl_year', `1998 is partial (orders end ${d.params.max_order_date}) and shown faded. Cost applies current partsupp cost to all history.`)}
        ${chartCard('c-month', 'Monthly net revenue', 'marts.sales_margin_pnl_month', `Partial month ${d.params.partial_order_month.slice(0, 7)} excluded. Use YoY rather than MoM: months differ in length.`)}
        ${chartCard('c-scope', 'Open-order backlog by scope', 'marts.order_backlog', `Always quote both. <b>post_cutoff_artifact</b> (${fmtPct(post.net_revenue / (pre.net_revenue + post.net_revenue))} of the headline) is a data-generator artifact, not aged unfulfilled orders.`)}
        ${chartCard('c-age', 'Genuine backlog ageing', 'marts.order_backlog · pre_cutoff', `Age measured to as-of date ${d.params.as_of_date}. No bucket older than 180 days exists in the data.`)}
        ${chartCard('c-region', 'Net revenue by supplier region × segment', 'marts.sales_margin_pnl', 'Supplier region, not customer region. The agents insist on naming which attribution is used.')}
        ${chartCard('c-conc', 'Customer revenue concentration', 'marts.customer_concentration_summary', 'Uniform synthetic customers. This does NOT demonstrate real diversification.')}
      </div>`;
    const years = d.pnl_year.map(r => Object.assign({}, r, { __dim: r.is_partial_year }));
    S.dashTables['c-year'] = d.pnl_year;
    Charts.bar($('#c-year'), { data: years, x: 'order_year', fmt: fmtMoney, tickFmt: fmtAxisMoney, series: [{ key: 'net_revenue', label: 'Net revenue' }, { key: 'estimated_supply_cost', label: 'Estimated supply cost' }, { key: 'gross_margin', label: 'Gross margin' }], catNote: r => r.is_partial_year ? 'partial year' : '' });
    const months = d.pnl_month.filter(r => !r.is_partial_month);
    S.dashTables['c-month'] = d.pnl_month;
    Charts.line($('#c-month'), { data: months, x: 'order_month', fmt: fmtMoney, tickFmt: fmtAxisMoney, series: [{ key: 'net_revenue', label: 'Net revenue' }, { key: 'net_revenue_after_returns', label: 'After returns' }], yMin: 0 });
    S.dashTables['c-scope'] = d.backlog_scope;
    Charts.hbar($('#c-scope'), { data: [pre, post].map(r => ({ label: r.backlog_scope === 'pre_cutoff' ? 'pre_cutoff (genuine)' : r.backlog_scope, value: r.net_revenue, color: r.backlog_scope === 'pre_cutoff' ? Charts.SERIES[0] : '#adb5bd', note: fmtInt(r.lines) + ' lines' })), fmt: fmtMoney, labelWidth: 170 });
    S.dashTables['c-age'] = d.backlog_age;
    Charts.bar($('#c-age'), { data: d.backlog_age, x: 'age_bucket', fmt: fmtMoney, tickFmt: fmtAxisMoney, tickFmt: fmtAxisMoney, series: [{ key: 'net_revenue', label: 'Backlog net revenue' }], xlabel: v => v + ' days', height: 220 });
    const segs = [...new Set(d.region_segment.map(r => r.market_segment))];
    const regions = [...new Set(d.region_segment.map(r => r.supplier_region))].map(rg => {
      const o = { region: rg }; d.region_segment.filter(r => r.supplier_region === rg).forEach(r => o[r.market_segment] = r.net_revenue); return o;
    });
    S.dashTables['c-region'] = d.region_segment;
    Charts.bar($('#c-region'), { data: regions, x: 'region', stacked: true, fmt: fmtMoney, tickFmt: fmtAxisMoney, tickFmt: fmtAxisMoney, series: segs.map(s => ({ key: s, label: s })) });
    const cm = [['top_10', 'Top 10 customers'], ['top_100', 'Top 100'], ['top_1000', 'Top 1,000'], ['top_decile_of_ordering_customers', 'Top 10% of ordering']];
    S.dashTables['c-conc'] = d.concentration;
    Charts.hbar($('#c-conc'), { data: cm.map(([k, l]) => ({ label: l, value: conc(k), note: (d.concentration.find(r => r.metric === k) || {}).description })), fmt: v => fmtPct(v, v < 0.01 ? 3 : 1), labelWidth: 170 });
  }

  function opsDash(d) {
    const inv = d.inventory, ot = d.ontime_overall;
    const avgShip = d.ontime_month.reduce((a, r) => a + r.avg_order_to_ship_days * r.lines, 0) / ot.lines;
    $('#dash').innerHTML = `
      <div class="grid g4">
        <div class="tile"><div class="lbl">On-time receipt rate</div><div class="val">${fmtPct(ot.on_time_rate, 2)}</div><div class="sub">${fmtInt(ot.late)} of ${fmtInt(ot.lines)} lines received after commit date</div></div>
        <div class="tile"><div class="lbl">Avg order → ship</div><div class="val">${avgShip.toFixed(1)} d</div><div class="sub">line-weighted, all months</div></div>
        <div class="tile"><div class="lbl">Inventory value</div><div class="val">${fmtMoney(inv.inventory_value)}</div><div class="sub">${fmtInt(inv.pairs)} part × supplier pairs</div></div>
        <div class="tile warn"><div class="lbl">Overstock (&gt;730 d cover)</div><div class="val">${fmtPct(inv.overstock_pairs / inv.pairs)}</div><div class="sub">of pairs. Doesn't discriminate (synthetic); use days_of_cover_pctile</div></div>
      </div>
      <div class="grid g2" style="margin-top:16px">
        ${chartCard('o-month', 'On-time receipt rate by order month', 'ops.delivery_performance', 'Recomputed from summed counts, never averaged rates. Flat by construction: no operational signal.')}
        ${chartCard('o-lead', 'Average lead times', 'ops.delivery_performance', 'Order→ship and ship→receipt days, line-weighted. Partial month excluded.')}
        ${chartCard('o-hist', 'Supplier on-time rate distribution', 'ops.supplier_delivery_scorecard', 'The spread matches binomial noise (sd 2.0 pts), so supplier ranks carry no real signal. Don\'t act on them.')}
        ${chartCard('o-mode', 'On-time rate by ship mode', 'ops.delivery_performance', 'Ship modes are statistically identical in this synthetic data.')}
        ${chartCard('o-inv', 'Inventory value by supplier region', 'ops.inventory_supply_coverage_supplier', 'Overstock share of value per region. Stock is far above demand everywhere.')}
        <div class="panel"><div class="chart-title"><h3>Inventory risk flags</h3><span class="src">ops.inventory_supply_coverage_supplier</span></div>
          <div id="o-flags"></div><p class="small muted" style="margin:8px 0 0">Stock risk is driven by the 1995-06-17 open flag, not window demand. "Open demand" is mostly the post-cutoff artifact.</p></div>
      </div>`;
    const months = d.ontime_month.filter(r => !r.is_partial_month);
    S.dashTables['o-month'] = d.ontime_month; S.dashTables['o-lead'] = d.ontime_month;
    Charts.line($('#o-month'), { data: months, x: 'order_month', fmt: v => fmtPct(v, 1), series: [{ key: 'on_time_rate', label: 'On-time rate' }], yMin: 0 });
    Charts.line($('#o-lead'), { data: months, x: 'order_month', fmt: v => v.toFixed(1) + ' d', series: [{ key: 'avg_order_to_ship_days', label: 'Order → ship' }, { key: 'avg_ship_to_receipt_days', label: 'Ship → receipt' }], yMin: 0 });
    S.dashTables['o-hist'] = d.supplier_hist;
    Charts.bar($('#o-hist'), { data: d.supplier_hist, x: 'pct', fmt: fmtInt, series: [{ key: 'suppliers', label: 'Suppliers' }], xlabel: v => v + '%' });
    S.dashTables['o-mode'] = d.ontime_shipmode;
    Charts.hbar($('#o-mode'), { data: d.ontime_shipmode.map(r => ({ label: r.ship_mode, value: r.on_time_rate, note: fmtInt(r.lines) + ' lines' })), fmt: v => fmtPct(v, 2), labelWidth: 90 });
    S.dashTables['o-inv'] = d.inventory_region;
    Charts.bar($('#o-inv'), { data: d.inventory_region.map(r => ({ region: r.supplier_region, overstock: r.overstock_value, other: r.inventory_value - r.overstock_value })), x: 'region', stacked: true, fmt: fmtMoney, tickFmt: fmtAxisMoney,
      series: [{ key: 'overstock', label: 'Overstock value' }, { key: 'other', label: 'Other inventory value' }] });
    Charts.hbar($('#o-flags'), { data: [['Overstock', inv.overstock_pairs], ['No demand in window', inv.no_demand_pairs], ['Slow moving', inv.slow_moving_pairs], ['Stock risk', inv.stock_risk_pairs]]
      .map(([l, v]) => ({ label: l, value: v, note: fmtPct(v / inv.pairs, 2) + ' of pairs' })), fmt: fmtInt, labelWidth: 160 });
  }

  // ================================================================ EXPLORER
  const EXAMPLES = {
    release: [
      ['Release contents', 'SELECT * FROM release_info ORDER BY product;'],
      ['Annual P&L', 'SELECT order_year, is_partial_year, order_count, net_revenue, gross_margin, gross_margin_pct\nFROM marts.sales_margin_pnl_year ORDER BY order_year;'],
      ['Backlog by scope', 'SELECT backlog_scope, sum(backlog_lines) AS lines, sum(backlog_net_revenue) AS net_revenue\nFROM marts.order_backlog GROUP BY 1 ORDER BY 1;'],
      ['Cross-product join', '-- one consistent core for every product in the release\nSELECT s.supplier_region,\n       sum(s.line_count) AS lines,\n       1 - sum(s.late_receipt_lines) / sum(s.line_count) AS on_time_rate,\n       any_value(i.inv) AS inventory_value\nFROM ops.supplier_delivery_scorecard s\nJOIN (SELECT supplier_region, sum(inventory_value) inv FROM ops.inventory_supply_coverage_supplier GROUP BY 1) i USING (supplier_region)\nGROUP BY 1 ORDER BY 1;'],
      ['Top 10 customers', 'SELECT customer_key, customer_nation, market_segment, net_revenue, revenue_share, customer_acctbal, is_negative_balance\nFROM marts.customer_revenue_total ORDER BY revenue_rank LIMIT 10;'],
      ['Margin by region × segment', 'SELECT supplier_region, market_segment, sum(net_revenue) AS net_revenue,\n       sum(gross_margin) / nullif(sum(net_revenue), 0) AS margin_pct\nFROM marts.sales_margin_pnl GROUP BY ALL ORDER BY 1, 2;'],
      ['Reference parameters', 'SELECT * FROM core.ref_parameters;'],
    ],
  };
  async function pageExplorer() {
    const sys = S.sys, E = S.explorer;
    const targets = [['release', `Release ${sys.current_release || ''} (all products, one snapshot)`]].concat(
      sys.build_order.flatMap(n => sys.products[n].versions.slice().reverse().map(v => [`${n}@${v.version}`, `${n} @ ${v.version}${v.status === 'current' ? ' (current)' : ' (' + v.status + ')'}`])));
    main.innerHTML = `<div class="page-head"><div><h1>SQL explorer</h1>
      <p>Query any published product version, or the whole current release, through <code>dp.connect</code> / <code>dp.connect_release</code>. Connections are read-only and in-memory, with file access disabled. Results are capped at 500 rows and queries time out after 30s.</p></div></div>
      <div class="explorer">
        <div class="panel" style="padding:10px"><div class="tree" id="tree"><span class="spinner"></span></div></div>
        <div class="stack" style="min-width:0">
          <div class="panel">
            <div class="row" style="margin-bottom:10px"><select id="target">${targets.map(([v, l]) => `<option value="${v}" ${v === E.target ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select>
              <span class="muted small" id="examples-lbl">Examples:</span><span class="row" id="examples" style="gap:6px"></span></div>
            <textarea class="sql" id="sql" spellcheck="false"></textarea>
            <div class="spread" style="margin-top:10px"><span class="muted small">⌘/Ctrl + Enter to run</span>
              <div class="row"><button id="csv" disabled>Download CSV</button><button class="primary" id="run">▶ Run query</button></div></div>
          </div>
          <div class="panel" id="result"><div class="empty">Run a query to see results.</div></div>
        </div>
      </div>`;
    const sqlBox = $('#sql');
    const setExamples = () => {
      const ex = E.target === 'release' ? EXAMPLES.release : productExamples(E.target);
      $('#examples').innerHTML = ex.map((x, i) => `<button class="chip" data-i="${i}">${esc(x[0])}</button>`).join('');
      $$('#examples .chip').forEach(c => c.onclick = () => { sqlBox.value = ex[+c.dataset.i][1]; E.sql = sqlBox.value; run(); });
      if (!E.sql) { sqlBox.value = ex[0][1]; E.sql = sqlBox.value; }
    };
    sqlBox.value = E.sql;
    sqlBox.oninput = () => E.sql = sqlBox.value;
    sqlBox.onkeydown = e => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') { e.preventDefault(); run(); }
      if (e.key === 'Tab') { e.preventDefault(); const s = sqlBox.selectionStart; sqlBox.setRangeText('  ', s, sqlBox.selectionEnd, 'end'); }
    };
    $('#target').onchange = e => { E.target = e.target.value; E.sql = ''; E.result = null; setExamples(); loadTree(); $('#result').innerHTML = '<div class="empty">Run a query to see results.</div>'; $('#csv').disabled = true; };
    $('#run').onclick = run;
    $('#csv').onclick = () => {
      const r = E.result; if (!r) return;
      const q = v => v == null ? '' : /[",\n]/.test(String(v)) ? '"' + String(v).replace(/"/g, '""') + '"' : String(v);
      const blob = new Blob([[r.columns.map(q).join(','), ...r.rows.map(row => row.map(q).join(','))].join('\n')], { type: 'text/csv' });
      const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'query_result.csv'; a.click();
    };
    setExamples(); loadTree();
    if (E.result) renderResult(E.result);

    async function run() {
      const b = $('#run'); b.disabled = true; b.innerHTML = '<span class="spinner"></span> Running';
      $('#result').innerHTML = '<div class="empty"><span class="spinner"></span> Running…</div>';
      try { E.result = await api('/api/query', { target: E.target, sql: sqlBox.value, limit: 500 }); renderResult(E.result); }
      catch (e) { $('#result').innerHTML = `<div class="err">${esc(e.message)}</div>`; $('#csv').disabled = true; }
      b.disabled = false; b.innerHTML = '▶ Run query';
    }
    function renderResult(r) {
      $('#csv').disabled = !r.columns.length;
      if (!r.columns.length) { $('#result').innerHTML = '<div class="empty">Statement executed (no result set).</div>'; return; }
      $('#result').innerHTML = `<div class="spread" style="margin-bottom:8px"><span class="small muted">${r.rows.length.toLocaleString()} row(s)${r.truncated ? ` (truncated at ${r.limit})` : ''} · ${r.elapsed_ms} ms · <span class="mono">${esc(r.target)}</span></span></div>
        <div class="scroll"><table class="t"><thead><tr>${r.columns.map((c, i) => `<th class="${/INT|DECIMAL|DOUBLE|FLOAT/.test(r.types[i]) ? 'num' : ''}" title="${esc(r.types[i])}">${esc(c)}</th>`).join('')}</tr></thead><tbody>
        ${r.rows.map(row => '<tr>' + row.map((v, i) => `<td class="${typeof v === 'number' ? 'num' : ''}">${fmtCell(v, r.types[i])}</td>`).join('') + '</tr>').join('')}</tbody></table></div>`;
    }
    async function loadTree() {
      const t = E.target, tree = $('#tree');
      tree.innerHTML = '<span class="spinner"></span>';
      try {
        const sc = S.schema[t] || (S.schema[t] = await api('/api/schema?target=' + encodeURIComponent(t)));
        if (E.target !== t) return;
        const groups = {};
        sc.tables.forEach(x => (groups[x.product] = groups[x.product] || []).push(x));
        tree.innerHTML = Object.entries(groups).map(([p, ts]) => `<div class="grp">${esc(p)}</div>` + ts.map(x => `
          <div class="tblwrap"><div class="tbl" data-q="${esc(x.schema + '.' + x.name)}"><span class="nm" title="${esc(x.schema + '.' + x.name)}">${esc(x.schema)}.<b>${esc(x.name)}</b></span><span class="muted small">${x.rows != null ? fmtInt(x.rows) : x.columns.length + ' cols'}</span></div>
          <div class="cols" style="display:none">${x.columns.map(c => `<div><span>${esc(c.name)}</span><span>${esc(c.type.replace(/\(.*\)/, ''))}</span></div>`).join('')}</div></div>`).join('')).join('');
        $$('.tbl', tree).forEach(el => {
          el.onclick = () => { const c = el.nextElementSibling; c.style.display = c.style.display === 'none' ? 'block' : 'none'; };
          el.ondblclick = () => { sqlBox.value = `SELECT * FROM ${el.dataset.q} LIMIT 100;`; E.sql = sqlBox.value; run(); };
        });
        tree.insertAdjacentHTML('afterbegin', '<div class="small muted" style="padding:2px 8px 4px">Click a table for columns, double-click to preview</div>');
      } catch (e) { tree.innerHTML = `<div class="err">${esc(e.message)}</div>`; }
    }
  }
  function productExamples(target) {
    const [p, v] = target.split('@'), prod = S.sys.products[p], ver = prod.versions.find(x => x.version === v);
    const tables = Object.keys(ver.row_counts || {});
    const ex = tables.slice(0, 5).map(t => [t.split('.')[1], `SELECT * FROM ${t} LIMIT 100;`]);
    ex.unshift(['Row counts', tables.map(t => `SELECT '${t}' AS table_name, count(*) AS rows FROM ${t}`).join('\nUNION ALL ') + ';']);
    if (Object.keys(ver.upstream || {}).length) {
      const [d] = Object.keys(ver.upstream);
      ex.push([`Pinned upstream (${d})`, `-- the upstream this version was built on is attached read-only as up_${d}\nSELECT table_schema, table_name FROM information_schema.tables WHERE table_catalog = 'up_${d}';`]);
    }
    return ex;
  }

  // ================================================================ DOCS
  function resolveDoc(base, href) {
    href = href.split('#')[0]; if (!href.endsWith('.md')) return null;
    const parts = base.split('/').slice(0, -1);
    href.split('/').forEach(seg => { if (seg === '..') parts.pop(); else if (seg !== '.') parts.push(seg); });
    const p = parts.join('/');
    return S.sys.docs.includes(p) ? p : null;
  }
  function pageDocs(path) {
    const docs = S.sys.docs;
    path = path || 'docs/README.md';
    const groups = {};
    docs.forEach(d => { const g = d.split('/').slice(0, -1).join('/'); (groups[g] = groups[g] || []).push(d); });
    main.innerHTML = `<div class="page-head"><div><h1>Docs &amp; contracts</h1>
      <p>Everything the agents wrote: user documentation, per-product contracts from the data engineer, requirements from the analysts, and the analyst's profile and validation record.</p></div></div>
      <div class="docs"><div class="panel doclist" style="padding:8px">${Object.entries(groups).map(([g, ds]) => `<div class="grp">${esc(g)}</div>` +
        ds.map(d => `<a href="#docs/${encodeURIComponent(d)}" class="${d === path ? 'on' : ''}">${esc(d.split('/').pop())}</a>`).join('')).join('')}</div>
      <div class="panel"><div id="doc" class="md"><span class="spinner"></span></div></div></div>`;
    api('/api/doc?path=' + encodeURIComponent(path)).then(d => {
      $('#doc').innerHTML = `<div class="small muted mono" style="margin-bottom:10px">${esc(path)}</div>` + MD.render(d.text, { resolve: h => resolveDoc(path, h) });
    }).catch(e => $('#doc').innerHTML = `<div class="err">${esc(e.message)}</div>`);
  }

  // ================================================================ NEW REQUIREMENTS (requirements.js)
  async function refreshSystem() {   // a squad changed the store: drop everything cached from it
    S.sys = await api('/api/system'); S.dash = null; S.schema = {}; foot();
  }
  function foot() {
    const rel = S.sys.releases.find(r => r.current);
    $('#foot').innerHTML = `<span class="dot"></span>live · release ${rel ? rel.id : '–'}<br>${Object.keys(S.sys.products).length} products · ${S.sys.agents_enabled ? 'demo copy, squads can be launched' : 'read-only'}`;
  }
  const reqs = Requirements({ $, $$, esc, api, badge, squadBadge, S, main, resolveDoc, fmtTime, refreshSystem, SQUAD_HEX });

  // ================================================================ ROUTER
  function route() {
    const h = decodeURIComponent(location.hash.slice(1)) || 'overview';
    const [page, ...rest] = h.split('/'); const arg = rest.join('/');
    $$('nav.side a').forEach(a => a.classList.toggle('active', a.dataset.page === page));
    if (page !== 'products' || !arg) { if ($('#drawer').classList.contains('open') && page !== 'products') { S.onDrawerClose = null; closeDrawer(); } }
    if (page === 'products' && arg && $('#main [data-p]')) return showProduct(arg);   // already on the page: just open the drawer
    window.scrollTo(0, 0);
    ({ overview: pageOverview, requirements: () => reqs.page(arg), agents: pageAgents, products: () => pageProducts(arg), lineage: pageLineage, release: pageRelease,
       dashboards: pageDashboards, explorer: pageExplorer, docs: () => pageDocs(arg) }[page] || pageOverview)();
  }

  api('/api/system').then(sys => {
    S.sys = sys;
    foot();
    window.addEventListener('hashchange', route);
    route();
  }).catch(e => { main.innerHTML = `<div class="err">Could not load /api/system: ${esc(e.message)}</div>`; $('#foot').innerHTML = '<span class="dot" style="background:#fa5252"></span>offline'; });
})();
