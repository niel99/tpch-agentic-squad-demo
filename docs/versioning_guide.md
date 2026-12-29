# Versioning guide (for readers and for squads changing a product)

Authoritative rules, registry schema, semver policy and the full step list: `data_products/contracts/VERSIONING.md`. This page is the short version; it does not repeat those details. Architecture: [lineage_and_architecture.md](lineage_and_architecture.md). Product versions and file locations: [data_products_catalog.md](data_products_catalog.md).

## The idea in five lines
- One product version = one immutable, read-only DuckDB file (`data_products/store/<layer>/<product>/v1.0.0/<product>.duckdb`). Nobody ever writes to a published file, so readers and builders cannot collide.
- Each product belongs to one squad: `platform` (staging, core), `finance` (P&L, customer concentration, backlog), `ops` (delivery performance, inventory coverage). Only the owner builds, promotes, deprecates or withdraws it; everyone reads everything.
- `store/registry.json` lists every version with owner, status, SHA-256, row counts, tests and **pinned upstream versions**, a `current` pointer per product, and the **releases**.
- A **release** is one version per product, all built on the same upstream versions (one core), that passed the cross-product reconciliation tests. Readers use the current release, so what they read is consistent even while squads are halfway through their changes.
- Current state: release `r1` holds every product on `core_fact_order_line` 1.0.0 (`ops_inventory_supply_coverage` at 1.1.0, the rest at 1.0.0). The old `data_products/finance.duckdb` is deprecated (audit only); do not use it for new work. Contract text corrections (`-doc` changelog rows) are not data versions; see `data_products/contracts/VERSIONING.md`, section Documentation revisions.

## If you read data (analysts, reports, dashboards)
```python
import sys; sys.path.insert(0, 'data_products'); import dp
con = dp.connect_release()                           # DEFAULT: one consistent snapshot of every product
con.execute('SELECT * FROM release_info').fetchall() # release id + product versions: cite them with your numbers
con.execute('SELECT sum(net_revenue) FROM marts.sales_margin_pnl').fetchone()
con = dp.connect_release('r1')                       # pinned release: same numbers forever (month-end packs)
con = dp.connect('order_backlog', '1.0.0', raw=True) # one product version (validation); pinned core as up_core_fact_order_line, raw as raw
```
- Release connections are read-only for every product file; tables keep their usual names (`core.fact_order_line`, `marts.order_backlog`, `ops.delivery_performance`), so cross-product joins use one core.
- `dp.connect(product)` follows that product's `current`, which may be built on a different core than another product's `current`. Use it for one product only; never combine `current` connections.
- Check what you are reading: `python3 data_products/dp.py release show` (current release), `... dp.py list` (versions, owners, `[release]` marks) and `... dp.py verify` (checksums).
- DOUBLE columns may differ in the last bit between versions that hold the same data (observed once, up to 5.6e-17); compare with a tolerance.

## If your squad changes a product
Summary; details and the "Do not" list are in `contracts/VERSIONING.md`.
1. Check that your squad owns the product (`dp.py list`, owner column). If not, write a request in `data_products/requests/<you>-to-<owner>-<slug>.md`. For a new product, register a requirement first (`dp.py requirement add`); while one is open, only the version approved for it can be promoted.
2. Pick the next version number (semver: MAJOR breaking, MINOR additive, PATCH same schema). Numbers are never reused.
3. Change only your product's SQL (`sql/`), tests (`tests/<product>.sql`) and manifest (`products/<product>.json`).
4. `python3 .../dp.py --as <squad> --actor <agent> build <product> <new_version> --notes "what and why"`. It builds against the upstream versions in the current release (or `--upstream dep=version`), runs the product's tests, and publishes only if they pass.
5. Compare the new and the old version side by side. Readers are unaffected: nothing has moved.
6. Update the contract (version header, changelog, columns).
7. `python3 .../dp.py --as <squad> promote <product> <new_version>` after sign-off (finance: data-analyst; ops: operations-manager). The promote then tries to cut a new release: it succeeds if everything is consistent and the cross-product tests pass, otherwise it prints which squad still has to rebuild what, and readers stay on the previous release.
8. Platform changing core: promote the new core, then post `requests/platform-to-all-core-<version>.md`. Each consumer squad rebuilds its products with `--upstream core_fact_order_line=<version>` and promotes. The release with the new core is cut when the last consumer is promoted (`dp.py release plan` shows who is still pending).
9. Later: `deprecate` the old version (still readable); `withdraw` only versions with wrong numbers (refused while the current release uses them).

## What this does and does not guarantee
- Guaranteed and tested (`data_products/tests/concurrency/test_versioning.py`, 71 checks in a sandbox):
  - Published files are never rewritten; a build cannot overwrite an existing version; exactly one of several parallel builds of the same version succeeds.
  - Pins never change after a build. A build without `--upstream` pins the upstream's version in the current release, not a newer `current` one.
  - A build that crashes (killed mid-way) publishes nothing, and its version number can be built again. A build on an upstream whose schema broke (e.g. a dropped column) fails without leaving anything registered.
  - Promotes and builds by different squads at the same time lose no registry update.
  - An upstream file changed in place is refused by `build` and `promote` and flagged by `dp.py verify`.
  - A version that is current, or pinned by a current downstream, cannot be withdrawn; a withdrawn version cannot be built on, promoted or opened; a deprecated one stays readable.
  - Versions whose own or upstream tests failed cannot be promoted.
  - A squad cannot change another squad's product.
  - Release readers see no mixed-core snapshot while squads migrate in parallel; a mixed release is refused; a version in the current release cannot be withdrawn; the cross-product tests catch a product built on a different core.
- Not guaranteed:
  - Ownership is an accountability check on a local filesystem, not access control: anyone with shell access can pass another squad's name or edit files (the audit log and `dp.py verify` detect it afterwards).
  - Semver is policy: schemas are not compared between versions.
  - `connect` does not re-check checksums.
  - A crashed build's temp files in `store/.tmp/` are not cleaned up automatically.
  - Raw (`tpch_sf1.duckdb`) is not versioned; versions are snapshots of the same static raw data, not a time series.
- `run_all.py --version X.Y.Z` is a bootstrap/admin tool: it builds a new baseline of ALL products, acting as each product's owner, and cuts a release. Normal work goes through `dp.py --as <squad>`. `run_all.py --legacy` rebuilds the deprecated single file and is not part of the normal flow.
