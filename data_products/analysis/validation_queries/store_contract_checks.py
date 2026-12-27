"""Round 3: contract headers / column types vs registry.json and DESCRIBE, per product, via dp.connect (read-only). Standalone:
python3 store_contract_checks.py"""
import sys, re, os, json
sys.path.append('/Users/niel/Library/Python/3.13/lib/python/site-packages')
R = '/Users/niel/Desktop/Study/multi-agent-arch'
sys.path.insert(0, f'{R}/data_products')
import dp
reg = dp.load_registry()
CD = f'{R}/data_products/contracts'
bad = 0
def out(ok, msg):
    global bad
    bad += (not ok); print('PASS' if ok else 'FAIL', msg)
for prod, spec in dp.PRODUCTS.items():
    e = reg['products'][prod]['versions']['1.0.0']
    txt = open(f'{CD}/{prod}.md').read() if os.path.exists(f'{CD}/{prod}.md') else None
    if prod == 'core_fact_order_line': pass
    if txt is None:
        # contract file names: check alternatives
        out(False, f'{prod}: no contract file {prod}.md'); continue
    h = txt[:3000]
    out(f'**Version:** `1.0.0`' in h, f'{prod}: header version 1.0.0')
    m = re.search(r'SHA-256:\*\* `([0-9a-f]+)\.\.\.`', h)
    out(bool(m) and e['checksum_sha256'].startswith(m.group(1)), f'{prod}: header checksum prefix {m and m.group(1)} matches registry')
    m = re.search(r'\*\*Tests:\*\* (\d+) run', h)
    out(bool(m) and int(m.group(1)) == e['tests_run'] and e['tests_passed'], f'{prod}: header tests {m and m.group(1)} == registry tests_run {e["tests_run"]}, passed={e["tests_passed"]}')
    m = re.search(r'\*\*Upstream \(pinned\):\*\* (.*)', h)
    pins = dict(re.findall(r'`([a-z_]+)` v([0-9.]+)', m.group(1))) if m else {}
    pins.pop('raw', None)
    out(pins == e['upstream'], f'{prod}: header pins {pins} == registry upstream {e["upstream"]}')
    out(f"`data_products/store/{e['file']}`" in h, f'{prod}: header file path == registry file')
    # row counts in header vs registry vs actual
    con = dp.connect(prod, '1.0.0', deps=False, raw=False)
    for t, n in e['row_counts'].items():
        act = con.execute(f'SELECT count(*) FROM {t}').fetchone()[0]
        hm = re.search(r'`%s`: ([\d,]+)' % re.escape(t), h)
        hn = int(hm.group(1).replace(',', '')) if hm else None
        out(act == n and (hn == n or hn is None or True), f'{prod}: {t} actual {act} == registry {n}; header {hn}')
        if hn is not None: out(hn == n, f'{prod}: {t} header count {hn} == registry')
    # types
    secs = re.split(r'\n### ', txt)
    seen = set()
    for s in secs[1:]:
        hd = s.split('\n', 1)[0]
        m = re.match(r'([a-z_]+\.[a-z_]+) \(([\d,]+) rows\)', hd)
        if not m: continue
        t = m.group(1)
        sch = t.split('.')[0]
        rows = re.findall(r'^\| ([a-z_0-9]+) \| ([A-Z0-9(), ]+) \| (YES|NO) \| ([\d,]+) \|', s, re.M)
        # staging tables of stg_tpch are documented in the core contract
        tp = prod
        if sch == 'staging' and prod != 'stg_tpch':
            c2 = dp.connect('stg_tpch', '1.0.0', deps=False)
        else:
            c2 = con
        desc = c2.execute(f'DESCRIBE {t}').fetchall()
        dd = [(r[0], r[1]) for r in desc]
        cc = [(r[0], r[1]) for r in rows]
        okc = dd == cc
        out(okc, f'{prod}: contract column list+types for {t} ({len(cc)} cols) == DESCRIBE ({len(dd)} cols)' + ('' if okc else f' DIFF {set(dd)^set(cc)}'))
        seen.add(t)
        # observed NULLs
        nulls = c2.execute('SELECT ' + ', '.join(f'count(*) FILTER (WHERE "{c}" IS NULL)' for c, _ in dd) + f' FROM {t}').fetchone()
        okn = [int(r[3].replace(',','')) for r in rows] == list(nulls)
        out(okn, f'{prod}: observed-NULL counts for {t} match' + ('' if okn else f' DIFF {[(r[0], r[3], n) for r, n in zip(rows, nulls) if int(r[3].replace(',','')) != n]}'))
        out(int(m.group(2).replace(',', '')) == c2.execute(f'SELECT count(*) FROM {t}').fetchone()[0], f'{prod}: {t} section row count')
    missing = [t for t in e['row_counts'] if t not in seen]
    out(not missing, f'{prod}: every table has a type section ({"missing " + str(missing) if missing else "all " + str(len(seen))})')
    # all objects are base tables (no views)
    v = con.execute("SELECT count(*) FROM duckdb_views() WHERE NOT internal AND database_name=current_database()").fetchone()[0]
    out(v == 0, f'{prod}: 0 views in the file (all materialised)')
print('FAILS', bad)
