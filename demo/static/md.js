// Minimal markdown renderer for the project's docs: headings, paragraphs, lists, tables, fenced code, quotes, inline marks.
(function () {
  const esc = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

  function inline(s, ctx) {
    const codes = [];
    s = s.replace(/`([^`]+)`/g, (_, c) => { codes.push(c); return `\u0000${codes.length - 1}\u0000`; });
    s = esc(s);
    s = s.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_, txt, href) => {
      if (/^https?:/.test(href)) return `<a href="${href}" target="_blank" rel="noopener">${txt}</a>`;
      const resolved = ctx && ctx.resolve ? ctx.resolve(href) : null;
      return resolved ? `<a href="#docs/${encodeURIComponent(resolved)}">${txt}</a>` : `<span title="${esc(href)}">${txt}</span>`;
    });
    s = s.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>').replace(/(^|[^*\w])\*([^*\n]+)\*(?!\w)/g, '$1<em>$2</em>');
    return s.replace(/\u0000(\d+)\u0000/g, (_, i) => `<code>${esc(codes[+i])}</code>`);
  }

  function render(src, ctx) {
    const lines = src.replace(/\r/g, '').split('\n');
    let out = '', i = 0;
    const isTableSep = l => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(l);
    const cells = l => l.trim().replace(/^\|/, '').replace(/\|$/, '').split(/(?<!\\)\|/).map(c => c.trim());
    while (i < lines.length) {
      const l = lines[i];
      if (/^```/.test(l)) {
        const lang = l.slice(3).trim(); const buf = []; i++;
        while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++]);
        i++;
        out += `<pre data-lang="${esc(lang)}"><code>${esc(buf.join('\n'))}</code></pre>`;
        continue;
      }
      const h = l.match(/^(#{1,6})\s+(.*)$/);
      if (h) { out += `<h${h[1].length}>${inline(h[2], ctx)}</h${h[1].length}>`; i++; continue; }
      if (/^\s*\|/.test(l) && i + 1 < lines.length && isTableSep(lines[i + 1])) {
        const head = cells(l); i += 2;
        let t = '<table><thead><tr>' + head.map(c => `<th>${inline(c, ctx)}</th>`).join('') + '</tr></thead><tbody>';
        while (i < lines.length && /^\s*\|/.test(lines[i])) { t += '<tr>' + cells(lines[i]).map(c => `<td>${inline(c, ctx)}</td>`).join('') + '</tr>'; i++; }
        out += t + '</tbody></table>'; continue;
      }
      if (/^\s*([-*]|\d+\.)\s+/.test(l)) {
        const ordered = /^\s*\d+\./.test(l); const items = [];
        while (i < lines.length && (/^\s*([-*]|\d+\.)\s+/.test(lines[i]) || (/^\s{2,}\S/.test(lines[i]) && items.length))) {
          const m = lines[i].match(/^(\s*)([-*]|\d+\.)\s+(.*)$/);
          if (m) items.push({ depth: m[1].length >= 2 ? 1 : 0, text: m[3] }); else items[items.length - 1].text += ' ' + lines[i].trim();
          i++;
        }
        const tag = ordered ? 'ol' : 'ul'; let html = `<${tag}>`, open = false;
        items.forEach((it, k) => {
          if (it.depth && !open) { html = html.replace(/<\/li>$/, ''); html += '<ul>'; open = true; }
          if (!it.depth && open) { html += '</ul></li>'; open = false; }
          html += `<li>${inline(it.text, ctx)}</li>`;
        });
        if (open) html += '</ul></li>';
        out += html + `</${tag}>`; continue;
      }
      if (/^>\s?/.test(l)) {
        const buf = []; while (i < lines.length && /^>\s?/.test(lines[i])) buf.push(lines[i++].replace(/^>\s?/, ''));
        out += `<blockquote>${inline(buf.join(' '), ctx)}</blockquote>`; continue;
      }
      if (/^\s*(---|\*\*\*)\s*$/.test(l)) { out += '<hr>'; i++; continue; }
      if (!l.trim()) { i++; continue; }
      const buf = [];
      while (i < lines.length && lines[i].trim() && !/^(#{1,6}\s|```|\s*\||\s*([-*]|\d+\.)\s+|>)/.test(lines[i])) buf.push(lines[i++]);
      if (!buf.length) buf.push(lines[i++]);
      out += `<p>${inline(buf.join(' '), ctx)}</p>`;
    }
    return out;
  }
  window.MD = { render };
})();
