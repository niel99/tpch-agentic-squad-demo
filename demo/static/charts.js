// Small SVG chart kit: line (crosshair tooltip), vertical bar (grouped / stacked, per-bar tooltip), horizontal bar.
// Colors: validated default categorical slots (fixed order, never cycled); text uses text inks, not series colors.
(function () {
  const SERIES = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647'];
  const NS = 'http://www.w3.org/2000/svg';
  const el = (tag, attrs = {}, parent) => {
    const n = document.createElementNS(NS, tag);
    for (const k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  };

  function niceTicks(min, max, count = 5) {
    if (min === max) { max = min + 1; }
    const span = max - min, step0 = span / count, mag = Math.pow(10, Math.floor(Math.log10(step0)));
    const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => span / s <= count) || 10 * mag;
    const lo = Math.floor(min / step) * step, hi = Math.ceil(max / step) * step, out = [];
    for (let v = lo; v <= hi + step / 2; v += step) out.push(+v.toFixed(10));
    return out;
  }

  function frame(container, opts) {
    container.innerHTML = '';
    container.classList.add('chart');
    const W = opts.width || 640, H = opts.height || 260;
    const m = Object.assign({ t: 10, r: 14, b: 28, l: 60 }, opts.margin || {});
    const svg = el('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': opts.label || 'chart' }, container);
    const tip = document.createElement('div'); tip.className = 'tip'; container.appendChild(tip);
    return { svg, tip, W, H, m, iw: W - m.l - m.r, ih: H - m.t - m.b };
  }

  function showTip(f, container, html, xSvg, ySvg) {
    const r = f.svg.getBoundingClientRect(), k = r.width / f.W;
    f.tip.innerHTML = html;
    f.tip.style.left = (xSvg * k) + 'px';
    f.tip.style.top = (ySvg * k) + 'px';
    f.tip.style.opacity = 1;
  }
  const hideTip = f => { f.tip.style.opacity = 0; };

  function yAxis(f, ticks, y, fmt) {
    const g = el('g', { class: 'grid' }, f.svg), a = el('g', { class: 'axis' }, f.svg);
    ticks.forEach(t => {
      el('line', { x1: f.m.l, x2: f.m.l + f.iw, y1: y(t), y2: y(t), 'stroke-width': 1 }, g);
      const tx = el('text', { x: f.m.l - 8, y: y(t) + 4, 'text-anchor': 'end' }, a); tx.textContent = fmt(t);
    });
  }

  function legend(container, series) {
    if (series.length < 2) return;
    const d = document.createElement('div'); d.className = 'legend';
    d.innerHTML = series.map((s, i) => `<span><i style="background:${s.color || SERIES[i]}"></i>${s.label}</span>`).join('');
    container.appendChild(d);
  }

  // ---- line chart: data [{x: Date|string, ...}], series [{key,label,color?}] ----
  function line(container, { data, x, series, fmt = v => v, tickFmt, xfmt, yMin, height, label, marks }) {
    const f = frame(container, { height, label });
    const xs = data.map(d => new Date(d[x]).getTime());
    const vals = data.flatMap(d => series.map(s => d[s.key])).filter(v => v != null && isFinite(v));
    let lo = Math.min(...vals), hi = Math.max(...vals);
    if (yMin !== undefined) lo = Math.min(yMin, lo);
    else { const pad = (hi - lo) * 0.08 || Math.abs(hi) * 0.05 || 1; lo -= pad; hi += pad; }
    const ticks = niceTicks(lo, hi, 5);
    const x0 = Math.min(...xs), x1 = Math.max(...xs);
    const X = v => f.m.l + (x1 === x0 ? f.iw / 2 : (v - x0) / (x1 - x0) * f.iw);
    const Y = v => f.m.t + f.ih - (v - ticks[0]) / (ticks[ticks.length - 1] - ticks[0]) * f.ih;
    yAxis(f, ticks, Y, tickFmt || fmt);
    // x ticks: each January (or ~6 evenly spaced)
    const a = el('g', { class: 'axis' }, f.svg);
    const xf = xfmt || (t => new Date(t).getUTCFullYear());
    let lastLabel = null;
    xs.forEach(t => {
      const d = new Date(t);
      if (d.getUTCMonth() === 0 && xf(t) !== lastLabel) {
        const tx = el('text', { x: X(t), y: f.H - 8, 'text-anchor': 'middle' }, a); tx.textContent = xf(t); lastLabel = xf(t);
      }
    });
    (marks || []).forEach(mk => {   // shaded spans e.g. partial periods
      const sx = X(new Date(mk.from).getTime()), ex = X(new Date(mk.to).getTime());
      el('rect', { x: Math.min(sx, ex) - 3, y: f.m.t, width: Math.abs(ex - sx) + 6, height: f.ih, fill: '#f1f3f5' }, f.svg);
      const tx = el('text', { x: ex, y: f.m.t + 10, 'text-anchor': 'end', 'font-size': 10, fill: '#7b8293' }, f.svg); tx.textContent = mk.label;
    });
    series.forEach((s, i) => {
      let dStr = '', pen = false;
      data.forEach((d, k) => {
        const v = d[s.key];
        if (v == null || !isFinite(v)) { pen = false; return; }
        dStr += (pen ? 'L' : 'M') + X(xs[k]).toFixed(1) + ' ' + Y(v).toFixed(1); pen = true;
      });
      el('path', { d: dStr, fill: 'none', stroke: s.color || SERIES[i], 'stroke-width': 2, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }, f.svg);
    });
    const cross = el('line', { y1: f.m.t, y2: f.m.t + f.ih, stroke: '#9aa1b0', 'stroke-width': 1, 'stroke-dasharray': '3 3', opacity: 0 }, f.svg);
    const dots = series.map((s, i) => el('circle', { r: 4.5, fill: s.color || SERIES[i], stroke: '#fff', 'stroke-width': 2, opacity: 0 }, f.svg));
    const hit = el('rect', { x: f.m.l, y: f.m.t, width: f.iw, height: f.ih, fill: 'transparent' }, f.svg);
    hit.addEventListener('mousemove', ev => {
      const r = f.svg.getBoundingClientRect(), px = (ev.clientX - r.left) * f.W / r.width;
      let k = 0, best = Infinity; xs.forEach((t, j) => { const dd = Math.abs(X(t) - px); if (dd < best) { best = dd; k = j; } });
      const cx = X(xs[k]); cross.setAttribute('x1', cx); cross.setAttribute('x2', cx); cross.setAttribute('opacity', 1);
      let topY = f.m.t + f.ih;
      dots.forEach((dt, i) => {
        const v = data[k][series[i].key];
        if (v == null || !isFinite(v)) { dt.setAttribute('opacity', 0); return; }
        dt.setAttribute('cx', cx); dt.setAttribute('cy', Y(v)); dt.setAttribute('opacity', 1); topY = Math.min(topY, Y(v));
      });
      const head = (xfmt ? xfmt(xs[k]) : new Date(xs[k]).toISOString().slice(0, 7)) + (data[k].__note ? ` · ${data[k].__note}` : '');
      showTip(f, container, `<b>${head}</b><br>` + series.map((s, i) =>
        `<span style="color:${s.color || SERIES[i]}">●</span> ${s.label}: ${data[k][s.key] == null ? 'n/a' : fmt(data[k][s.key])}`).join('<br>'), cx, topY - 6);
    });
    hit.addEventListener('mouseleave', () => { hideTip(f); cross.setAttribute('opacity', 0); dots.forEach(d => d.setAttribute('opacity', 0)); });
    legend(container, series);
  }

  // rounded-top bar path anchored to baseline
  function barPath(x, y, w, h, r = 4) {
    if (h <= 0.5) return '';
    r = Math.min(r, w / 2, h);
    return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
  }

  // ---- vertical bars: data [{cat, ...}], series [{key,label}], stacked? ----
  function bar(container, { data, x, series, fmt = v => v, tickFmt, stacked = false, height, label, xlabel, catNote }) {
    const f = frame(container, { height, label });
    const totals = data.map(d => stacked ? series.reduce((a, s) => a + (+d[s.key] || 0), 0) : Math.max(...series.map(s => +d[s.key] || 0)));
    const ticks = niceTicks(0, Math.max(...totals) * 1.05, 5);
    const Y = v => f.m.t + f.ih - v / ticks[ticks.length - 1] * f.ih;
    yAxis(f, ticks, Y, tickFmt || fmt);
    const band = f.iw / data.length, inner = band * 0.72, gap = 2;
    const a = el('g', { class: 'axis' }, f.svg);
    const every = Math.ceil(data.length / 14);
    data.forEach((d, k) => {
      const bx = f.m.l + k * band + (band - inner) / 2;
      if (k % every === 0) { const tx = el('text', { x: bx + inner / 2, y: f.H - 8, 'text-anchor': 'middle' }, a); tx.textContent = xlabel ? xlabel(d[x]) : d[x]; }
      let acc = 0;
      series.forEach((s, i) => {
        const v = +d[s.key] || 0, color = s.color || SERIES[i];
        let px, py, pw, ph;
        if (stacked) { py = Y(acc + v); ph = Y(acc) - Y(acc + v) - (acc > 0 ? gap : 0); px = bx; pw = inner; acc += v; }
        else { pw = (inner - gap * (series.length - 1)) / series.length; px = bx + i * (pw + gap); py = Y(v); ph = Y(0) - Y(v); }
        const isTop = !stacked || i === series.length - 1 || series.slice(i + 1).every(t => !(+d[t.key]));
        const p = el('path', { d: isTop ? barPath(px, py, pw, ph) : `M${px},${py}h${pw}v${Math.max(ph, 0)}h${-pw}Z`, fill: color }, f.svg);
        p.style.opacity = d.__dim ? .45 : 1;
      });
      const hit = el('rect', { x: f.m.l + k * band, y: f.m.t, width: band, height: f.ih, fill: 'transparent' }, f.svg);
      hit.addEventListener('mousemove', () => {
        showTip(f, container, `<b>${xlabel ? xlabel(d[x]) : d[x]}${catNote && catNote(d) ? ' · ' + catNote(d) : ''}</b><br>` + series.map((s, i) =>
          `<span style="color:${s.color || SERIES[i]}">●</span> ${s.label}: ${fmt(+d[s.key] || 0)}`).join('<br>') +
          (stacked && series.length > 1 ? `<br>Total: ${fmt(totals[k])}` : ''), bx + inner / 2, Y(totals[k]) - 6);
        hit.setAttribute('fill', 'rgba(59,91,219,.05)');
      });
      hit.addEventListener('mouseleave', () => { hideTip(f); hit.setAttribute('fill', 'transparent'); });
    });
    legend(container, series);
  }

  // ---- horizontal bars: data [{label, value, note?}] ----
  function hbar(container, { data, fmt = v => v, color = SERIES[0], label, labelWidth = 150 }) {
    const rowH = 30, H = data.length * rowH + 16;
    const f = frame(container, { height: H, label, margin: { t: 6, r: 90, b: 10, l: labelWidth } });
    const max = Math.max(...data.map(d => d.value)) || 1;
    data.forEach((d, k) => {
      const y = f.m.t + k * rowH, w = d.value / max * f.iw, bh = 16;
      const t = el('text', { x: f.m.l - 10, y: y + rowH / 2 + 4, 'text-anchor': 'end', 'font-size': 12, fill: '#4a5160' }, f.svg); t.textContent = d.label;
      if (w > 0.5) el('path', { d: `M${f.m.l},${y + (rowH - bh) / 2}H${f.m.l + w - 4}Q${f.m.l + w},${y + (rowH - bh) / 2} ${f.m.l + w},${y + (rowH - bh) / 2 + 4}V${y + (rowH + bh) / 2 - 4}Q${f.m.l + w},${y + (rowH + bh) / 2} ${f.m.l + w - 4},${y + (rowH + bh) / 2}H${f.m.l}Z`, fill: d.color || color }, f.svg);
      const v = el('text', { x: f.m.l + w + 8, y: y + rowH / 2 + 4, 'font-size': 12, fill: '#171a21', 'font-weight': 600 }, f.svg); v.textContent = fmt(d.value);
      const hit = el('rect', { x: 0, y, width: f.W, height: rowH, fill: 'transparent' }, f.svg);
      hit.addEventListener('mousemove', () => showTip(f, container, `<b>${d.label}</b><br>${fmt(d.value)}${d.note ? '<br>' + d.note : ''}`, f.m.l + w / 2, y));
      hit.addEventListener('mouseleave', () => hideTip(f));
    });
  }

  window.Charts = { line, bar, hbar, SERIES };
})();
