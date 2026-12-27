# Lineage and architecture

## Layers and the versioned store
Each layer is one or more **products**; each product version is its own immutable, read-only DuckDB file (`data_products/store/<layer>/<product>/v<MAJOR.MINOR.PATCH>/<product>.duckdb`). A registry (`store/registry.json`) records every version (status, SHA-256, row counts, pinned upstream versions, test counts), the owning squad and a `current` pointer per product, and the releases (consistent sets of versions readers use). Why: DuckDB allows one writer per file and no readers next to a writer, so published files are never written and a rebuild always creates a NEW file. Full rules: `data_products/contracts/VERSIONING.md`; consumer guide: [versioning_guide.md](versioning_guide.md).

| Layer | Product (file) | Schema | Content | SQL |
|---|---|---|---|---|
| Raw | `tpch_sf1.duckdb` (attached read-only as `raw`; not versioned, assumed static) | | 8 TPC-H tables, untouched | n/a |
| Staging | `stg_tpch` | `staging` | 1:1 typed and renamed copies (no row filtering) | `10_staging.sql` |
| Core | `core_fact_order_line` | `core` | conformed dims, `fact_order_line` (line grain), `fact_order` (order grain), `ref_parameters` | `20_core_dims.sql`, `30_core_fact_order_line.sql` |
| Marts (finance) | `sales_margin_pnl`, `customer_revenue_concentration`, `order_backlog` | `marts` | the three finance products and their companion tables | `40_...pnl`, `60_...customer...`, `80_...order_backlog` |
| Marts (ops squad) | `ops_delivery_performance`, `ops_inventory_supply_coverage` | `ops` | operations products, owned by the ops squad | `90_...`, `92_...` |

Pins (registry v1.0.0): `core_fact_order_line` -> `stg_tpch` 1.0.0; every mart -> `core_fact_order_line` 1.0.0. A pin is fixed when a version is built and is not changed by later publishes or promotes of the upstream. Former views of the legacy single file are ordinary tables in the store (a view cannot span separately versioned files), so a mart file has no live reference to any upstream file. SQL in `data_products/sql/`; the pre-versioning scripts remain in `sql/legacy/` for the deprecated `finance.duckdb`.

## Lineage diagram
```mermaid
flowchart LR
  subgraph RAW[raw: tpch_sf1.duckdb read-only, not versioned]
    L[lineitem]; O[orders]; C[customer]; S[supplier]; P[part]; PS[partsupp]; N[nation]; R[region]
  end
  REG[(store/registry.json: versions, checksums, pins, current pointer)]
  subgraph STG[stg_tpch v1.0.0]
    sT[staging.stg_* x8]
  end
  subgraph CORE[core_fact_order_line v1.0.0 pins stg_tpch 1.0.0]
    dims[dim_customer, dim_supplier, dim_part, dim_partsupp, ref_parameters]
    F[fact_order_line]; FO[fact_order]
  end
  subgraph FIN[finance marts v1.0.0, each pins core 1.0.0]
    M1[sales_margin_pnl + _month, _year]
    M2[customer_revenue_total / _year / concentration_summary / revenue_concentration_rollup]
    M3[order_backlog / by_supplier_shipmode / by_ship_month / order_status_summary / fulfillment_by_cohort]
  end
  subgraph OPS[ops marts v1.0.0, outside finance scope, each pins core 1.0.0]
    O1[ops_delivery_performance]; O2[ops_inventory_supply_coverage]
  end
  RAW-->sT; sT-->dims; sT-->F; dims-->F; F-->FO
  F-->M1; F-->M2; dims-->M2; F-->M3; FO-->M3; dims-->M3; F-->O1; F-->O2; dims-->O2
  C1[consumer: dp.connect product, version]-.reads pinned file read-only.->FIN
  REG-.resolves version to file.->C1
```
Join rules verified: `lineitem` joins `partsupp` on (part_key AND supplier_key) giving exactly 6,001,215 rows (partkey-only would give 24,004,860, 4x). `o_totalprice` is intentionally not on the line fact.

## Using and rebuilding (versioned store)
```python
import sys; sys.path.insert(0, '/Users/niel/Desktop/Study/multi-agent-arch/data_products'); import dp
con = dp.connect('sales_margin_pnl', '1.0.0')            # pinned; version=None follows `current`
con = dp.connect('sales_margin_pnl', '1.0.0', raw=True)  # also attaches raw read-only as `raw`
```
`dp.connect` returns a read-only in-memory connection with the product file as default catalog (`marts.sales_margin_pnl` works unqualified), pinned upstreams attached read-only as `up_<product>`, and the version resolved once at connect time.

```
python3 /Users/niel/Desktop/Study/multi-agent-arch/data_products/dp.py list                       # versions, status, tests, pins
python3 /Users/niel/Desktop/Study/multi-agent-arch/data_products/dp.py verify                     # recompute checksums vs registry
python3 /Users/niel/Desktop/Study/multi-agent-arch/data_products/dp.py build <product> <new_version> [--upstream dep=ver] --notes "..."
python3 /Users/niel/Desktop/Study/multi-agent-arch/data_products/dp.py test <product> [version]   # re-run product tests
python3 /Users/niel/Desktop/Study/multi-agent-arch/data_products/dp.py promote <product> <version> # move `current` (requires tests passed)
python3 /Users/niel/Desktop/Study/multi-agent-arch/data_products/run_all.py [--version X.Y.Z | --test-only | --concurrency | --legacy]
```
A rebuild is always a new version number: `build` reserves the number, builds in `store/.tmp/` against the pinned read-only upstream files, runs the product's tests (`tests/<product>.sql`, each returns rows of name, ok, detail), checkpoints, checksums, sets the file read-only and publishes with an atomic no-replace link; if any test fails nothing is published. Old versions stay readable and unchanged; consumers that pinned are unaffected; consumers following `current` switch only at `promote`. Downstream products are not rebuilt automatically: to use a new core, rebuild each mart as a new version with `--upstream`, validate side by side, then promote. `run_all.py` with no arguments builds only products that have no version yet (it skips existing ones); `--version` builds a new baseline of ALL products. `run_all.py --legacy` rebuilds the deprecated `finance.duckdb` and is not part of the normal flow. Python needs the `duckdb` package (the scripts add `/Users/niel/Library/Python/3.13/lib/python/site-packages` to the path). Raw is assumed static (its size and mtime are recorded per build, not checksummed).

Concurrency behaviour (design plus the engineer's sandboxed suite `tests/concurrency/test_versioning.py`, assessed by the analyst without running it; see `validation.md` round 3): long reads on a version continue while a new version is built; an existing version cannot be rebuilt; a newer upstream is not seen by a published downstream (pins); parallel builds of different products all register; for parallel builds of one version exactly one wins; readers following `current` during promotes see the old or the new version only. Not covered by the suite: the default-upstream-pin case, a crashed build / stale reservation, the `deprecate`/`withdraw` guards, a promote racing a build registration, and overwriting by deleting/renaming a file (protection there is file mode 0444 plus `dp.py verify`).

## Squads, ownership and releases
- Three squads work in parallel; each owns its products (`data_products/products/<product>.json`, recorded in the registry): **platform** (`platform-engineer`) owns `stg_tpch`, `core_fact_order_line` and the release tests; **finance** (`financial-analyst` requirements, `data-engineer` builds, `data-analyst` validates) owns `sales_margin_pnl`, `customer_revenue_concentration`, `order_backlog`; **ops** (`operations-manager` requirements and acceptance, `ops-data-engineer` builds) owns `ops_delivery_performance`, `ops_inventory_supply_coverage`. `dp.py` refuses build/promote/deprecate/withdraw by any other squad and logs every change in `store/audit.log`. Cross-squad needs go through `data_products/requests/`.
- Readers use the **current release** (`dp.connect_release()`): one version per product, all pinned to the same core, checked by the cross-product tests in `data_products/tests/release/`. A new core enters the release only after every consumer is rebuilt on it, so a half-finished migration is never visible. Details: `data_products/contracts/VERSIONING.md`.
- Marts are aggregated from `core.fact_order_line` only, so every product in a release reconciles to the P&L (release r1: all total 218,102,223,885.0001 net revenue; the backlog companion tables reconcile per `backlog_scope`: pre_cutoff 5,511,383,449.63, post_cutoff_artifact 103,678,208,447.85). The release tests check this on every cut.
- Rounding policy: marts keep full precision; rounding happens only at presentation.
- Adding a product (owning squad): add a requirement, write `sql/NN_mart_*.sql` from `up_core_fact_order_line.core.*`, add `products/<product>.json` with your squad as owner, add `tests/<product>.sql`, build it as 1.0.0 with `dp.py --as <squad>`, write a contract (version header, changelog, column types), have it validated, promote it (the next release then includes it), and add a release test in `tests/release/` (ask platform) if it shares a number with another product.
- Do not edit, delete or write into a published file, and do not build into `finance.duckdb` (deprecated, read-only on disk).
