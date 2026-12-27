#!/usr/bin/env python3
"""Demo frontend server for the multi-agent data product system.

Serves demo/static/ and a small JSON API over data_products/dp.py. Everything here is READ-ONLY:
it reads the registry, manifests, agent definitions and docs, opens product files through dp.connect /
dp.connect_release (read-only attaches), and can re-run tests and checksum verification (which only read).
It never builds, promotes, deprecates or cuts a release: those state changes belong to the owning squads' agents.

Run:  python3 demo/server.py [--port 8765]   then open http://127.0.0.1:8765
"""
import sys, os, re, json, glob, time, decimal, datetime, threading, argparse, traceback
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DP_DIR = os.path.join(ROOT, 'data_products')
STATIC = os.path.join(HERE, 'static')
sys.path.insert(0, DP_DIR)
import dp  # noqa: E402  (adds the duckdb site-packages path itself)

DOC_DIRS = ['docs', 'data_products/contracts', 'data_products/requirements', 'data_products/analysis']
QUERY_TIMEOUT_S = 30
MAX_ROWS = 2000
MIME = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
        '.svg': 'image/svg+xml', '.png': 'image/png', '.ico': 'image/x-icon'}


# ---- helpers ------------------------------------------------------------------------------------------------------------
def _json_default(o):
    if isinstance(o, decimal.Decimal):
        return float(o)
    if isinstance(o, (datetime.date, datetime.datetime, datetime.time)):
        return o.isoformat()
    if isinstance(o, (bytes, bytearray)):
        return o.hex()
    if isinstance(o, datetime.timedelta):
        return str(o)
    return str(o)


def _sandbox(con):
    """After every attach is done: no more file access from user SQL, and the setting cannot be switched back."""
    con.execute('SET enable_external_access = false')
    con.execute('SET lock_configuration = true')
    return con


def _open(target):
    """target: 'release' (current release, all products) | 'release:r1' | '<product>@<version>'."""
    if target == 'release' or target.startswith('release:'):
        rid = target.split(':', 1)[1] if ':' in target else None
        return _sandbox(dp.connect_release(rid))
    product, _, version = target.partition('@')
    return _sandbox(dp.connect(product, version or None))


def _rows(con, sql, params=None, limit=None):
    cur = con.execute(sql, params or [])
    cols = [d[0] for d in cur.description] if cur.description else []
    rows = cur.fetchmany(limit) if limit else cur.fetchall()
    return cols, rows


def _records(con, sql, params=None):
    cols, rows = _rows(con, sql, params)
    return [dict(zip(cols, r)) for r in rows]


def _parse_frontmatter(text):
    m = re.match(r'^---\n(.*?)\n---\n(.*)$', text, re.S)
    if not m:
        return {}, text
    meta = {}
    for line in m.group(1).splitlines():
        if ':' in line:
            k, v = line.split(':', 1)
            meta[k.strip()] = v.strip()
    return meta, m.group(2)


def _sections(body):
    """Markdown body -> {heading: [bullet text, ...]} for '## ' sections (bullets only) plus the intro paragraph."""
    out, cur, intro = {}, None, []
    for line in body.splitlines():
        if line.startswith('## '):
            cur = line[3:].strip()
            out[cur] = []
        elif cur is None:
            if line.strip():
                intro.append(line.strip())
        elif line.lstrip().startswith('- '):
            out[cur].append(line.lstrip()[2:].strip())
        elif line.strip() and cur and not out[cur]:
            out[cur].append(line.strip())
    return ' '.join(intro), out


# ---- API: static catalogue ----------------------------------------------------------------------------------------------
def api_system(_q):
    reg = dp.load_registry()
    products = {}
    for name, m in dp.PRODUCTS.items():
        r = reg['products'].get(name, {})
        versions = []
        for v, e in sorted(r.get('versions', {}).items(), key=lambda kv: dp._vkey(kv[0])):
            versions.append({k: e.get(k) for k in ('version', 'status', 'built_at', 'promoted_at', 'build_seconds', 'change_notes',
                                                     'checksum_sha256', 'duckdb_version', 'file', 'row_counts', 'size_bytes',
                                                     'tests_passed', 'tests_run', 'tests_skipped', 'upstream', 'build_script')})
        contract = f'data_products/contracts/{name}.md'
        req = f'data_products/requirements/{name}.md'
        if not os.path.exists(os.path.join(ROOT, req)) and name.startswith('ops_'):
            req = 'docs/ops_requirements.md'
        products[name] = dict(name=name, owner=r.get('owner') or m['owner'], layer=m['layer'], schemas=m['schemas'], sql=m['sql'],
                              tests=m['tests'], deps=m['deps'], doc=m['doc'], description=r.get('description', m['doc']),
                              current=r.get('current'), versions=versions,
                              consumers=dp.consumers(name, reg),
                              contract=contract if os.path.exists(os.path.join(ROOT, contract)) else None,
                              requirement=req if os.path.exists(os.path.join(ROOT, req)) else None)
    releases = [dict(r, current=(reg.get('current_release') == rid))
                for rid, r in sorted(reg['releases'].items(), key=lambda kv: int(kv[0][1:]))]
    squads = json.load(open(dp.SQUADS_FILE))['squads']
    return dict(products=products, build_order=dp.BUILD_ORDER, squads=squads, releases=releases,
                current_release=reg.get('current_release'), schema_version=reg.get('schema_version'),
                agents=_agents(squads), timeline=_timeline(reg), raw=dict(path='tpch_sf1.duckdb', size_bytes=os.path.getsize(dp.RAW)),
                docs=_doc_index())


def _agents(squads):
    member_squad = {m: s for s, d in squads.items() for m in d['members']}
    out, seen = [], set()
    for f in sorted(glob.glob(os.path.join(ROOT, '.claude/agents/*.md'))):
        meta, body = _parse_frontmatter(open(f).read())
        intro, secs = _sections(body)
        name = meta.get('name', os.path.basename(f)[:-3])
        seen.add(name)
        out.append(dict(name=name, defined=True, file=os.path.relpath(f, ROOT), description=meta.get('description', ''),
                        model=meta.get('model', 'inherit'), tools=[t.strip() for t in meta.get('tools', '').split(',') if t.strip()],
                        squad=member_squad.get(name), intro=intro, sections=secs))
    for m, s in member_squad.items():   # squad roles without an agent file (played by the main session / ad-hoc sessions)
        if m not in seen:
            out.append(dict(name=m, defined=False, squad=s, description='Role listed in squads.json; no agent file in .claude/agents/ '
                            '(acted by the main session or an ad-hoc session).', model=None, tools=[], intro='', sections={}))
    return out


def _timeline(reg):
    ev = []
    for name, p in reg['products'].items():
        for v, e in p['versions'].items():
            ev.append(dict(at=e['built_at'], action='build', product=name, version=v, squad=p.get('owner'), source='registry',
                           detail=f"{e.get('tests_run')} tests {'passed' if e.get('tests_passed') else 'FAILED'}; {e.get('change_notes', '')}"))
            if e.get('promoted_at'):
                ev.append(dict(at=e['promoted_at'], action='promote', product=name, version=v, squad=p.get('owner'), source='registry',
                               detail=f'current -> {v}'))
    try:
        for line in open(os.path.join(dp.STORE, 'audit.log')):
            if line.strip():
                a = json.loads(line)
                detail = a.get('notes') or ', '.join(f'{k}={v}' for k, v in a.items() if k not in ('action', 'actor', 'at', 'squad'))
                ev.append(dict(at=a.get('at'), action=a.get('action'), product=a.get('product'), version=a.get('version') or a.get('release'),
                               squad=a.get('squad'), actor=a.get('actor'), source='audit.log', detail=detail[:400]))
    except FileNotFoundError:
        pass
    return sorted(ev, key=lambda x: (x['at'] or '', x['action']))


def _doc_index():
    out = []
    for d in DOC_DIRS:
        for f in sorted(glob.glob(os.path.join(ROOT, d, '*.md'))):
            out.append(os.path.relpath(f, ROOT))
    return out


def api_doc(q):
    path = (q.get('path') or [''])[0]
    full = os.path.realpath(os.path.join(ROOT, path))
    allowed = any(os.path.dirname(full) == os.path.realpath(os.path.join(ROOT, d)) for d in DOC_DIRS)
    if not allowed or not full.endswith('.md') or not os.path.exists(full):
        raise PermissionError(f'not an allowed document: {path}')
    return dict(path=path, text=open(full).read())


def api_sql_file(q):
    """SQL build scripts and test files of a product (read-only view)."""
    name = (q.get('product') or [''])[0]
    if name not in dp.PRODUCTS:
        raise ValueError(f'unknown product {name}')
    m = dp.PRODUCTS[name]
    files = [('sql/' + f) for f in m['sql']] + [('tests/' + f) for f in m['tests']]
    return dict(files=[dict(path='data_products/' + f, text=open(os.path.join(DP_DIR, f)).read()) for f in files])


# ---- API: live data -----------------------------------------------------------------------------------------------------
def api_schema(q):
    target = (q.get('target') or ['release'])[0]
    con = _open(target)
    try:
        if target.startswith('release'):
            tabs = _records(con, "SELECT schema_name AS schema, view_name AS name FROM duckdb_views() WHERE database_name='memory' "
                                 "AND NOT internal ORDER BY 1, 2")
            info = _records(con, 'SELECT * FROM release_info ORDER BY product')
            src = {}
            for r in info:
                for s, t in con.execute(f"SELECT schema_name, table_name FROM duckdb_tables() WHERE database_name='{r['product']}'").fetchall():
                    src[(s, t)] = r['product']
            for t in tabs:
                t['product'] = src.get((t['schema'], t['name']))
        else:
            product = target.split('@')[0]
            tabs = _records(con, f"SELECT schema_name AS schema, table_name AS name, estimated_size AS rows FROM duckdb_tables() "
                                 f"WHERE database_name='{product}' ORDER BY 1, 2")
            for t in tabs:
                t['product'] = product
            info = None
        for t in tabs:
            t['columns'] = [dict(name=c[0], type=c[1]) for c in con.execute(f'DESCRIBE "{t["schema"]}"."{t["name"]}"').fetchall()]
        return dict(target=target, tables=tabs, release_info=info)
    finally:
        con.close()


def api_query(body):
    target = body.get('target', 'release')
    sql = (body.get('sql') or '').strip()
    if not sql:
        raise ValueError('empty query')
    limit = min(int(body.get('limit') or 500), MAX_ROWS)
    con = _open(target)
    timer = threading.Timer(QUERY_TIMEOUT_S, con.interrupt)
    t0 = time.time()
    try:
        timer.start()
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description] if cur.description else []
        types = [str(d[1]) for d in cur.description] if cur.description else []
        rows = cur.fetchmany(limit + 1) if cols else []
        truncated = len(rows) > limit
        return dict(columns=cols, types=types, rows=rows[:limit], truncated=truncated, limit=limit,
                    elapsed_ms=round((time.time() - t0) * 1000, 1), target=target)
    finally:
        timer.cancel()
        con.close()


def api_test(body):
    product, version = body['product'], body.get('version')
    t0 = time.time()
    res = dp.test(product, version, verbose=False)
    return dict(product=product, version=version, elapsed_ms=round((time.time() - t0) * 1000),
                results=[dict(name=n, ok=ok, detail=None if d is None else str(d)) for n, ok, d in res])


def api_verify(body):
    product, version = body.get('product'), body.get('version')
    out = []
    for r in dp.list_versions(product):
        if version and r['version'] != version:
            continue
        _, e, path = dp.resolve(r['product'], r['version'], allow_withdrawn=True)
        t0 = time.time()
        sha = dp._sha256(path)
        out.append(dict(product=r['product'], version=r['version'], expected=e['checksum_sha256'], actual=sha,
                        checksum_ok=(sha == e['checksum_sha256']), read_only=not os.access(path, os.W_OK),
                        ms=round((time.time() - t0) * 1000)))
    return dict(results=out)


def api_release_tests(body):
    rid, sel = dp.resolve_release(body.get('release'))
    t0 = time.time()
    res = dp.run_release_tests(sel)
    return dict(release=rid, products=sel, problems=dp.check_release(sel), elapsed_ms=round((time.time() - t0) * 1000),
                results=[dict(name=n, ok=ok, detail=None if d is None else str(d)) for n, ok, d in res])


def api_dashboard(_q):
    con = _open('release')
    try:
        d = {}
        d['release'] = _records(con, 'SELECT * FROM release_info ORDER BY product')
        d['params'] = _records(con, 'SELECT * FROM core.ref_parameters')[0]
        d['pnl_year'] = _records(con, 'SELECT order_year, is_partial_year, order_count, net_revenue, estimated_supply_cost, gross_margin, '
                                      'gross_margin_pct FROM marts.sales_margin_pnl_year ORDER BY 1')
        d['pnl_month'] = _records(con, 'SELECT order_month, is_partial_month, net_revenue, gross_margin, net_revenue_after_returns, '
                                       'yoy_net_revenue_growth FROM marts.sales_margin_pnl_month ORDER BY 1')
        d['region_segment'] = _records(con, 'SELECT supplier_region, market_segment, sum(net_revenue) AS net_revenue, '
                                            'sum(gross_margin)/nullif(sum(net_revenue),0) AS margin_pct FROM marts.sales_margin_pnl '
                                            'GROUP BY ALL ORDER BY 1, 2')
        d['concentration'] = _records(con, 'SELECT metric, description, value_ratio, value_amount, value_count '
                                           'FROM marts.customer_concentration_summary')
        d['backlog_scope'] = _records(con, 'SELECT backlog_scope, sum(backlog_lines) AS lines, sum(backlog_net_revenue) AS net_revenue '
                                           'FROM marts.order_backlog GROUP BY 1 ORDER BY 1')
        d['backlog_age'] = _records(con, "SELECT age_bucket, sum(backlog_lines) AS lines, sum(backlog_net_revenue) AS net_revenue "
                                         "FROM marts.order_backlog WHERE backlog_scope='pre_cutoff' GROUP BY 1 ORDER BY 1")
        d['backlog_ship_month'] = _records(con, 'SELECT expected_ship_month, backlog_scope, backlog_net_revenue '
                                                'FROM marts.order_backlog_by_ship_month ORDER BY 1, 2')
        d['order_status'] = _records(con, 'SELECT * FROM marts.order_status_summary ORDER BY 1')
        d['totals'] = _records(con, 'SELECT sum(net_revenue) AS net_revenue, sum(gross_margin) AS gross_margin, '
                                    'sum(line_count) AS lines FROM marts.sales_margin_pnl_year')[0]
        d['ontime_month'] = _records(con, 'SELECT order_month, bool_or(is_partial_month) AS is_partial_month, sum(line_count) AS lines, '
                                          '1 - sum(late_receipt_lines)/sum(line_count) AS on_time_rate, '
                                          'sum(sum_order_to_ship_days)/sum(line_count) AS avg_order_to_ship_days, '
                                          'sum(sum_ship_to_receipt_days)/sum(line_count) AS avg_ship_to_receipt_days '
                                          'FROM ops.delivery_performance GROUP BY 1 ORDER BY 1')
        d['ontime_shipmode'] = _records(con, 'SELECT ship_mode, sum(line_count) AS lines, 1 - sum(late_receipt_lines)/sum(line_count) '
                                             'AS on_time_rate FROM ops.delivery_performance GROUP BY 1 ORDER BY 1')
        d['ontime_overall'] = _records(con, 'SELECT sum(line_count) AS lines, sum(late_receipt_lines) AS late, '
                                            '1 - sum(late_receipt_lines)/sum(line_count) AS on_time_rate FROM ops.delivery_performance')[0]
        d['supplier_hist'] = _records(con, 'SELECT round(on_time_rate*100) AS pct, count(*) AS suppliers '
                                           'FROM ops.supplier_delivery_scorecard GROUP BY 1 ORDER BY 1')
        d['inventory'] = _records(con, 'SELECT sum(inventory_value) AS inventory_value, sum(pair_count) AS pairs, '
                                       'sum(stock_risk_pairs) AS stock_risk_pairs, sum(no_demand_pairs) AS no_demand_pairs, '
                                       'sum(slow_moving_pairs) AS slow_moving_pairs, sum(overstock_pairs) AS overstock_pairs, '
                                       'sum(overstock_inventory_value) AS overstock_inventory_value, '
                                       'sum(stock_risk_inventory_value) AS stock_risk_inventory_value '
                                       'FROM ops.inventory_supply_coverage_supplier')[0]
        d['inventory_region'] = _records(con, 'SELECT supplier_region, sum(inventory_value) AS inventory_value, '
                                              'sum(overstock_inventory_value) AS overstock_value, sum(stock_risk_pairs) AS stock_risk_pairs '
                                              'FROM ops.inventory_supply_coverage_supplier GROUP BY 1 ORDER BY 1')
        return d
    finally:
        con.close()


GET_ROUTES = {'/api/system': api_system, '/api/doc': api_doc, '/api/sql': api_sql_file, '/api/schema': api_schema,
              '/api/dashboard': api_dashboard}
POST_ROUTES = {'/api/query': api_query, '/api/test': api_test, '/api/verify': api_verify, '/api/release-tests': api_release_tests}


class Handler(BaseHTTPRequestHandler):
    server_version = 'dp-demo/1.0'

    def log_message(self, fmt, *args):
        sys.stderr.write('%s  %s\n' % (self.log_date_time_string(), fmt % args))

    def _send(self, code, body, ctype='application/json; charset=utf-8'):
        data = body if isinstance(body, bytes) else json.dumps(body, default=_json_default).encode()
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def _api(self, fn, arg):
        try:
            self._send(200, fn(arg))
        except PermissionError as e:
            self._send(403, dict(error=str(e)))
        except (dp.DPError, ValueError, KeyError) as e:
            self._send(400, dict(error=str(e)))
        except Exception as e:  # duckdb errors from user SQL land here
            msg = str(e)
            if 'INTERRUPT' in msg.upper():
                msg = f'query interrupted after {QUERY_TIMEOUT_S}s'
            traceback.print_exc() if not type(e).__module__.startswith('_duckdb') else None
            self._send(400, dict(error=msg, kind=type(e).__name__))

    def do_GET(self):
        u = urlparse(self.path)
        if u.path in GET_ROUTES:
            return self._api(GET_ROUTES[u.path], parse_qs(u.query))
        rel = 'index.html' if u.path in ('/', '') else u.path.lstrip('/')
        full = os.path.realpath(os.path.join(STATIC, rel))
        if not full.startswith(os.path.realpath(STATIC) + os.sep) or not os.path.isfile(full):
            return self._send(404, dict(error='not found'))
        self._send(200, open(full, 'rb').read(), MIME.get(os.path.splitext(full)[1], 'application/octet-stream'))

    def do_POST(self):
        u = urlparse(self.path)
        if u.path not in POST_ROUTES:
            return self._send(404, dict(error='not found'))
        n = int(self.headers.get('Content-Length') or 0)
        try:
            body = json.loads(self.rfile.read(n) or b'{}')
        except json.JSONDecodeError:
            return self._send(400, dict(error='invalid JSON'))
        self._api(POST_ROUTES[u.path], body)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--port', type=int, default=8765)
    ap.add_argument('--host', default='127.0.0.1')
    a = ap.parse_args()
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    print(f'Data product demo on http://{a.host}:{a.port}  (store: {dp.STORE})')
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
