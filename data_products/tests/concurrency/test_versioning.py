#!/usr/bin/env python3
"""Concurrency / isolation / ownership / release tests for the versioned store (dp.py).
Run: python3 tests/concurrency/test_versioning.py
Runs in a SANDBOX store (data_products/.sandbox) whose existing files are hard links to the real published files
(no copies, no risk to the real store); it also verifies the real store's checksums and registry are unchanged at the end.

(a) long read during a parallel build          (b) published versions cannot be overwritten
(c) a newer upstream does not change a pinned downstream; untested versions cannot be promoted
(d) parallel builds of different products      (e) racing builds of one version: exactly one wins
(f) readers following `current` during promotes
(g) ownership: a squad cannot build/promote/withdraw another squad's product; identity is required
(h) release consistency while squads work in parallel on a core migration: release readers only ever see one core
(i) a version in the current release cannot be withdrawn
(j) the cross-product release tests catch inconsistent data even when the pin metadata is bypassed
(k) a build without --upstream pins the release's upstream, not a newer `current` one
(l) a build killed mid-way (SIGKILL) publishes nothing, and a retry reclaims its stale reservation
(m) promotes racing another build's registration lose no registry update
(n) deprecate/withdraw guards: pinned-by-current and current versions are protected; withdrawn versions are unusable
(o) a breaking upstream schema change makes the downstream build fail cleanly, leaving current/release/readers intact
(p) an upstream file changed in place is refused by build and promote and flagged by verify
(q) requirements: each new requirement is locked to one owning squad; no build without one for a new product, no promote
    before a person approves that exact version, and a launched squad can neither approve itself nor touch other products"""
import sys, os, shutil, json, time, subprocess, hashlib, signal, contextlib, io
HERE = os.path.dirname(os.path.abspath(__file__))
DPDIR = os.path.dirname(os.path.dirname(HERE))
REAL = f'{DPDIR}/store'
SB = f'{DPDIR}/.sandbox'
DP = f'{DPDIR}/dp.py'
PY = sys.executable
STOP = f'{SB}/.stop_readers'

# ---------------- child modes (run in separate processes) ----------------
if len(sys.argv) > 1 and sys.argv[1] == '--reader-heavy':
    os.environ['DP_STORE'] = SB; sys.path.insert(0, DPDIR); import dp
    con = dp.connect('sales_margin_pnl', '1.0.0')
    t0 = time.time(); print('READY', t0, flush=True); n = 0; last = None
    while time.time() - t0 < float(sys.argv[2]):
        last = con.execute("""SELECT count(*), sum(a.net_revenue) FROM marts.sales_margin_pnl a JOIN marts.sales_margin_pnl b
                              ON a.order_month=b.order_month AND a.brand=b.brand AND a.return_flag=b.return_flag""").fetchone(); n += 1
    print(json.dumps(dict(start=t0, end=time.time(), iterations=n, last=[str(x) for x in last])), flush=True); sys.exit(0)
if len(sys.argv) > 1 and sys.argv[1] == '--reader-current':
    os.environ['DP_STORE'] = SB; sys.path.insert(0, DPDIR); import dp
    seen = {}; errors = []; end = time.time() + float(sys.argv[2])
    while time.time() < end:
        try:
            con = dp.connect('order_backlog', 'current')
            v = con.execute("SELECT count(*) FROM marts.order_backlog").fetchone()[0]
            ver = dp.resolve('order_backlog')[0]
            seen[ver] = seen.get(ver, 0) + 1; con.close()
        except Exception as e:
            errors.append(repr(e))
    print(json.dumps(dict(seen=seen, errors=errors[:5], n_errors=len(errors))), flush=True); sys.exit(0)
if len(sys.argv) > 1 and sys.argv[1] == '--reader-release':
    # Reads the current release over and over until told to stop. For every snapshot: every product's pinned upstream
    # must be the version of that upstream in the same release, and the cross-product totals must agree.
    os.environ['DP_STORE'] = SB; sys.path.insert(0, DPDIR); import dp
    seen = {}; errors = []; inconsistent = []; n = 0; t_end = time.time() + 300
    print('READY', flush=True)
    while not os.path.exists(STOP) and time.time() < t_end:
        try:
            con = dp.connect_release()
            info = dict(con.execute('SELECT product, version FROM release_info').fetchall())
            rid = con.execute('SELECT any_value(release_id) FROM release_info').fetchone()[0]
            reg = dp.load_registry()      # version entries are immutable, so reading them later is safe
            for p, v in info.items():
                for dep, dv in reg['products'][p]['versions'][v]['upstream'].items():
                    if info.get(dep) != dv:
                        inconsistent.append(f'{rid}: {p} v{v} pins {dep} v{dv}, release has {info.get(dep)}')
            pnl, core, cust, ops_lines, core_lines = con.execute("""SELECT
                (SELECT sum(net_revenue) FROM marts.sales_margin_pnl), (SELECT sum(net_revenue) FROM core.fact_order_line),
                (SELECT sum(net_revenue) FROM marts.customer_revenue_total), (SELECT sum(line_count) FROM ops.delivery_performance),
                (SELECT count(*) FROM core.fact_order_line)""").fetchone()
            if not (pnl == core == cust and ops_lines == core_lines):
                inconsistent.append(f'{rid}: totals disagree pnl={pnl} core={core} cust={cust} ops={ops_lines} core_lines={core_lines}')
            seen[f"{rid}:core={info['core_fact_order_line']}"] = seen.get(f"{rid}:core={info['core_fact_order_line']}", 0) + 1
            con.close(); n += 1
        except Exception as e:
            errors.append(repr(e))
    print(json.dumps(dict(n=n, seen=seen, errors=errors[:5], n_errors=len(errors), inconsistent=inconsistent[:5],
                          n_inconsistent=len(inconsistent))), flush=True); sys.exit(0)

# ---------------- parent ----------------
def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(8 << 20), b''):
            h.update(b)
    return h.hexdigest()

def cli(squad, *args, **kw):
    env = dict(os.environ, DP_STORE=SB, DP_INTAKE=f'{SB}/intake')
    env.pop('DP_SQUAD', None); env.pop('DP_ACTOR', None); env.pop('DP_REQ', None)
    if squad:
        env['DP_SQUAD'] = squad
    return subprocess.Popen([PY, DP, *args], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kw)

results = []
def check(name, ok, detail=''):
    results.append((name, bool(ok), detail)); print(('PASS' if ok else 'FAIL'), name, '|', detail, flush=True)

def setup():
    shutil.rmtree(SB, ignore_errors=True)
    reg = json.load(open(f'{REAL}/registry.json'))
    for pname, p in reg['products'].items():
        for v, e in p['versions'].items():
            dst = f"{SB}/{e['file']}"; os.makedirs(os.path.dirname(dst), exist_ok=True)
            os.link(f"{REAL}/{e['file']}", dst)
    shutil.copy(f'{REAL}/registry.json', f'{SB}/registry.json')

real_before = {}
reg0 = json.load(open(f'{REAL}/registry.json'))
for pn, p in reg0['products'].items():
    for v, e in p['versions'].items():
        real_before[(pn, v)] = sha(f"{REAL}/{e['file']}")
setup()
os.environ['DP_STORE'] = SB; os.environ['DP_INTAKE'] = f'{SB}/intake'
os.environ.pop('DP_SQUAD', None); os.environ.pop('DP_ACTOR', None); os.environ.pop('DP_REQ', None)
sys.path.insert(0, DPDIR)
import dp
import duckdb
M10 = f'{SB}/marts/sales_margin_pnl/v1.0.0/sales_margin_pnl.duckdb'
CORE = 'core_fact_order_line'

# (a) long read on mart v1.0.0 while v1.1.0 is built in parallel
pre = sha(M10)
rd = subprocess.Popen([PY, __file__, '--reader-heavy', '12'], stdout=subprocess.PIPE, text=True)
assert rd.stdout.readline().startswith('READY')
time.sleep(1.0)
b0 = time.time()
bp = cli('finance', 'build', 'sales_margin_pnl', '1.1.0', '--notes', 'test: parallel build while v1.0.0 is being read')
bo, be = bp.communicate(); b1 = time.time()
ro = rd.communicate()[0].strip().splitlines()[-1]; rj = json.loads(ro)
overlap = b0 < rj['end'] and b1 > rj['start']
post = sha(M10)
check('(a) reader of mart v1.0.0 completes while v1.1.0 builds in parallel', rd.returncode == 0 and bp.returncode == 0 and overlap,
      f"reader {rj['iterations']} heavy queries over {rj['end']-rj['start']:.1f}s, build rc={bp.returncode} ran {b0-rj['start']:.1f}s..{b1-rj['start']:.1f}s after reader start")
check('(a) v1.0.0 file byte-identical after (sha256 before == after == registry)', pre == post == real_before[('sales_margin_pnl', '1.0.0')], post[:16])
check('(a) v1.1.0 published, v1.0.0 still current (no implicit promote)', dp.load_registry()['products']['sales_margin_pnl']['current'] == '1.0.0'
      and '1.1.0' in dp.load_registry()['products']['sales_margin_pnl']['versions'], '')

# (b) overwrite attempts
before = sha(M10)
try:
    dp.build('sales_margin_pnl', '1.0.0', verbose=False, squad='finance'); ok = False; d = 'build succeeded?!'
except dp.DPError as e:
    ok = 'already exists' in str(e); d = str(e)[:90]
check('(b) rebuild of an existing version number is refused', ok, d)
p = cli('finance', 'build', 'sales_margin_pnl', '1.0.0'); p.communicate()
check('(b) CLI rebuild of existing version exits non-zero (2)', p.returncode == 2, f'rc={p.returncode}')
try:
    c = duckdb.connect(M10); c.execute('CREATE TABLE marts.x(i int)'); c.close(); ok = False
except Exception as e:
    ok = True
check('(b) read-write open / write to a published file fails (chmod a-w)', ok and not os.access(M10, os.W_OK), 'permission denied')
try:
    c = dp.connect('sales_margin_pnl', '1.0.0'); c.execute('CREATE TABLE marts.x(i int)'); ok = False
except Exception:
    ok = True
check('(b) connect() connections are read-only', ok, '')
try:
    c = dp.connect_release(); c.execute('CREATE TABLE sales_margin_pnl.marts.x(i int)'); ok = False
except Exception:
    ok = True
check('(b) connect_release() cannot write into a product file', ok, '')
check('(b) file unchanged after all attempts', sha(M10) == before, '')

# (c) upstream core v1.1.0 does not alter mart v1.0.0
s_before = dp.connect('sales_margin_pnl', '1.0.0').execute('SELECT sum(net_revenue), sum(line_count) FROM marts.sales_margin_pnl').fetchone()
dp.build(CORE, '1.1.0', skip_tests=True, notes='test: hostile change (net_revenue x2) to prove isolation',
         extra_sql='UPDATE core.fact_order_line SET net_revenue = net_revenue*2;', verbose=False, squad='platform')
c110 = dp.connect(CORE, '1.1.0').execute('SELECT sum(net_revenue) FROM core.fact_order_line').fetchone()[0]
s_after = dp.connect('sales_margin_pnl', '1.0.0').execute('SELECT sum(net_revenue), sum(line_count) FROM marts.sales_margin_pnl').fetchone()
cc = dp.connect('sales_margin_pnl', '1.0.0')
pinned_core = cc.execute("SELECT sum(net_revenue) FROM up_core_fact_order_line.core.fact_order_line").fetchone()[0]
reg = dp.load_registry()
check('(c) core v1.1.0 published with different data (hostile x2) and tests_passed=False', float(c110) > 4e11 and reg['products'][CORE]['versions']['1.1.0']['tests_passed'] is False, f'core v1.1.0 net_revenue={c110}')
check('(c) mart v1.0.0 results unchanged', s_before == s_after and abs(float(s_after[0]) - 218102223885.0) < 0.01, str(s_after))
check('(c) mart v1.0.0 still pins core v1.0.0 and reads the OLD core file', reg['products']['sales_margin_pnl']['versions']['1.0.0']['upstream'] == {CORE: '1.0.0'} and abs(float(pinned_core) - 218102223885.0) < 0.01, f'pinned core net_revenue={pinned_core}')
try:
    dp.promote(CORE, '1.1.0', squad='platform'); ok = False
except dp.DPError as e:
    ok = True
check('(c) promote of untested core v1.1.0 refused; core current stays 1.0.0', ok and dp.load_registry()['products'][CORE]['current'] == '1.0.0', '')
dp.build('sales_margin_pnl', '1.2.0', upstream={CORE: '1.1.0'}, skip_tests=True, allow_untested_upstream=True, notes='test: downstream rebuilt against core 1.1.0', verbose=False, squad='finance')
m120 = dp.connect('sales_margin_pnl', '1.2.0').execute('SELECT sum(net_revenue) FROM marts.sales_margin_pnl').fetchone()[0]
check('(c) only an explicit downstream rebuild picks up core v1.1.0 (mart v1.2.0 = 2x; v1.0.0 still 1x)', abs(float(m120) - 2 * 218102223885.0) < 0.01
      and dp.connect('sales_margin_pnl', '1.0.0').execute('SELECT sum(net_revenue) FROM marts.sales_margin_pnl').fetchone()[0] == s_before[0], str(m120))
# A downstream version that passes its OWN tests on an untested upstream still cannot be promoted:
dp.build(CORE, '1.1.1', skip_tests=True, notes='test: correct data but tests skipped', verbose=False, squad='platform')
dp.build('sales_margin_pnl', '1.2.1', upstream={CORE: '1.1.1'}, allow_untested_upstream=True, notes='test: own tests pass on untested core', verbose=False, squad='finance')
own_ok = dp.load_registry()['products']['sales_margin_pnl']['versions']['1.2.1']['tests_passed']
try:
    dp.promote('sales_margin_pnl', '1.2.1', squad='finance'); ok = False; d = 'promoted?!'
except dp.DPError as e:
    ok = 'pinned upstream' in str(e); d = str(e)[:100]
check('(c) promote refuses a version whose own tests passed but whose pinned upstream did not pass its tests', own_ok and ok, d)

# (d) different products in parallel processes
t0 = time.time()
owners = {n: dp.PRODUCTS[n]['owner'] for n in ('order_backlog', 'ops_delivery_performance', 'ops_inventory_supply_coverage', 'customer_revenue_concentration')}
ps = [cli(o, 'build', n, '1.0.1', '--notes', 'test parallel different products') for n, o in owners.items()]
outs = [p.communicate() for p in ps]
reg = dp.load_registry()
ok = all(p.returncode == 0 for p in ps) and all('1.0.1' in reg['products'][n]['versions'] for n in owners)
check('(d) 4 parallel builds of different products (2 squads) all succeed and all are registered (no lost registry update)', ok, f'rcs={[p.returncode for p in ps]} in {time.time()-t0:.1f}s')

# (e) same product+version: exactly one wins
ps = [cli('finance', 'build', 'order_backlog', '1.0.2', '--notes', 'race') for _ in range(4)]
outs = [p.communicate() for p in ps]
rcs = sorted(p.returncode for p in ps)
reg = dp.load_registry(); e = reg['products']['order_backlog']['versions'].get('1.0.2')
fpath = f"{SB}/marts/order_backlog/v1.0.2/order_backlog.duckdb"
left = [f for f in os.listdir(f'{SB}/.tmp') if f.endswith('.duckdb') or f.endswith('.wal')] + [f for f in os.listdir(f'{SB}/marts/order_backlog') if f.startswith('.reserve')]
check('(e) 4 racing builds of the same product+version: exactly one wins', rcs == [0, 2, 2, 2] and e and e['checksum_sha256'] == sha(fpath), f'return codes {rcs}; leftovers {left}')
check('(e) loser output is a clean refusal, no temp/reservation leftovers', not left and all(('ERROR' in o[1]) for o, p in zip(outs, ps) if p.returncode == 2), '')

# (f) readers resolving 'current' during promotes
rs = [subprocess.Popen([PY, __file__, '--reader-current', '15'], stdout=subprocess.PIPE, text=True) for _ in range(3)]
t_end = time.time() + 14; flips = 0; v = ['1.0.1', '1.0.0']; perr = None
try:
    while time.time() < t_end:
        dp.promote('order_backlog', v[flips % 2], squad='finance', verbose=False); flips += 1
except Exception as ex:
    perr = repr(ex)
outs = [json.loads(r.communicate()[0].strip().splitlines()[-1]) for r in rs]
seen = set(k for o in outs for k in o['seen']); nerr = sum(o['n_errors'] for o in outs); nq = sum(sum(o['seen'].values()) for o in outs)
check("(f) readers resolving 'current' during %d promotes never saw a broken state" % flips, nerr == 0 and perr is None and seen <= {'1.0.0', '1.0.1'} and len(seen) == 2,
      f'{nq} resolve+connect+query cycles, versions seen {sorted(seen)}, errors {nerr}, promote error {perr}')

# (g) ownership
def refused(fn, needle):
    try:
        fn(); return False, 'NOT refused'
    except dp.DPError as ex:
        return needle in str(ex), str(ex)[:110]
versions_before = {n: sorted(q['versions']) for n, q in dp.load_registry()['products'].items()}
ok, d = refused(lambda: dp.build('sales_margin_pnl', '2.0.0', squad='ops', verbose=False), "owned by squad 'finance'")
check('(g) ops cannot build a finance product', ok, d)
ok, d = refused(lambda: dp.promote(CORE, '1.0.0', squad='finance'), "owned by squad 'platform'")
check('(g) finance cannot promote the platform core', ok, d)
ok, d = refused(lambda: dp.withdraw('order_backlog', '1.0.2', squad='ops'), "owned by squad 'finance'")
check('(g) ops cannot withdraw a finance version', ok, d)
ok, d = refused(lambda: dp.deprecate('stg_tpch', '1.0.0', squad='ops'), "owned by squad 'platform'")
check('(g) ops cannot deprecate platform staging', ok, d)
ok, d = refused(lambda: dp.build('order_backlog', '2.0.0', squad='finance', actor='ops-data-engineer', verbose=False), 'not a member')
check('(g) an actor outside the squad cannot act for it', ok, d)
p = cli(None, 'build', 'order_backlog', '2.0.0'); o = p.communicate()
check('(g) CLI without an acting squad is refused (rc 2)', p.returncode == 2 and 'no acting squad' in o[1], o[1].strip()[:90])
saved = dp.PRODUCTS['order_backlog']['owner']; dp.PRODUCTS['order_backlog']['owner'] = 'ops'
try:
    ok, d = refused(lambda: dp.build('order_backlog', '2.0.0', squad='ops', verbose=False), 'ownership moves only via')
finally:
    dp.PRODUCTS['order_backlog']['owner'] = saved
check('(g) editing another squad\'s manifest to claim its product is refused (registry owner wins)', ok, d)
check('(g) none of the refused actions registered anything', {n: sorted(q['versions']) for n, q in dp.load_registry()['products'].items()} == versions_before, '')
aud = [json.loads(l) for l in open(f'{SB}/audit.log')]
check('(g) audit log records squad and actor for every build and promote', aud and all(x['squad'] and x['actor'] for x in aud)
      and {'build', 'promote'} <= {x['action'] for x in aud}, f'{len(aud)} entries')

# (h) releases while squads migrate to a new core in parallel
dp.cut_release(squad='platform', notes='test: baseline before migration', verbose=False)
r_base = dp.resolve_release()[0]
if os.path.exists(STOP):
    os.remove(STOP)
readers = [subprocess.Popen([PY, __file__, '--reader-release'], stdout=subprocess.PIPE, text=True) for _ in range(3)]
for r in readers:
    assert r.stdout.readline().startswith('READY')
# platform publishes and promotes a new core; no consumer uses it yet
dp.build(CORE, '1.2.0', notes='test: new core (same data) for the migration', verbose=False, squad='platform', promote_after=True, cut_release_after=True)
reg = dp.load_registry(); rel = reg['releases'][reg['current_release']]['products']
check('(h) promoting a new core does not put it in the release while consumers pin the old one', reg['products'][CORE]['current'] == '1.2.0' and rel[CORE] == '1.0.0',
      f"core current {reg['products'][CORE]['current']}, release {reg['current_release']} core {rel[CORE]}")
# finance moves first: the release must NOT mix cores
dp.build('sales_margin_pnl', '1.3.0', upstream={CORE: '1.2.0'}, notes='test: finance adopts core 1.2.0', verbose=False, squad='finance',
         promote_after=True, cut_release_after=True)
reg = dp.load_registry(); rel = reg['releases'][reg['current_release']]['products']
problems = dp.check_release(dp.compose_release(reg), reg)
check('(h) one squad on the new core blocks the release; readers keep a release with one core', rel[CORE] == '1.0.0' and rel['sales_margin_pnl'] != '1.3.0'
      and any('squad ops must rebuild ops_delivery_performance' in x for x in problems), f'{len(problems)} problems, e.g. {problems[0][:120] if problems else None}')
try:
    dp.cut_release(squad='finance', verbose=False); ok = False; d = 'cut succeeded?!'
except dp.ReleaseBlocked as ex:
    ok = True; d = f'{len(ex.problems)} problems'
check('(h) an explicit cut of the mixed state is refused (ReleaseBlocked)', ok, d)
# the other squads catch up in parallel; each promote tries to cut a release
t0 = time.time()
plan = [('finance', 'customer_revenue_concentration', '1.1.0'), ('finance', 'order_backlog', '1.1.0'),
        ('ops', 'ops_delivery_performance', '1.1.0'), ('ops', 'ops_inventory_supply_coverage', '1.2.0')]
ps = [cli(s, 'build', n, v, '--upstream', f'{CORE}=1.2.0', '--promote', '--notes', 'test: adopt core 1.2.0') for s, n, v in plan]
outs = [p.communicate() for p in ps]
reg = dp.load_registry(); rel = reg['releases'][reg['current_release']]['products']
auto = rel[CORE] == '1.2.0'
if not auto:   # the last two promotes may race; one explicit cut settles it
    dp.cut_release(squad='platform', verbose=False)
    reg = dp.load_registry(); rel = reg['releases'][reg['current_release']]['products']
check('(h) once every consumer is on the new core, a release with it is cut and published', all(p.returncode == 0 for p in ps) and rel[CORE] == '1.2.0'
      and not dp.check_release(rel, reg), f"rcs {[p.returncode for p in ps]} in {time.time()-t0:.1f}s; release {reg['current_release']} {'auto-cut on promote' if auto else 'cut explicitly'}: {rel}")
time.sleep(2)
open(STOP, 'w').close()
outs = [json.loads(r.communicate()[0].strip().splitlines()[-1]) for r in readers]
seen = sorted(set(k for o in outs for k in o['seen'])); n = sum(o['n'] for o in outs)
nerr = sum(o['n_errors'] for o in outs); ninc = sum(o['n_inconsistent'] for o in outs)
check('(h) release readers during the whole migration: zero errors, zero mixed-core snapshots, totals always reconcile',
      nerr == 0 and ninc == 0 and n > 0 and any('core=1.0.0' in s for s in seen) and any('core=1.2.0' in s for s in seen),
      f'{n} snapshots read, releases seen {seen}, errors {nerr} {[o["errors"] for o in outs if o["errors"]][:1]}, inconsistent {ninc} {[o["inconsistent"] for o in outs if o["inconsistent"]][:1]}')

# (i) a version in the current release cannot be withdrawn
dp.promote('sales_margin_pnl', '1.1.0', squad='finance', verbose=False)      # product pointer moves back; release still holds 1.3.0
reg = dp.load_registry()
in_rel = reg['releases'][reg['current_release']]['products']['sales_margin_pnl']
ok, d = refused(lambda: dp.withdraw('sales_margin_pnl', in_rel, squad='finance'), 'current release')
check(f'(i) withdrawing sales_margin_pnl v{in_rel} (not current, but in the current release) is refused', ok and in_rel == '1.3.0', d)
dp.promote('sales_margin_pnl', '1.3.0', squad='finance', verbose=False)

# (j) release tests catch inconsistent data even if pin checks were bypassed
rid, sel = dp.resolve_release()
bad = dict(sel, sales_margin_pnl='1.2.0')            # P&L built on the hostile x2 core, paired with the real core
res = dp.run_release_tests(bad)
failed = [n for n, ok, _ in res if not ok]
check('(j) cross-product tests fail for a P&L built on a different core than the release', 'release: P&L net revenue = core net revenue' in failed
      and 'release: customer revenue total = P&L net revenue' in failed, f'{len(failed)} failed: {failed[:3]}')
check('(j) and pass for the real release', all(ok for _, ok, _ in dp.run_release_tests(sel)), rid)

# (k) default upstream pin: a build without --upstream takes the dep's version in the current release, not its `current`
dp.build(CORE, '1.3.0', notes='test: new core promoted but not yet in any release', verbose=False, squad='platform')
dp.promote(CORE, '1.3.0', squad='platform', verbose=False)                  # no release cut
reg = dp.load_registry(); rid_k = reg['current_release']; rel_k = dict(reg['releases'][rid_k]['products'])
p = cli('finance', 'build', 'order_backlog', '1.2.0', '--notes', 'test: no --upstream given'); o = p.communicate()
reg = dp.load_registry(); e = reg['products']['order_backlog']['versions'].get('1.2.0')
check('(k) build without --upstream pins the core in the current release (1.2.0), not the newer current core (1.3.0)',
      p.returncode == 0 and e and e['upstream'] == {CORE: rel_k[CORE]} == {CORE: '1.2.0'} and reg['products'][CORE]['current'] == '1.3.0',
      f"rc={p.returncode}, pinned {e and e['upstream']}, core current {reg['products'][CORE]['current']}")
check('(k) promoting a core without cutting a release leaves the release unchanged', reg['current_release'] == rid_k
      and reg['releases'][rid_k]['products'] == rel_k, rid_k)

# (l) crashed build (kill -9 mid-build): nothing is published, and the stale reservation does not block a retry
OB_DIR = f'{SB}/marts/order_backlog'
reg_before = dp.load_registry()
p = cli('finance', 'build', 'order_backlog', '1.3.0', '--notes', 'test: this build is killed')
tmp_l = f'{SB}/.tmp/order_backlog-v1.3.0-{p.pid}.duckdb'
t_end = time.time() + 60
while time.time() < t_end and p.poll() is None and not (os.path.exists(f'{OB_DIR}/.reserve-v1.3.0') and os.path.exists(tmp_l)):
    time.sleep(0.01)
time.sleep(0.3)                                    # let it write into the temp file
killed = p.poll() is None
if killed:
    os.kill(p.pid, signal.SIGKILL)
p.communicate()
reg = dp.load_registry()
stale = os.path.exists(f'{OB_DIR}/.reserve-v1.3.0')
check('(l) build killed with SIGKILL mid-build publishes nothing (no registry entry, no version file, current unchanged)',
      killed and '1.3.0' not in reg['products']['order_backlog']['versions'] and not os.path.exists(f'{OB_DIR}/v1.3.0/order_backlog.duckdb')
      and reg['products']['order_backlog']['current'] == reg_before['products']['order_backlog']['current']
      and reg['current_release'] == reg_before['current_release'],
      f'killed={killed} rc={p.returncode}, stale reservation left={stale}')
leftover_l = [x for x in (tmp_l, tmp_l + '.wal', f'{SB}/.tmp/spill-{p.pid}') if os.path.exists(x)]
p2 = cli('finance', 'build', 'order_backlog', '1.3.0', '--notes', 'test: retry after crashed build'); o2 = p2.communicate()
e = dp.load_registry()['products']['order_backlog']['versions'].get('1.3.0')
check('(l) a retry of the same version reclaims the dead build\'s reservation and publishes', p2.returncode == 0 and e
      and e['checksum_sha256'] == sha(f'{OB_DIR}/v1.3.0/order_backlog.duckdb') and not os.path.exists(f'{OB_DIR}/.reserve-v1.3.0'),
      f'rc={p2.returncode} {o2[1].strip()[:90]}')
print('NOTE (l) temp files left by the killed build (not cleaned by the retry):',
      [os.path.relpath(x, SB) for x in leftover_l if os.path.exists(x)] or 'none', flush=True)
for x in leftover_l:                                # keep later leftover checks meaningful
    shutil.rmtree(x, ignore_errors=True) if os.path.isdir(x) else os.remove(x)

# (m) promotes racing another squad's build registration: no lost registry update either way
aud_n = lambda: [json.loads(l) for l in open(f'{SB}/audit.log')]
n_prom0 = sum(1 for x in aud_n() if x['action'] == 'promote' and x.get('product') == 'order_backlog')
vers_before = {n: set(q['versions']) for n, q in dp.load_registry()['products'].items()}
bp = cli('finance', 'build', 'customer_revenue_concentration', '1.2.0', '--notes', 'test: registers while promotes run')
flips = 0; vv = ['1.2.0', '1.1.0']; perr = None
try:
    while bp.poll() is None:
        dp.promote('order_backlog', vv[flips % 2], squad='finance', verbose=False); flips += 1
except Exception as ex:
    perr = repr(ex)
bo, be = bp.communicate()
reg = dp.load_registry(); e = reg['products']['customer_revenue_concentration']['versions'].get('1.2.0')
n_prom = sum(1 for x in aud_n() if x['action'] == 'promote' and x.get('product') == 'order_backlog') - n_prom0
lost = [f'{n} v{v}' for n, vs in vers_before.items() for v in vs if v not in reg['products'][n]['versions']]
check('(m) %d promotes racing a parallel build: build registered, last promote in effect, every promote audited, nothing lost' % flips,
      perr is None and bp.returncode == 0 and flips > 0 and e and e['checksum_sha256'] == sha(f"{SB}/{e['file']}")
      and reg['products']['order_backlog']['current'] == vv[(flips - 1) % 2] and n_prom == flips and not lost,
      f'build rc={bp.returncode}, promote error {perr}, audited promotes {n_prom}, lost {lost}')
dp.promote('order_backlog', '1.1.0', squad='finance', verbose=False)

# (n) deprecate / withdraw guards
ok, d = refused(lambda: dp.withdraw(CORE, '1.2.0', squad='platform'), 'current downstream versions pin it')
check('(n) withdrawing a core version that current downstream versions pin is refused', ok, d)
ok, d = refused(lambda: dp.withdraw(CORE, '1.3.0', squad='platform'), 'is current')
ok2, d2 = refused(lambda: dp.deprecate('order_backlog', '1.1.0', squad='finance'), 'is current')
check('(n) withdrawing or deprecating the current version is refused', ok and ok2, f'{d} / {d2}')
dp.deprecate('sales_margin_pnl', '1.1.0', note='test: superseded', squad='finance')
dep_rev = dp.connect('sales_margin_pnl', '1.1.0').execute('SELECT sum(net_revenue) FROM marts.sales_margin_pnl').fetchone()[0]
ok, d = refused(lambda: dp.promote('sales_margin_pnl', '1.1.0', squad='finance'), 'cannot promote a deprecated')
check('(n) a deprecated version stays readable but cannot be promoted', abs(float(dep_rev) - 218102223885.0) < 0.01 and ok, d)
dp.withdraw(CORE, '1.1.0', note='test: hostile x2 core', squad='platform')     # only non-current sales_margin_pnl 1.2.0 pins it
ok1, d1 = refused(lambda: dp.build('sales_margin_pnl', '1.5.0', upstream={CORE: '1.1.0'}, allow_untested_upstream=True,
                                   squad='finance', verbose=False), 'withdrawn')
ok2, d2 = refused(lambda: dp.promote(CORE, '1.1.0', squad='platform'), 'cannot promote a withdrawn')
ok3, d3 = refused(lambda: dp.connect(CORE, '1.1.0'), 'withdrawn')
check('(n) a withdrawn version cannot be built on, promoted or opened', ok1 and ok2 and ok3
      and '1.5.0' not in dp.load_registry()['products']['sales_margin_pnl']['versions'], f'{d1} / {d2} / {d3}')

# (o) a breaking upstream schema change (column dropped) fails the downstream build cleanly and changes nothing
dp.build(CORE, '1.4.0', skip_tests=True, extra_sql='ALTER TABLE core.fact_order_line DROP COLUMN net_revenue;',
         notes='test: breaking change, net_revenue dropped', verbose=False, squad='platform')
reg_before = dp.load_registry()
try:
    dp.build('sales_margin_pnl', '1.4.0', upstream={CORE: '1.4.0'}, allow_untested_upstream=True,
             notes='test: downstream on a breaking core', verbose=False, squad='finance'); ok = False; d = 'built?!'
except Exception as ex:
    ok = True; d = f'{type(ex).__name__}: {str(ex).splitlines()[0][:100]}'
reg = dp.load_registry()
left = [f for f in os.listdir(f'{SB}/.tmp') if f.startswith('sales_margin_pnl-v1.4.0')] + \
       [f for f in os.listdir(f'{SB}/marts/sales_margin_pnl') if f in ('.reserve-v1.4.0', 'v1.4.0')]
check('(o) downstream build on a core with a dropped column fails', ok, d)
check('(o) ... and leaves nothing behind: not registered, no file, no reservation or temp file', '1.4.0' not in reg['products']['sales_margin_pnl']['versions']
      and not left, f'leftovers {left}')
cur_rev = dp.connect('sales_margin_pnl').execute('SELECT sum(net_revenue) FROM marts.sales_margin_pnl').fetchone()[0]
check('(o) ... and current, release and readers are unaffected', reg['products']['sales_margin_pnl']['current'] == reg_before['products']['sales_margin_pnl']['current']
      and reg['current_release'] == reg_before['current_release'] and abs(float(cur_rev) - 218102223885.0) < 0.01, f'current reads {cur_rev}')

# (p) an upstream file changed in place is detected: builds and promotes refuse it, verify flags it
f13 = f"{SB}/{dp.load_registry()['products'][CORE]['versions']['1.3.0']['file']}"
assert os.stat(f13).st_nlink == 1 and (CORE, '1.3.0') not in real_before, 'refusing to tamper with a file shared with the real store'
os.chmod(f13, 0o644)
with open(f13, 'ab') as fh:
    fh.write(b'\0' * 4096)
os.chmod(f13, 0o444)
ok1, d1 = refused(lambda: dp.build('order_backlog', '1.4.0', upstream={CORE: '1.3.0'}, squad='finance', verbose=False), 'file size differs')
ok2, d2 = refused(lambda: dp.promote(CORE, '1.3.0', squad='platform'), 'file size differs')
with contextlib.redirect_stdout(io.StringIO()):
    bad_v = dp.verify()
check('(p) a tampered upstream file is refused by build and promote', ok1 and ok2 and '1.4.0' not in dp.load_registry()['products']['order_backlog']['versions'], f'{d1} / {d2}')
check('(p) verify flags exactly the tampered file', bad_v == [(CORE, '1.3.0')], str(bad_v))

# (q) requirements and strict ownership
def as_run(rid, fn):
    os.environ['DP_REQ'] = rid
    try:
        return fn()
    finally:
        os.environ.pop('DP_REQ')
reg_fn = lambda product, owner=None: dp.register_requirement(product, 'Title', 'Question?', owner)
ok, d = refused(lambda: reg_fn('order_backlog', 'ops'), "owned by squad 'finance'")
check("(q) a requirement for finance's product cannot be given to ops", ok, d)
r1 = reg_fn('order_backlog')
check('(q) without an owner given, an existing product locks to its registry owner', (r1['owner'], r1['kind']) == ('finance', 'change'), r1['id'])
ok, d = refused(lambda: reg_fn('order_backlog'), 'already has an open requirement')
check('(q) a second open requirement for the same product is refused', ok, d)
ok, d = refused(lambda: reg_fn('returns_x'), 'name its owning squad')
check('(q) a new product without an owner is refused', ok, d)
ok, d = refused(lambda: reg_fn('returns_x', 'platform'), 'belongs to a product squad')
check('(q) a new data product cannot be given to platform', ok, d)
ok, d = refused(lambda: reg_fn('ops_returns_x', 'finance'), "belong to squad 'ops'"); ok2, d2 = refused(lambda: reg_fn('returns_x', 'ops'), "belong to squad 'ops'")
check('(q) the ops_ name prefix and squad ops go together', ok and ok2, d)
ok, d = refused(lambda: reg_fn('../evil', 'finance'), 'bad product name'); ok2, _ = refused(lambda: dp.load_requirement('../../squads'), 'bad requirement id')
check('(q) names and ids that are not plain identifiers are refused', ok and ok2, d)
man = dict(dp.PRODUCTS['order_backlog'], name='returns_x')
dp.PRODUCTS['returns_x'] = man
ok, d = refused(lambda: dp.build('returns_x', '1.0.0', squad='finance', verbose=False), 'without an open requirement')
check('(q) a new product cannot be built without a requirement', ok, d)
del dp.PRODUCTS['returns_x']; r2 = reg_fn('returns_x', 'finance'); dp.PRODUCTS['returns_x'] = dict(man, owner='ops')
ok, d = refused(lambda: dp.build('returns_x', '1.0.0', squad='ops', verbose=False), "gives returns_x to squad 'finance'")
check('(q) a manifest naming another squad cannot take over a registered requirement', ok, d)
dp.PRODUCTS['returns_x'] = man
ok, d = refused(lambda: as_run(r2['id'], lambda: dp.build('sales_margin_pnl', '7.0.0', squad='finance', verbose=False)), 'launched for')
check("(q) a launched squad cannot build another product, even its own squad's", ok, d)
as_run(r2['id'], lambda: dp.build('returns_x', '1.0.0', squad='finance', verbose=False))
check('(q) the owning squad builds the new product for its requirement', dp.load_registry()['products']['returns_x']['owner'] == 'finance', r2['id'])
ok, d = refused(lambda: dp.promote('returns_x', '1.0.0', squad='finance'), 'is not approved')
check('(q) promote before approval is refused', ok, d)
ok, d = refused(lambda: as_run(r2['id'], lambda: dp.approve_requirement(r2['id'], '1.0.0', 'finance')), 'belongs to a person')
check('(q) a launched squad cannot approve its own requirement', ok, d)
ok, d = refused(lambda: as_run(r2['id'], lambda: dp.cut_release('finance', verbose=False)), 'not approved yet')
check('(q) a launched squad cannot change releases before approval', ok, d)
ok, d = refused(lambda: dp.approve_requirement(r2['id'], '1.0.0', 'ops'), 'owned by squad'); ok2, d2 = refused(lambda: dp.approve_requirement(r1['id'], '1.0.0', 'finance'), 'cannot be approved' if dp.resolve('order_backlog')[0] == '1.0.0' else 'before')
check('(q) approval by another squad, or of a version older than the requirement, is refused', ok and ok2, f'{d} / {d2}')
ok, d = refused(lambda: dp.transfer('order_backlog', 'finance', squad='finance'), 'owner is locked')
check('(q) ownership cannot be transferred while a requirement is open', ok, d)
dp.approve_requirement(r2['id'], '1.0.0', 'finance'); dp.build('returns_x', '1.0.1', squad='finance', verbose=False)
ok, d = refused(lambda: dp.promote('returns_x', '1.0.1', squad='finance'), 'approved: v1.0.0')
check('(q) only the approved version can be promoted', ok, d)
as_run(r2['id'], lambda: dp.promote('returns_x', '1.0.0', squad='finance'))
check('(q) promoting the approved version delivers the requirement', dp.list_requirements('returns_x')[0]['state'] == 'delivered')
dp.reject_requirement(r1['id'], 'not needed', 'finance')
check('(q) a rejected requirement frees the product', dp.open_requirement('order_backlog') is None and reg_fn('order_backlog')['owner'] == 'finance')
qa = [json.loads(l) for l in open(f'{SB}/audit.log')]
check('(q) every decision is in the audit log', {'requirement_registered', 'requirement_approved', 'requirement_rejected'} <= {x['action'] for x in qa})
del dp.PRODUCTS['returns_x']

# real store untouched
bad = [k for k, h in real_before.items() if sha(f"{REAL}/{reg0['products'][k[0]]['versions'][k[1]]['file']}") != h]
reg_real = json.load(open(f'{REAL}/registry.json'))
check('real store: all published file checksums unchanged, registry untouched', not bad and reg_real == reg0, f'{len(real_before)} files')
shutil.rmtree(SB, ignore_errors=True)
f = [r for r in results if not r[1]]
print(f'\nCONCURRENCY TESTS: {len(results)-len(f)} passed, {len(f)} failed')
sys.exit(1 if f else 0)
