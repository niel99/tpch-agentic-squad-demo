#!/usr/bin/env python3
"""dp.py - immutable, versioned, squad-owned data products on DuckDB, read through consistent releases.

Layout  : store/<layer>/<product>/v<MAJOR.MINOR.PATCH>/<product>.duckdb  (one file per product version, read-only once published)
Registry: store/registry.json  (atomic replace under an flock): versions, `current` pointer per product, owner per product,
          releases (immutable consistent sets of product versions) and the `current_release` pointer.
Products: products/<product>.json, one manifest per product (owner squad, SQL, tests, deps). Squads: squads.json.
Audit   : store/audit.log, one JSON line per state change (build, promote, deprecate, withdraw, transfer, release).

Rules   : a published file is never modified or deleted; a rebuild is a NEW version; builds read upstream only from
          pinned, published, read-only versions; only the owning squad may build/promote/deprecate/withdraw a product;
          a release contains one version per product and every pin inside it matches the release (one core for all),
          and it passes the cross-product tests in tests/release/ before readers can see it.
Reading : connect_release() = one consistent snapshot of every product (recommended); connect(p, 'release'|'current'|'1.2.0').
Acting  : state changes need the acting squad: --as <squad> (and optionally --actor <agent>) or DP_SQUAD / DP_ACTOR.

Library : from dp import connect, connect_release, build, promote, cut_release, publish_release, deprecate, withdraw, ...
CLI     : python3 dp.py --help
Env     : DP_STORE (store root, default data_products/store), DP_RAW (raw tpch db, default tpch_sf1.duckdb)
"""
import sys, os, re, json, time, glob, getpass, hashlib, fcntl, datetime, argparse, contextlib, shutil
sys.path.append('/Users/niel/Library/Python/3.13/lib/python/site-packages')
import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STORE = os.environ.get('DP_STORE', f'{HERE}/store')
RAW = os.environ.get('DP_RAW', f'{ROOT}/tpch_sf1.duckdb')
PRODUCTS_DIR = f'{HERE}/products'
SQUADS_FILE = f'{HERE}/squads.json'
RELEASE_TESTS_DIR = f'{HERE}/tests/release'
SEMVER = re.compile(r'^\d+\.\d+\.\d+$')
REGISTRY_SCHEMA_VERSION = 2


class DPError(Exception):
    pass


class ReleaseBlocked(DPError):
    """The candidate release is not consistent; .problems lists why (and which squad must act)."""
    def __init__(self, problems):
        self.problems = problems
        super().__init__('release blocked:\n  - ' + '\n  - '.join(problems))


# ---- product catalogue and squads (one manifest file per product, so squads never edit a shared definition) ---------
def _load_products():
    out = {}
    for f in sorted(glob.glob(f'{PRODUCTS_DIR}/*.json')):
        m = json.load(open(f))
        name = m.get('name')
        if name != os.path.basename(f)[:-5]:
            raise DPError(f'{f}: "name" must equal the file name')
        missing = [k for k in ('owner', 'layer', 'schemas', 'sql', 'tests', 'deps', 'doc') if k not in m]
        if missing:
            raise DPError(f'{f}: missing keys {missing}')
        m.setdefault('raw', True)
        out[name] = m
    return out


def _topo_order(products):
    order, done, active = [], set(), set()

    def visit(p):
        if p in done:
            return
        if p in active:
            raise DPError(f'dependency cycle at {p}')
        active.add(p)
        for d in products[p]['deps']:
            if d not in products:
                raise DPError(f'{p} depends on unknown product {d}')
            visit(d)
        active.discard(p)
        done.add(p)
        order.append(p)
    for p in sorted(products, key=lambda n: (products[n]['sql'][0], n)):   # stable: by first SQL file, then name
        visit(p)
    return order


def _load_squads():
    return json.load(open(SQUADS_FILE))['squads']


PRODUCTS = _load_products()
BUILD_ORDER = _topo_order(PRODUCTS)
SQUADS = _load_squads()
for _p, _m in PRODUCTS.items():
    if _m['owner'] not in SQUADS:
        raise DPError(f"products/{_p}.json: owner '{_m['owner']}' is not a squad in squads.json")


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _vkey(v):
    return tuple(int(x) for x in v.split('.'))


def _sha256(path, chunk=8 << 20):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def version_path(product, version):
    return f"{STORE}/{PRODUCTS[product]['layer']}/{product}/v{version}/{product}.duckdb"


# ---- acting squad and ownership ----------------------------------------------------------------------------------
def acting(squad=None, actor=None):
    """-> (squad, actor). Squad from the argument or DP_SQUAD; actor from the argument or DP_ACTOR (must be a member of
    the squad when given), else the OS user. This is an accountability check on a shared local filesystem, not access
    control: it stops a squad from changing another squad's product by mistake and records who did what."""
    squad = squad or os.environ.get('DP_SQUAD')
    actor = actor or os.environ.get('DP_ACTOR')
    if not squad:
        raise DPError(f'no acting squad: pass --as <squad> or set DP_SQUAD (squads: {", ".join(SQUADS)})')
    if squad not in SQUADS:
        raise DPError(f'unknown squad {squad!r} (squads: {", ".join(SQUADS)})')
    if actor and not actor.startswith('user:') and actor not in SQUADS[squad]['members']:   # 'user:<os user>' = default identity
        raise DPError(f'{actor!r} is not a member of squad {squad!r} (members: {SQUADS[squad]["members"]})')
    return squad, actor or f'user:{getpass.getuser()}'


def owner_of(product, reg=None):
    """Registry owner once the product is registered (authoritative), else the manifest owner. A manifest that
    disagrees with the registry is refused: ownership moves only through transfer(), run by the current owner."""
    if product not in PRODUCTS:
        raise DPError(f'unknown product {product}')
    reg = reg if reg is not None else load_registry()
    man = PRODUCTS[product]['owner']
    p = reg['products'].get(product)
    reg_owner = p.get('owner') if p else None
    if reg_owner and reg_owner != man:
        raise DPError(f"{product}: products/{product}.json says owner '{man}' but the registry says '{reg_owner}'; "
                      f"ownership moves only via `dp.py --as {reg_owner} transfer {product} {man}`")
    return reg_owner or man


def _require_owner(product, squad, action, reg=None):
    o = owner_of(product, reg)
    if o != squad:
        raise DPError(f"squad '{squad}' may not {action} {product}: it is owned by squad '{o}'. Read it freely; "
                      f"to change it, file a request in data_products/requests/ for squad '{o}'")


def _audit(action, squad, actor, **kw):
    """Append-only log; called while the registry lock is held so entries are in commit order."""
    rec = dict(at=_now(), action=action, squad=squad, actor=actor, **kw)
    with open(f'{STORE}/audit.log', 'a') as f:
        f.write(json.dumps(rec, sort_keys=True) + '\n')


# ---- registry ------------------------------------------------------------------------------------------------------
def _reg_path():
    return f'{STORE}/registry.json'


def load_registry():
    """Readers never lock: the file is replaced atomically, so they see the old or the new document, never a partial one."""
    try:
        with open(_reg_path()) as f:
            reg = json.load(f)
    except FileNotFoundError:
        reg = {'schema_version': REGISTRY_SCHEMA_VERSION, 'products': {}}
    reg.setdefault('releases', {})
    reg.setdefault('current_release', None)
    return reg


@contextlib.contextmanager
def _registry_txn():
    """Exclusive flock; yields the registry dict; atomically replaces registry.json on clean exit."""
    os.makedirs(STORE, exist_ok=True)
    with open(f'{STORE}/registry.lock', 'a+') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            reg = load_registry()
            yield reg
            tmp = f'{_reg_path()}.{os.getpid()}.tmp'
            with open(tmp, 'w') as f:
                json.dump(reg, f, indent=2, sort_keys=True)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, _reg_path())
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


def resolve(product, version=None, allow_withdrawn=False):
    """-> (version, registry_entry, absolute_path). version None/'current' follows the product's current pointer;
    'release' takes the product's version in the current release."""
    if product not in PRODUCTS:
        raise DPError(f'unknown product {product}')
    reg = load_registry()
    p = reg['products'].get(product)
    if not p:
        raise DPError(f'{product}: no published versions')
    if version == 'release':
        rid = reg.get('current_release')
        if not rid:
            raise DPError('no current release (cut one: dp.py --as <squad> release cut)')
        version = reg['releases'][rid]['products'].get(product)
        if not version:
            raise DPError(f'{product} is not in release {rid}')
    if version in (None, 'current'):
        version = p.get('current')
        if not version:
            raise DPError(f'{product}: no current version (promote one)')
    e = p['versions'].get(version)
    if not e:
        raise DPError(f'{product}: version {version} not in registry')
    if e['status'] == 'withdrawn' and not allow_withdrawn:
        raise DPError(f'{product} v{version} is withdrawn')
    path = f"{STORE}/{e['file']}"
    if not os.path.exists(path):
        raise DPError(f'{product} v{version}: file missing at {path}')
    return version, e, path


def list_versions(product=None):
    reg = load_registry()
    rel = reg['releases'].get(reg.get('current_release') or '', {}).get('products', {})
    out = []
    for name, p in sorted(reg['products'].items()):
        if product and name != product:
            continue
        for v, e in sorted(p['versions'].items(), key=lambda kv: _vkey(kv[0])):
            out.append(dict(product=name, version=v, owner=p.get('owner'), current=(p.get('current') == v), in_release=(rel.get(name) == v),
                            **{k: e[k] for k in ('status', 'built_at', 'tests_passed', 'upstream')}))
    return out


def consumers(product, reg=None):
    """Every registered version that pins `product`, with its status and whether it is current / in the current release."""
    reg = reg if reg is not None else load_registry()
    rel = reg['releases'].get(reg.get('current_release') or '', {}).get('products', {})
    out = []
    for n, q in sorted(reg['products'].items()):
        for v, x in sorted(q['versions'].items(), key=lambda kv: _vkey(kv[0])):
            if product in x['upstream']:
                out.append(dict(consumer=n, version=v, owner=q.get('owner'), pins=x['upstream'][product], status=x['status'],
                                current=(q.get('current') == v), in_release=(rel.get(n) == v)))
    return out


# ---- connections ---------------------------------------------------------------------------------------------------
def _attach_ro(con, path, alias):
    con.execute(f"ATTACH '{path}' AS \"{alias}\" (READ_ONLY)")


def connect(product, version=None, deps=True, raw=False):
    """Read-only in-memory connection to ONE product. The product file is attached read-only and set as default catalog
    (so `marts.sales_margin_pnl` works); its pinned upstreams are attached read-only as up_<product>; raw (optional) as
    `raw`. version: None | 'current' | 'release' | '1.0.0'. Resolved ONCE here; the connection is then stable even if a
    pointer moves afterwards. To read several products together, use connect_release()."""
    ver, e, path = resolve(product, version)
    con = duckdb.connect(':memory:')
    _attach_ro(con, path, product)
    con.execute(f'USE "{product}"')
    if deps:
        for dep, dver in e['upstream'].items():
            _, _, dpath = resolve(dep, dver, allow_withdrawn=True)
            _attach_ro(con, dpath, f'up_{dep}')
    if raw:
        _attach_ro(con, RAW, 'raw')
    return con


# ---- tests ---------------------------------------------------------------------------------------------------------
def run_tests(con, product):
    """Run tests/<file> for the product on a connection prepared like connect(raw=True) / the build connection.
    Each test file returns rows (name, ok, detail). -> list of (name, ok, detail)"""
    res = []
    for f in PRODUCTS[product]['tests']:
        for name, ok, detail in con.execute(open(f'{HERE}/tests/{f}').read()).fetchall():
            res.append((name, bool(ok), detail))
    return res


def test(product, version=None, verbose=True):
    con = connect(product, version, deps=True, raw=True)
    res = run_tests(con, product)
    con.close()
    if verbose:
        for n, ok, d in res:
            print('PASS' if ok else 'FAIL', f'{product}:', n, '|', d)
    return res


# ---- build ---------------------------------------------------------------------------------------------------------
def _reserve(product, version):
    d = os.path.dirname(os.path.dirname(version_path(product, version)))
    os.makedirs(d, exist_ok=True)
    rp = f'{d}/.reserve-v{version}'
    for _ in range(2):
        try:
            fd = os.open(rp, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            return rp
        except FileExistsError:
            try:
                pid = int(open(rp).read() or 0)
                os.kill(pid, 0)
            except (ValueError, ProcessLookupError, FileNotFoundError):
                with contextlib.suppress(FileNotFoundError):
                    os.remove(rp)  # stale reservation from a dead process
                continue
            except PermissionError:
                pass
            raise DPError(f'{product} v{version}: another build holds the reservation (pid {pid})')
    raise DPError(f'{product} v{version}: could not reserve')


def default_upstream(dep, reg=None):
    """Version a build uses for `dep` when no pin is given: the dep's version in the current release (so a squad's
    rebuild never silently adopts an upstream that the other squads have not moved to), else the dep's current."""
    reg = reg if reg is not None else load_registry()
    rid = reg.get('current_release')
    if rid and dep in reg['releases'][rid]['products']:
        return reg['releases'][rid]['products'][dep]
    return 'current'


def build(product, new_version, upstream=None, notes='', skip_tests=False, extra_sql=None, promote_after=False, verbose=True,
          allow_untested_upstream=False, squad=None, actor=None, cut_release_after=False):
    """Build product as a NEW immutable version; only the owning squad may build. upstream: {dep: version|'current'}
    pins (default = the dep's version in the current release, else its current). Steps: ownership -> refuse if version
    exists/reserved -> pin+verify upstream -> build in temp file -> run product tests -> checkpoint, checksum, chmod a-w ->
    publish with an atomic no-replace link -> register (tests_passed, built_by recorded)."""
    if product not in PRODUCTS:
        raise DPError(f'unknown product {product}')
    squad, actor = acting(squad, actor)
    _require_owner(product, squad, 'build')
    if not SEMVER.match(new_version):
        raise DPError(f'bad version {new_version!r}; use MAJOR.MINOR.PATCH')
    spec = PRODUCTS[product]
    final = version_path(product, new_version)
    reg0 = load_registry()
    if os.path.exists(final) or new_version in reg0['products'].get(product, {}).get('versions', {}):
        raise DPError(f'{product} v{new_version} already exists; published versions are immutable - build a new version number')
    pins = {}
    for dep in spec['deps']:
        v = (upstream or {}).get(dep) or default_upstream(dep, reg0)
        pv, e, dpath = resolve(dep, v)
        if e['status'] in ('withdrawn',):
            raise DPError(f'upstream {dep} v{pv} is withdrawn')
        if not e['tests_passed'] and not allow_untested_upstream:
            raise DPError(f'upstream {dep} v{pv} has not passed its tests')
        if os.path.getsize(dpath) != e['size_bytes']:
            raise DPError(f'upstream {dep} v{pv}: file size differs from registry (corrupt?)')
        pins[dep] = pv
    rp = _reserve(product, new_version)
    tmpdir = f'{STORE}/.tmp'
    os.makedirs(tmpdir, exist_ok=True)
    tmp = f'{tmpdir}/{product}-v{new_version}-{os.getpid()}.duckdb'
    for x in (tmp, tmp + '.wal'):
        with contextlib.suppress(FileNotFoundError):
            os.remove(x)
    t0 = time.time()
    try:
        con = duckdb.connect(tmp)
        con.execute("SET memory_limit='%s'" % os.environ.get('DP_MEM', '5GB'))
        con.execute(f"SET temp_directory='{tmpdir}/spill-{os.getpid()}'")
        con.execute(f"ATTACH '{RAW}' AS raw (READ_ONLY)")
        for dep, v in pins.items():
            _, _, dpath = resolve(dep, v)
            _attach_ro(con, dpath, f'up_{dep}')
        # the build file is the connection's default catalog (named after the temp file stem); own schemas live there
        dbname = con.execute('SELECT current_database()').fetchone()[0]
        for s in spec['schemas']:
            con.execute(f'CREATE SCHEMA IF NOT EXISTS {s}')
        sql_text = ''
        for f in spec['sql']:
            txt = open(f'{HERE}/sql/{f}').read()
            sql_text += txt
            if verbose:
                print(f'  [{product} v{new_version}] running {f}', flush=True)
            con.execute(txt)
        if extra_sql:
            sql_text += extra_sql
            con.execute(extra_sql)
        results, passed = [], None
        if not skip_tests:
            results = run_tests(con, product)
            passed = all(ok for _, ok, _ in results)
            if verbose:
                for n, ok, d in results:
                    print('   ', 'PASS' if ok else 'FAIL', n, '|', d)
        else:
            passed = False
        counts = {}
        for s, t in con.execute(f"SELECT schema_name, table_name FROM duckdb_tables() WHERE database_name='{dbname}' ORDER BY 1,2").fetchall():
            counts[f'{s}.{t}'] = con.execute(f'SELECT count(*) FROM {s}.{t}').fetchone()[0]
        con.execute('CHECKPOINT')
        con.close()
        shutil.rmtree(f'{tmpdir}/spill-{os.getpid()}', ignore_errors=True)
        if not skip_tests and not passed:
            fails = [n for n, ok, _ in results if not ok]
            raise DPError(f'{product} v{new_version}: tests failed, NOT published: {fails}')
        if os.path.exists(tmp + '.wal'):
            raise DPError('unexpected WAL left after checkpoint')
        os.chmod(tmp, 0o444)
        digest = _sha256(tmp)
        size = os.path.getsize(tmp)
        os.makedirs(os.path.dirname(final), exist_ok=True)
        entry = dict(
            version=new_version, status='published', built_at=_now(), build_seconds=round(time.time() - t0, 1),
            built_by=dict(squad=squad, actor=actor),
            file=os.path.relpath(final, STORE), checksum_sha256=digest, size_bytes=size,
            build_script=['sql/' + f for f in spec['sql']],
            sql_hash=hashlib.sha256(sql_text.encode()).hexdigest(),
            tests_hash=hashlib.sha256(''.join(open(f'{HERE}/tests/{f}').read() for f in spec['tests']).encode()).hexdigest(),
            row_counts=counts, upstream=pins,
            raw_source=dict(path=os.path.relpath(RAW, ROOT), size_bytes=os.path.getsize(RAW), mtime=int(os.path.getmtime(RAW))) if spec['raw'] else None,
            tests_passed=bool(passed), tests_run=len(results), tests_skipped=bool(skip_tests),
            change_notes=notes, duckdb_version=duckdb.__version__, extra_sql=bool(extra_sql))
        with _registry_txn() as reg:
            _require_owner(product, squad, 'build', reg)          # re-check: ownership may have moved during the build
            prod = reg['products'].setdefault(product, dict(layer=spec['layer'], description=spec['doc'], current=None, versions={}))
            prod.setdefault('owner', spec['owner'])
            if new_version in prod['versions']:
                raise DPError(f'{product} v{new_version} was registered by another build')
            try:
                os.link(tmp, final)   # atomic, fails if the target exists: the arbiter for "exactly one wins"
            except FileExistsError:
                raise DPError(f'{product} v{new_version} already exists on disk; refusing to overwrite')
            prod['versions'][new_version] = entry
            _audit('build', squad, actor, product=product, version=new_version, upstream=pins, tests_passed=bool(passed), notes=notes)
        os.remove(tmp)
        if verbose:
            print(f'  published {product} v{new_version} ({size/1e6:.1f} MB, sha256 {digest[:12]}..., tests_passed={passed})', flush=True)
    finally:
        for x in (tmp, tmp + '.wal'):
            with contextlib.suppress(FileNotFoundError):
                os.remove(x)
        shutil.rmtree(f'{tmpdir}/spill-{os.getpid()}', ignore_errors=True)
        with contextlib.suppress(FileNotFoundError):
            os.remove(rp)
    if promote_after:
        promote(product, new_version, squad=squad, actor=actor, cut_release=cut_release_after, verbose=verbose)
    return entry


# ---- lifecycle -----------------------------------------------------------------------------------------------------
def promote(product, version, squad=None, actor=None, cut_release=False, verbose=True):
    """Move the product's `current` pointer (owning squad only). Requires tests_passed, status published/current, intact
    file, and pinned upstream versions that are not withdrawn and passed their tests. With cut_release=True, then tries
    to cut and publish a new release (a blocked release is reported, the promote still stands)."""
    squad, actor = acting(squad, actor)
    with _registry_txn() as reg:
        _require_owner(product, squad, 'promote', reg)
        p = reg['products'].get(product)
        e = p and p['versions'].get(version)
        if not e:
            raise DPError(f'{product} v{version} not found')
        if e['status'] in ('withdrawn', 'deprecated'):
            raise DPError(f'cannot promote a {e["status"]} version')
        if not e['tests_passed']:
            raise DPError(f'{product} v{version}: tests have not passed; refusing to promote')
        for dep, dv in e['upstream'].items():
            de = reg['products'][dep]['versions'][dv]
            if de['status'] == 'withdrawn':
                raise DPError(f'pinned upstream {dep} v{dv} is withdrawn')
            if not de['tests_passed']:
                raise DPError(f'pinned upstream {dep} v{dv} has not passed its tests; refusing to promote')
        if os.path.getsize(f"{STORE}/{e['file']}") != e['size_bytes']:
            raise DPError('file size differs from registry')
        old = p.get('current')
        if old and old != version:
            p['versions'][old]['status'] = 'published'
        p['current'] = version
        e['status'] = 'current'
        e['promoted_at'] = _now()
        e['promoted_by'] = dict(squad=squad, actor=actor)
        _audit('promote', squad, actor, product=product, version=version, previous=old)
    if cut_release:
        try_cut_release(squad, actor, notes=f'after promote {product} v{version}', verbose=verbose)
    return old


def _set_status(product, version, status, note, squad, actor):
    squad, actor = acting(squad, actor)
    with _registry_txn() as reg:
        _require_owner(product, squad, {'deprecated': 'deprecate', 'withdrawn': 'withdraw'}[status], reg)
        p = reg['products'].get(product)
        e = p and p['versions'].get(version)
        if not e:
            raise DPError(f'{product} v{version} not found')
        if p.get('current') == version:
            raise DPError(f'{product} v{version} is current; promote another version first')
        users = [(c['consumer'], c['version']) for c in consumers(product, reg) if c['pins'] == version and c['status'] == 'current']
        if status == 'withdrawn':
            if users:
                raise DPError(f'cannot withdraw: current downstream versions pin it: {users}')
            rid = reg.get('current_release')
            if rid and reg['releases'][rid]['products'].get(product) == version:
                raise DPError(f'cannot withdraw: {product} v{version} is in the current release {rid}; publish a release without it first')
        e['status'] = status
        e[f'{status}_at'] = _now()
        e[f'{status}_note'] = note
        e[f'{status}_by'] = dict(squad=squad, actor=actor)
        _audit(status, squad, actor, product=product, version=version, note=note)
        return users


def deprecate(product, version, note='', squad=None, actor=None):
    """Still readable; consumers are told to move. Never deletes anything. Owning squad only."""
    return _set_status(product, version, 'deprecated', note, squad, actor)


def withdraw(product, version, note='', squad=None, actor=None):
    """Not resolvable by default (e.g. wrong numbers). File is KEPT on disk for audit. Owning squad only; refused while
    a current downstream version or the current release uses it."""
    return _set_status(product, version, 'withdrawn', note, squad, actor)


def transfer(product, new_owner, squad=None, actor=None):
    """Hand a product to another squad. Run by the CURRENT owner after products/<product>.json names the new owner."""
    squad, actor = acting(squad, actor)
    if new_owner not in SQUADS:
        raise DPError(f'unknown squad {new_owner!r}')
    with _registry_txn() as reg:
        p = reg['products'].get(product)
        if not p:
            raise DPError(f'{product}: not registered; the manifest owner applies until the first build')
        cur = p.get('owner') or PRODUCTS[product]['owner']
        if cur != squad:
            raise DPError(f"only the current owner '{cur}' may transfer {product}")
        if PRODUCTS[product]['owner'] != new_owner:
            raise DPError(f"set \"owner\": \"{new_owner}\" in products/{product}.json first, then transfer")
        p['owner'] = new_owner
        _audit('transfer', squad, actor, product=product, previous_owner=cur, new_owner=new_owner)
    return cur


def verify(product=None):
    bad = []
    for r in list_versions(product):
        _, e, path = resolve(r['product'], r['version'], allow_withdrawn=True)
        ok = _sha256(path) == e['checksum_sha256'] and not os.access(path, os.W_OK)
        if not ok:
            bad.append((r['product'], r['version']))
        print('OK  ' if ok else 'BAD ', r['product'], r['version'])
    return bad


# ---- releases: consistent, tested snapshots of every product -------------------------------------------------------
def compose_release(reg=None, overrides=None):
    """Candidate {product: version}. Walk products consumers-first: a product nobody in the candidate depends on takes
    its `current`; a product others depend on takes the version they all pin (so promoting a new core does not by itself
    enter the release: it enters once every consumer is rebuilt on it). Disagreeing pins pick the upstream's current
    (else the highest pinned version); check_release then names the lagging consumers. overrides force versions."""
    reg = reg if reg is not None else load_registry()
    overrides = overrides or {}
    sel = {}
    for p in reversed(BUILD_ORDER):
        rp = reg['products'].get(p)
        if not rp or not rp['versions']:
            continue
        if p in overrides:
            sel[p] = overrides[p]
            continue
        pinned = {reg['products'][c]['versions'][cv]['upstream'][p] for c, cv in sel.items()
                  if p in reg['products'][c]['versions'][cv]['upstream']}
        if len(pinned) == 1:
            sel[p] = pinned.pop()
        elif pinned:
            cur = rp.get('current')
            sel[p] = cur if cur in pinned else max(pinned, key=_vkey)
        elif rp.get('current'):
            sel[p] = rp['current']
    return {p: sel[p] for p in BUILD_ORDER if p in sel}


def check_release(sel, reg=None):
    """-> list of problems (empty = consistent). Every version must exist, not be withdrawn, have passed its tests,
    and every pin must point at the version of that upstream that is in the release."""
    reg = reg if reg is not None else load_registry()
    problems = []
    for p, v in sel.items():
        e = reg['products'].get(p, {}).get('versions', {}).get(v)
        if not e:
            problems.append(f'{p} v{v}: not in the registry')
            continue
        own = reg['products'][p].get('owner') or PRODUCTS.get(p, {}).get('owner')
        if e['status'] == 'withdrawn':
            problems.append(f'{p} v{v} is withdrawn')
        if not e['tests_passed']:
            problems.append(f'{p} v{v} has not passed its tests')
        for dep, dv in e['upstream'].items():
            if dep not in sel:
                problems.append(f'{p} v{v} pins {dep} v{dv}, which is not in the release')
            elif sel[dep] != dv:
                problems.append(f'{p} v{v} (squad {own}) is built on {dep} v{dv} but the release has {dep} v{sel[dep]}: '
                                f'squad {own} must rebuild {p} with --upstream {dep}={sel[dep]} (or the release keeps the previous {dep})')
    return problems


def _release_test_files():
    out = []
    for f in sorted(glob.glob(f'{RELEASE_TESTS_DIR}/*.sql')):
        txt = open(f).read()
        m = re.search(r'^--\s*requires:\s*(.+)$', txt, re.M)
        out.append((os.path.basename(f), [x.strip() for x in m.group(1).split(',')] if m else [], txt))
    return out


def run_release_tests(sel, verbose=False):
    """Cross-product tests (tests/release/*.sql) on a connection with every product of `sel` attached read-only under its
    product name (e.g. sales_margin_pnl.marts.sales_margin_pnl) and raw as `raw`. A file whose `-- requires:` products
    are not all in `sel` is reported as skipped. -> list of (name, ok, detail)"""
    con = duckdb.connect(':memory:')
    for p, v in sel.items():
        _, _, path = resolve(p, v, allow_withdrawn=True)
        _attach_ro(con, path, p)
    _attach_ro(con, RAW, 'raw')
    res = []
    for name, req, txt in _release_test_files():
        missing = [r for r in req if r not in sel]
        if missing:
            res.append((f'{name}: skipped, release lacks {missing}', True, 'skipped'))
            continue
        for n, ok, d in con.execute(txt).fetchall():
            res.append((n, bool(ok), d))
    con.close()
    if verbose:
        for n, ok, d in res:
            print('   ', 'PASS' if ok else 'FAIL', n, '|', d)
    return res


def cut_release(squad=None, actor=None, overrides=None, notes='', publish=True, verbose=True):
    """Compose a candidate, check consistency, run the cross-product tests, then record it as an immutable release and
    (publish=True) move `current_release` to it. -> (release_id, created_new). Raises ReleaseBlocked when inconsistent.
    If the candidate equals an existing release, no new one is made (it is re-published if publish=True and it is not
    current). If another release was published while this one was being tested, this one is kept as a candidate and
    the pointer is not moved (no older composition overwrites a newer one)."""
    squad, actor = acting(squad, actor)
    overrides = overrides or {}
    reg = load_registry()
    for p, v in overrides.items():
        if p not in PRODUCTS or v not in reg['products'].get(p, {}).get('versions', {}):
            raise DPError(f'override {p}={v}: no such product version')
    base = reg.get('current_release')
    sel = compose_release(reg, overrides)
    if not sel:
        raise DPError('nothing to release: no product has a current version')
    problems = check_release(sel, reg)
    if problems:
        raise ReleaseBlocked(problems)
    existing = next((rid for rid, r in reg['releases'].items() if r['products'] == sel), None)
    if existing:
        if publish and existing != base:
            publish_release(existing, squad, actor)
        if verbose:
            print(f'release {existing} already holds exactly these versions' + (' (now current)' if publish else ''))
        return existing, False
    results = run_release_tests(sel, verbose=verbose)
    fails = [n for n, ok, _ in results if not ok]
    if fails:
        raise DPError(f'release candidate failed cross-product tests, NOT recorded: {fails}')
    with _registry_txn() as reg2:
        problems = check_release(sel, reg2)               # a version may have been withdrawn while testing
        if problems:
            raise ReleaseBlocked(problems)
        rid = f"r{max([int(k[1:]) for k in reg2['releases']] or [0]) + 1}"
        published = publish and reg2.get('current_release') == base
        reg2['releases'][rid] = dict(id=rid, products=sel, created_at=_now(), created_by=dict(squad=squad, actor=actor),
                                     notes=notes, previous=base, overrides=overrides or None,
                                     tests_run=len(results), tests_passed=True,
                                     published_at=[_now()] if published else [])
        if published:
            reg2['current_release'] = rid
        _audit('release_cut', squad, actor, release=rid, published=published, products=sel, notes=notes)
    if verbose:
        if published:
            print(f'release {rid} published (previous {base}): {sel}')
        elif publish:
            print(f'release {rid} recorded as a candidate: another release was published meanwhile; '
                  f'publish it with `dp.py --as {squad} release publish {rid}` if it is still wanted')
        else:
            print(f'release {rid} recorded (not published): {sel}')
    return rid, True


def try_cut_release(squad=None, actor=None, notes='', verbose=True):
    """cut_release that reports a blocked release instead of raising (used after promote). -> release id or None."""
    try:
        return cut_release(squad, actor, notes=notes, verbose=verbose)[0]
    except ReleaseBlocked as ex:
        if verbose:
            cur = load_registry().get('current_release')
            print(f'no new release; readers stay on {cur}. {ex}')
        return None


def publish_release(rid, squad=None, actor=None):
    """Point `current_release` at an existing release (e.g. roll back). Re-checked for consistency and withdrawals."""
    squad, actor = acting(squad, actor)
    with _registry_txn() as reg:
        r = reg['releases'].get(rid)
        if not r:
            raise DPError(f'release {rid} not found')
        problems = check_release(r['products'], reg)
        if problems:
            raise ReleaseBlocked(problems)
        old = reg.get('current_release')
        reg['current_release'] = rid
        r.setdefault('published_at', []).append(_now())
        _audit('release_publish', squad, actor, release=rid, previous=old)
    return old


def resolve_release(release=None):
    """-> (release_id, {product: version}) for `release` or the current release; refuses one holding a withdrawn version."""
    reg = load_registry()
    rid = release or reg.get('current_release')
    if not rid:
        raise DPError('no current release (cut one: dp.py --as <squad> release cut)')
    r = reg['releases'].get(rid)
    if not r:
        raise DPError(f'release {rid} not found')
    bad = [f'{p} v{v}' for p, v in r['products'].items() if reg['products'][p]['versions'][v]['status'] == 'withdrawn']
    if bad:
        raise DPError(f'release {rid} contains withdrawn versions {bad}; read a newer release')
    return rid, dict(r['products'])


def connect_release(release=None, raw=False):
    """Read-only, in-memory connection to ONE consistent snapshot of every product: the release is resolved once, each
    product version is attached read-only under its product name, and every table is exposed as a view under its usual
    name (core.fact_order_line, marts.sales_margin_pnl, ops.delivery_performance, ...), so cross-product joins use one
    core. `SELECT * FROM release_info` shows the release id, product versions and owners behind the connection."""
    rid, sel = resolve_release(release)
    reg = load_registry()
    con = duckdb.connect(':memory:')
    seen = {}
    for p, v in sel.items():
        _, _, path = resolve(p, v)
        _attach_ro(con, path, p)
        for s, t in con.execute(f"SELECT schema_name, table_name FROM duckdb_tables() WHERE database_name='{p}'").fetchall():
            if (s, t) in seen:
                raise DPError(f'{s}.{t} exists in both {seen[(s, t)]} and {p}')
            seen[(s, t)] = p
            con.execute(f'CREATE SCHEMA IF NOT EXISTS memory."{s}"')
            con.execute(f'CREATE VIEW memory."{s}"."{t}" AS SELECT * FROM "{p}"."{s}"."{t}"')
    con.execute('CREATE TABLE memory.main.release_info (release_id VARCHAR, product VARCHAR, version VARCHAR, owner VARCHAR)')
    con.executemany('INSERT INTO memory.main.release_info VALUES (?, ?, ?, ?)',
                    [(rid, p, v, reg['products'][p].get('owner')) for p, v in sel.items()])
    if raw:
        _attach_ro(con, RAW, 'raw')
    con.execute('USE memory')
    return con


def list_releases():
    reg = load_registry()
    return [dict(r, current=(reg.get('current_release') == rid)) for rid, r in sorted(reg['releases'].items(), key=lambda kv: int(kv[0][1:]))]


def migrate(squad=None, actor=None):
    """Registry v1 -> v2: record each product's owner from its manifest, add the releases section. Idempotent."""
    squad, actor = acting(squad, actor)
    with _registry_txn() as reg:
        changed = []
        for p, q in reg['products'].items():
            if 'owner' not in q and p in PRODUCTS:
                q['owner'] = PRODUCTS[p]['owner']
                changed.append((p, q['owner']))
        reg['schema_version'] = REGISTRY_SCHEMA_VERSION
        _audit('migrate', squad, actor, owners_set=changed, schema_version=REGISTRY_SCHEMA_VERSION)
    return changed


# ---- CLI -----------------------------------------------------------------------------------------------------------
def _pins(items):
    return dict(x.split('=', 1) for x in (items or []))


def main(argv=None):
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('--as', dest='squad', default=argparse.SUPPRESS, help='acting squad (or DP_SQUAD)')
    common.add_argument('--actor', default=argparse.SUPPRESS, help='acting agent/person, must be a squad member (or DP_ACTOR)')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, parents=[common])
    sp = ap.add_subparsers(dest='cmd', required=True)
    b = sp.add_parser('build', parents=[common], help='build a new version (owning squad)'); b.add_argument('product'); b.add_argument('version')
    b.add_argument('--upstream', action='append', help='dep=version pin (default: dep version in the current release, else its current)')
    b.add_argument('--notes', default=''); b.add_argument('--skip-tests', action='store_true'); b.add_argument('--allow-untested-upstream', action='store_true')
    b.add_argument('--promote', action='store_true', help='promote after a successful build, then try to cut a release')
    b.add_argument('--no-release', action='store_true', help='with --promote: do not try to cut a release')
    pr = sp.add_parser('promote', parents=[common], help='move current (owning squad), then try to cut a release'); pr.add_argument('product'); pr.add_argument('version')
    pr.add_argument('--no-release', action='store_true')
    for n in ('deprecate', 'withdraw'):
        x = sp.add_parser(n, parents=[common]); x.add_argument('product'); x.add_argument('version'); x.add_argument('--note', default='')
    t = sp.add_parser('transfer', parents=[common], help='hand a product to another squad (current owner)'); t.add_argument('product'); t.add_argument('new_owner')
    for n in ('show', 'test'):
        x = sp.add_parser(n, parents=[common]); x.add_argument('product'); x.add_argument('version', nargs='?')
    sp.add_parser('list', parents=[common]).add_argument('product', nargs='?')
    sp.add_parser('verify', parents=[common]).add_argument('product', nargs='?')
    sp.add_parser('consumers', parents=[common], help='who pins this product').add_argument('product')
    sp.add_parser('squads', parents=[common], help='squads, members and the products they own')
    sp.add_parser('migrate', parents=[common], help='registry v1 -> v2 (owners, releases); idempotent')
    r = sp.add_parser('resolve', parents=[common]); r.add_argument('product'); r.add_argument('version', nargs='?')
    rel = sp.add_parser('release', parents=[common], help='consistent snapshots of all products')
    rs = rel.add_subparsers(dest='rcmd', required=True)
    rc = rs.add_parser('cut', parents=[common], help='compose, check, test and publish a release')
    rc.add_argument('--set', action='append', help='product=version override'); rc.add_argument('--notes', default=''); rc.add_argument('--no-publish', action='store_true')
    rs.add_parser('plan', parents=[common], help='show the candidate and whether it is consistent (no tests, no changes)')
    rs.add_parser('publish', parents=[common], help='point current_release at an existing release').add_argument('release')
    rs.add_parser('list', parents=[common])
    rs.add_parser('show', parents=[common]).add_argument('release', nargs='?')
    rs.add_parser('test', parents=[common]).add_argument('release', nargs='?')
    a = ap.parse_args(argv)
    sq, ac = getattr(a, 'squad', None), getattr(a, 'actor', None)
    try:
        if a.cmd == 'build':
            build(a.product, a.version, _pins(a.upstream), a.notes, a.skip_tests, promote_after=a.promote,
                  allow_untested_upstream=a.allow_untested_upstream, squad=sq, actor=ac, cut_release_after=not a.no_release)
        elif a.cmd == 'promote':
            print('previous current:', promote(a.product, a.version, squad=sq, actor=ac, cut_release=not a.no_release))
        elif a.cmd in ('deprecate', 'withdraw'):
            users = (deprecate if a.cmd == 'deprecate' else withdraw)(a.product, a.version, a.note, squad=sq, actor=ac)
            print(a.cmd, 'ok; current downstream versions pinning it:', users)
        elif a.cmd == 'transfer':
            print(f'{a.product}: owner {transfer(a.product, a.new_owner, squad=sq, actor=ac)} -> {a.new_owner}')
        elif a.cmd == 'list':
            print(f"{'product':32} {'owner':9} {'version':8} {'status':11} {'tests':5} {'built_at':21} upstream")
            for x in list_versions(a.product):
                tags = ('  <-- current' if x['current'] else '') + ('  [release]' if x['in_release'] else '')
                print(f"{x['product']:32} {x['owner'] or '?':9} {x['version']:8} {x['status']:11} {str(x['tests_passed']):5} {x['built_at']:21} {x['upstream'] or ''}{tags}")
        elif a.cmd == 'show':
            v, e, path = resolve(a.product, a.version, allow_withdrawn=True)
            print(json.dumps(dict(e, path=path, owner=owner_of(a.product)), indent=2))
        elif a.cmd == 'resolve':
            v, e, path = resolve(a.product, a.version)
            print(v, path)
        elif a.cmd == 'test':
            res = test(a.product, a.version)
            sys.exit(0 if all(ok for _, ok, _ in res) else 1)
        elif a.cmd == 'verify':
            sys.exit(1 if verify(a.product) else 0)
        elif a.cmd == 'consumers':
            for c in consumers(a.product):
                print(f"{c['consumer']:32} {c['owner'] or '?':9} v{c['version']:8} pins {a.product} v{c['pins']:8} {c['status']:11}"
                      + ('  <-- current' if c['current'] else '') + ('  [release]' if c['in_release'] else ''))
        elif a.cmd == 'squads':
            for s, d in SQUADS.items():
                print(f"{s}: members {d['members']}; owns {[p for p in BUILD_ORDER if PRODUCTS[p]['owner'] == s]}\n  {d['description']}")
        elif a.cmd == 'migrate':
            print('owners set:', migrate(sq, ac))
        elif a.cmd == 'release':
            if a.rcmd == 'cut':
                cut_release(sq, ac, _pins(a.set), a.notes, publish=not a.no_publish)
            elif a.rcmd == 'plan':
                reg = load_registry(); sel = compose_release(reg); problems = check_release(sel, reg)
                print('current release:', reg.get('current_release'))
                print('candidate:', json.dumps(sel))
                print('consistent' if not problems else 'BLOCKED:\n  - ' + '\n  - '.join(problems))
            elif a.rcmd == 'publish':
                print(f'current release: {publish_release(a.release, sq, ac)} -> {a.release}')
            elif a.rcmd == 'list':
                for r in list_releases():
                    print(f"{r['id']:5} {r['created_at']} by {r['created_by']['squad']:9} {'<-- current' if r['current'] else '           '} {json.dumps(r['products'])}")
            elif a.rcmd == 'show':
                rid, sel = resolve_release(a.release)
                print(json.dumps(load_registry()['releases'][rid], indent=2))
            elif a.rcmd == 'test':
                rid, sel = resolve_release(a.release)
                res = run_release_tests(sel, verbose=True)
                print(f'release {rid}: {sum(ok for _, ok, _ in res)}/{len(res)} cross-product tests passed')
                sys.exit(0 if all(ok for _, ok, _ in res) else 1)
    except ReleaseBlocked as ex:
        print('ERROR:', ex, file=sys.stderr)
        sys.exit(3)
    except DPError as ex:
        print('ERROR:', ex, file=sys.stderr)
        sys.exit(2)


if __name__ == '__main__':
    main()
