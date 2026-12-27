"""Validation harness (round 3): reads the VERSIONED store via dp.connect, not the deprecated finance.duckdb.
All products are pinned to VERSION (default 1.0.0). dp.connect(core_fact_order_line, VERSION, raw=True) is the base connection
(raw attached read-only as `raw`); every other product file is attached read-only through dp.resolve, and each of its tables is exposed as a
view in the in-memory catalog under its original schema name (core., staging., marts., ops.) so the check files keep their SQL unchanged.
Nothing is written to store/. Usage: python3 harness.py <check_file.py> [version]"""
import sys, os
sys.path.append('/Users/niel/Library/Python/3.13/lib/python/site-packages')
R = '/Users/niel/Desktop/Study/multi-agent-arch'
sys.path.insert(0, f'{R}/data_products')
import dp
VERSION = sys.argv[2] if len(sys.argv) > 2 else '1.0.0'
c = dp.connect('stg_tpch', VERSION, raw=True)          # read-only attach; raw as `raw`
for prod in dp.BUILD_ORDER:
    if prod != 'stg_tpch':
        _, _, path = dp.resolve(prod, VERSION)
        c.execute(f"ATTACH '{path}' AS {prod} (READ_ONLY)")
c.execute('USE memory')
for prod in dp.BUILD_ORDER:
    for s, t in c.execute(f"SELECT schema_name, table_name FROM duckdb_tables() WHERE database_name='{prod}'").fetchall():
        c.execute(f'CREATE SCHEMA IF NOT EXISTS {s}')
        c.execute(f'CREATE VIEW {s}.{t} AS SELECT * FROM {prod}.{s}.{t}')
def q(name, sql):
    print('##', name); print(sql.strip())
    r = c.execute(sql); cols = [d[0] for d in r.description]; rows = r.fetchall()
    print(cols)
    for x in rows[:30]: print(x)
    print()
exec(open(sys.argv[1]).read())
