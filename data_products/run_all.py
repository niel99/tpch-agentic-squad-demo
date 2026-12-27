"""Build/verify all data products in the VERSIONED store (see dp.py, contracts/VERSIONING.md).

  python3 run_all.py                    build every product that has no published version as v1.0.0 (dependency order,
                                        each AS ITS OWNING SQUAD), promote it, cut a release if none exists, then run each
                                        product's tests against its current version and the cross-product tests against
                                        the current release.
  python3 run_all.py --version 1.1.0    BOOTSTRAP/ADMIN: rebuild ALL products as a new baseline v1.1.0 (each pinned to the
                                        upstream built in the same run, each built as its owning squad), promote them,
                                        cut and publish a release. Older versions stay untouched. Normal work goes through
                                        `dp.py --as <squad> ...` per product instead.
  python3 run_all.py --test-only        only run product tests (current versions) and release tests (current release)
  python3 run_all.py --concurrency      additionally run tests/concurrency/test_versioning.py (sandboxed, a few minutes)
  python3 run_all.py --legacy           rebuild the DEPRECATED legacy snapshot finance.duckdb from sql/legacy + tests/legacy
Exit code 1 on any failed test."""
import sys, os, glob, subprocess
sys.path.append('/Users/niel/Library/Python/3.13/lib/python/site-packages')
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import dp


def legacy():
    import duckdb
    ROOT = os.path.dirname(HERE)
    if os.path.exists(f'{HERE}/finance.duckdb'):
        os.remove(f'{HERE}/finance.duckdb')
    con = duckdb.connect(f'{HERE}/finance.duckdb')
    con.execute(f"ATTACH '{ROOT}/tpch_sf1.duckdb' AS raw (READ_ONLY)")
    for f in sorted(glob.glob(f'{HERE}/sql/legacy/*.sql')):
        print('running', os.path.basename(f), flush=True); con.execute(open(f).read())
    fails = 0
    for f in sorted(glob.glob(f'{HERE}/tests/legacy/*.sql')):
        for name, ok, detail in con.execute(open(f).read()).fetchall():
            print('PASS' if ok else 'FAIL', name, '|', detail); fails += 0 if ok else 1
    print('FAILED TESTS:', fails); return fails


def main():
    a = sys.argv[1:]
    if '--legacy' in a:
        sys.exit(1 if legacy() else 0)
    if '--test-only' not in a:
        ver = a[a.index('--version') + 1] if '--version' in a else None
        reg = dp.load_registry()
        built = False
        for p in dp.BUILD_ORDER:
            owner = dp.PRODUCTS[p]['owner']
            if ver:
                dp.build(p, ver, {d: ver for d in dp.PRODUCTS[p]['deps']}, notes=f'baseline rebuild {ver} via run_all.py',
                         promote_after=True, squad=owner); built = True
            elif p not in reg['products'] or not reg['products'][p]['versions']:
                dp.build(p, '1.0.0', notes='initial baseline via run_all.py', promote_after=True, squad=owner); built = True
            else:
                print(f'{p}: already has versions {sorted(reg["products"][p]["versions"], key=dp._vkey)}; skipping (use --version X.Y.Z for a new baseline)')
        if built or not dp.load_registry().get('current_release'):
            dp.cut_release(squad='platform', notes=f'run_all.py {"baseline " + ver if ver else "bootstrap"}')
    fails = 0
    for p in dp.BUILD_ORDER:
        res = dp.test(p, verbose=False)
        bad = [n for n, ok, _ in res if not ok]
        print(f'{p:34} owner={dp.owner_of(p):9} current={dp.resolve(p)[0]:8} tests {len(res)-len(bad)}/{len(res)} passed', ('FAILED: ' + str(bad)) if bad else '')
        fails += len(bad)
    rid, sel = dp.resolve_release()
    res = dp.run_release_tests(sel)
    bad = [n for n, ok, _ in res if not ok]
    print(f'release {rid:5} {sel}\n  cross-product tests {len(res)-len(bad)}/{len(res)} passed', ('FAILED: ' + str(bad)) if bad else '')
    fails += len(bad)
    if '--concurrency' in a:
        fails += subprocess.call([sys.executable, f'{HERE}/tests/concurrency/test_versioning.py'])
    print('FAILED TESTS:', fails)
    sys.exit(1 if fails else 0)


main()
