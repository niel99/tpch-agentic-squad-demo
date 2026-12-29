#!/usr/bin/env python3
"""Requirements page and squad launcher, end to end against the real server and store, with a stub in place of `claude`.
Run: python3 demo/tests/test_squads.py     (no model calls; works in a temporary demo copy, removed at the end)"""
import sys, os, json, time, shutil, socket, tempfile, subprocess, urllib.request, urllib.error
HERE = os.path.dirname(os.path.abspath(__file__)); DEMO = os.path.dirname(HERE); REPO = os.path.dirname(DEMO)
sys.path.insert(0, DEMO)
import squad_runner
TMP = tempfile.mkdtemp(prefix='squads-test-'); WS = f'{TMP}/copy'
results = []


def check(name, ok, detail=''):
    results.append(bool(ok)); print('PASS' if ok else 'FAIL', name, '|', str(detail)[:200], flush=True)


def port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0)); return s.getsockname()[1]


def call(p, path, body=None, headers=None, raw=None):
    h = {'Content-Type': 'application/json', **(headers or {})}
    data = raw if raw is not None else json.dumps(body).encode() if body is not None else None
    try:
        with urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{p}{path}', data=data, headers=h), timeout=30) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def start(*args):
    p = port()
    proc = subprocess.Popen([sys.executable, f'{DEMO}/server.py', '--port', str(p), *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    for line in proc.stdout:
        if 'Data product demo on' in line:
            return proc, p
    raise SystemExit('server did not start')


def fingerprint():
    git = subprocess.run(['git', 'status', '--porcelain'], cwd=REPO, capture_output=True, text=True).stdout
    # .sandbox belongs to tests/concurrency/test_versioning.py, which may be running at the same time
    return [x for x in git.splitlines() if '.sandbox' not in x], {k: v for k, v in squad_runner.snapshot(f'{REPO}/data_products').items() if not k.startswith('.sandbox/')}


def add(product, scenario, owner='finance'):
    return call(P, '/api/requirement', dict(product=product, title=f'scenario:{scenario}', question='q?', owner=owner))


def wait(rid, limit=40):
    end = time.time() + limit
    while time.time() < end:
        d = call(P, '/api/requirements')[1]
        r = next(x for x in d['requirements'] if x['id'] == rid)
        if d['active'] is None and r['run'] and r['run']['status'] != 'running':
            return r
        time.sleep(.15)
    raise SystemExit(f'{rid} did not settle: {r}')


def run(product, scenario, owner='finance'):
    rid = add(product, scenario, owner)[1]['id']
    call(P, '/api/launch', dict(id=rid))
    return rid, wait(rid)


before = fingerprint()
servers = []
try:
    ro, rp = start(); servers.append(ro)
    codes = [call(rp, f'/api/{x}', dict(id='REQ-0001', product='x', title='t', question='q'))[0] for x in ('requirement', 'launch', 'approve', 'reject', 'stop')]
    check('read-only server refuses every write route', codes == [403] * 5, codes)
    check('read-only server still lists requirements', call(rp, '/api/requirements')[1]['agents_enabled'] is False)

    srv, P = start('--agents', '--workspace', WS, '--claude', f'{HERE}/stub_claude.py', '--timeout', '9'); servers.append(srv)
    body = json.dumps(dict(product='evil', title='t', question='q', owner='finance')).encode()
    bad = [call(P, '/api/requirement', raw=body, headers=h)[0] for h in ({'Origin': 'http://evil.example'}, {'Content-Type': 'text/plain'}, {'Host': 'evil.example'}, {'Origin': 'null'})]
    check('other websites cannot post (origin, content type, host, null origin)', bad == [403] * 4, bad)
    check('own page can (same origin)', call(P, '/api/query', dict(sql='select 1'), {'Origin': f'http://127.0.0.1:{P}'})[0] == 200)
    st, d = add('order_backlog', 'x', 'ops')
    check("a finance product cannot be given to ops", st == 400 and "owned by squad 'finance'" in d['error'], d)

    rid, r = run('stub_ok', 'pass')
    check('spec, build and validate run, then it waits for a person', r['run']['status'] == 'awaiting_approval' and r['state'] == 'open' and r['run']['version'] == '1.0.0', r['run'].get('error'))
    sysd = call(P, '/api/system')[1]
    check('before approval nothing is current and the release has not moved', sysd['products']['stub_ok']['current'] is None and sysd['current_release'] == 'r1')
    call(P, '/api/approve', dict(id=rid)); r = wait(rid)
    check('after approval it is promoted and released', r['state'] == 'delivered' and r['run']['release'] == 'r2', r['run'])
    check('the new product can be queried in the release', call(P, '/api/query', dict(sql='select n from marts.stub_ok'))[1].get('rows') == [[150000]])
    check('activity log has events', len(call(P, f'/api/run-log?id={rid}&after=0')[1]['events']) >= 8)

    rid, r = run('ops_stub', 'pass', 'ops')
    check('ops requirements run with the ops agents', r['run']['status'] == 'awaiting_approval' and r['run']['stages']['build']['agent'] == 'ops-data-engineer', r['run'].get('error'))

    rid, r = run('stub_fail', 'fail')
    check('a FAIL verdict stops the run', r['run']['status'] == 'validation_failed', r['run']['error'])
    check('and cannot be approved', call(P, '/api/approve', dict(id=rid))[0] == 400)
    call(P, '/api/launch', dict(id=rid, send_back=True)); r = wait(rid)
    check('sent back, the engineer builds a new version that passes', r['run']['status'] == 'awaiting_approval' and r['run']['version'] == '1.0.1', r['run'].get('error'))
    call(P, '/api/reject', dict(id=rid, note='no')); check('reject closes it', wait(rid)['state'] == 'rejected')

    rid, r = run('stub_early', 'early')
    check('dp.py refuses early promote, release, self-approval and other products', r['run']['stages']['build']['summary'] == 'refused [2, 2, 2, 2, 2]', r['run']['stages']['build'])
    rid, r = run('stub_violate', 'violate')
    check("editing another product's file stops the run", r['run']['status'] == 'failed' and '80_mart_order_backlog.sql changed' in str(r['run']['violations']), r['run']['error'])
    rid, r = run('stub_lazy', 'lazy')
    check('an agent that only says it is done is not believed', r['run']['status'] == 'failed' and 'was not written' in r['run']['error'], r['run']['error'])

    rid = add('stub_stop', 'stop')[1]['id']; call(P, '/api/launch', dict(id=rid)); time.sleep(1)
    st, d = call(P, '/api/launch', dict(id=rid)); check('one run at a time', st == 400 and 'still running' in d['error'], d)
    t0 = time.time(); call(P, '/api/stop', {}); r = wait(rid)
    check('stop ends the run quickly', r['run']['status'] == 'stopped' and time.time() - t0 < 5, r['run']['error'])
    rid, r = run('stub_timeout', 'timeout')
    check('a stage that hangs times out', r['run']['status'] == 'failed' and 'timed out' in r['run']['error'], r['run']['error'])

    guard = lambda path: subprocess.run([sys.executable, f'{DEMO}/ownership_guard.py'], input=json.dumps(dict(cwd=WS, tool_input=dict(file_path=path))), text=True, capture_output=True,
                                        env=dict(os.environ, SQUAD_ROOT=WS, SQUAD_SCOPE=json.dumps(['data_products/sql/[0-9][0-9]_mart_x.sql', 'data_products/requests/finance-to-*.md']))).returncode
    got = [guard(f'{WS}/data_products/{x}') for x in ('sql/70_mart_x.sql', 'requests/finance-to-ops-a.md', 'sql/80_mart_order_backlog.sql', '../.claude/settings.json', 'sql/../dp.py', 'requests/finance-to-/../../dp.py')] + [guard('/etc/hosts')]
    check('guard allows only the scope, also for odd paths', got == [0, 0, 2, 2, 2, 2, 2], got)
    try:
        squad_runner.prepare_workspace(REPO, HERE, True); ok = False
    except squad_runner.RunError:
        ok = True
    os.makedirs(f'{TMP}/mine'); open(f'{TMP}/mine/keep.txt', 'w').close()
    try:
        squad_runner.prepare_workspace(REPO, f'{TMP}/mine', True); ok = False
    except squad_runner.RunError:
        pass
    check('--reset never deletes a folder that is not a demo copy', ok and os.path.exists(f'{TMP}/mine/keep.txt'))
finally:
    for s in servers:
        s.terminate()
        s.wait(10)
    shutil.rmtree(TMP, ignore_errors=True)
check('the project folder is unchanged (git status and data_products contents)', fingerprint() == before)
print(f'\nSQUAD TESTS: {sum(results)} passed, {len(results) - sum(results)} failed')
sys.exit(0 if all(results) else 1)
