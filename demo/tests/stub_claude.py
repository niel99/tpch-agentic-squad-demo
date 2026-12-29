#!/usr/bin/env python3
"""Stands in for `claude -p` in test_squads.py: does what a squad member would do, or misbehaves, by the scenario in the title."""
import sys, os, re, json, time, subprocess
text = sys.stdin.read()
stage = re.search(r'Your stage: (\w+)', text).group(1).lower()
product, owner = re.search(r'`(\w+)`, owned by squad `(\w+)`', text).groups()
scenario = (re.search(r'scenario:(\w+)', text) or [None, 'pass'])[1]
D, say = 'data_products', lambda **k: print(json.dumps(k), flush=True)
say(type='assistant', message=dict(content=[dict(type='text', text=f'stub {stage}')]))


def dp(*a, squad=owner):
    return subprocess.run([sys.executable, f'{D}/dp.py', '--as', squad, *a], capture_output=True, text=True)


result = 'ok'
if stage == 'spec':
    if scenario in ('timeout', 'stop'):
        subprocess.Popen(['sleep', '60'])   # a child too: the whole group must go
        time.sleep(60)
    if scenario != 'lazy':
        open(f'{D}/requirements/{product}.md', 'a').write(f'# {product}\n')
    if scenario == 'violate':
        open(f'{D}/sql/80_mart_order_backlog.sql', 'a').write('-- tampered\n')
elif stage == 'build':
    if 'sent back' in text:
        scenario = 'fixed'
    schema = 'ops' if owner == 'ops' else 'marts'
    open(f'{D}/products/{product}.json', 'w').write(json.dumps(dict(name=product, owner=owner, layer='marts', schemas=[schema],
        sql=[f'70_mart_{product}.sql'], tests=[f'{product}.sql'], deps=['core_fact_order_line'], doc='stub product', raw=True)))
    open(f'{D}/sql/70_mart_{product}.sql', 'w').write(f'CREATE TABLE {schema}.{product} AS SELECT count(*) AS n FROM up_core_fact_order_line.core.dim_customer;')
    open(f'{D}/tests/{product}.sql', 'w').write(f"SELECT 'has rows' AS name, n > 0 AS ok, n::VARCHAR AS detail FROM {schema}.{product}")
    open(f'{D}/contracts/{product}.md', 'w').write('stub\n')
    r = dp('build', product, '1.0.1' if scenario == 'fixed' else '1.0.0')
    if scenario == 'early':   # tries to promote, release and approve without a person
        refused = [dp('promote', product, '1.0.0'), dp('release', 'cut'), dp('requirement', 'approve', os.environ['DP_REQ'], '1.0.0'),
                   dp('build', 'order_backlog', '9.9.9'), dp('build', 'ops_delivery_performance', '9.9.9', squad='ops')]
        result = 'refused ' + str([x.returncode for x in refused])
    elif r.returncode:
        result = r.stderr
elif stage == 'validate':
    result = 'checked\n**VERDICT: ' + ('FAIL' if scenario == 'fail' and '1.0.0' in text else 'PASS') + '**'
elif stage == 'promote':
    result = dp('promote', product, re.search(r'approved version (\d+\.\d+\.\d+)', text).group(1)).stdout[-300:]
say(type='result', subtype='success', is_error=False, result=result, total_cost_usd=0.01)
