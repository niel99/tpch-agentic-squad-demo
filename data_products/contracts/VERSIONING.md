# Versioning, ownership and releases for the data products

Why: several squads (platform, finance, ops) build data products on one warehouse at the same time, and some products depend on shared models and on each other. Three mechanisms let them work in parallel while every reader gets correct, consistent numbers:
1. **Immutable versions.** DuckDB allows one writer per file and no readers next to a writer, so every product version is its own read-only file. Builders always write a new file; readers read files nobody will write again. A rebuild never changes what an older version returns.
2. **Ownership.** Every product belongs to one squad (`products/<product>.json`, recorded in the registry). Only that squad may build, promote, deprecate or withdraw it. Everyone may read everything.
3. **Releases.** A release is an immutable set of one version per product in which every pin matches (one core for all products) and which passed the cross-product tests. Readers use the current release, so they never combine a P&L built on one core with an ops mart built on another, however the squads' work interleaves.

## Store layout
```
data_products/
  squads.json              squads and their members (agent names)
  products/<product>.json  one manifest per product: owner squad, layer, schemas, sql, tests, deps (squads add products without editing a shared file)
  intake/REQ-<n>.json      one record per new requirement, locked to its owning squad (written only by `dp.py requirement`)
  requests/                cross-squad change requests, one file each (see requests/README.md)
  tests/<product>.sql      product tests;  tests/release/*.sql  cross-product release tests (`-- requires:` header)
  store/
    registry.json          products (owner, versions, current pointer), releases, current_release (atomic replace, flock'd)
    registry.lock          lock file for registry updates
    audit.log              append-only JSON lines: who (squad, actor) did what, in commit order
    backups/               registry copies taken before migrations
    .tmp/                  in-flight builds (temp file + spill); never read by consumers
    staging/stg_tpch/v1.0.0/stg_tpch.duckdb
    core/core_fact_order_line/v1.0.0/core_fact_order_line.duckdb      (dims, ref_parameters, fact_order_line, fact_order)
    marts/<product>/v<x.y.z>/<product>.duckdb                          (sales_margin_pnl, customer_revenue_concentration, order_backlog,
                                                                       ops_delivery_performance, ops_inventory_supply_coverage)
```
Grouping decision: one file per contract-level product (a product with its companion tables and rollups travels together; the core dims and both facts share one file because they are versioned and consumed together). Views are materialised as tables because a view cannot span separately versioned files. Published files are `chmod a-w` and are never modified or deleted by the tooling.

## Squads and ownership
| Squad | Members (agents) | Owns |
|---|---|---|
| `platform` | `platform-engineer` | `stg_tpch`, `core_fact_order_line`, `tests/release/` |
| `finance` | `financial-analyst`, `data-analyst`, `data-engineer` | `sales_margin_pnl`, `customer_revenue_concentration`, `order_backlog` |
| `ops` | `operations-manager`, `ops-data-engineer` | `ops_delivery_performance`, `ops_inventory_supply_coverage` |

- Every state-changing command names the acting squad: `dp.py --as <squad> [--actor <agent>] ...` or `DP_SQUAD` / `DP_ACTOR`. `build`, `promote`, `deprecate`, `withdraw` and `transfer` are refused unless the acting squad owns the product; an actor given must be a member of that squad. Reading needs no squad.
- The registry owner is authoritative once a product is registered. Editing another squad's manifest to claim its product is refused; ownership moves only with `dp.py --as <current owner> transfer <product> <new owner>`, after the manifest names the new owner.
- Every change is appended to `store/audit.log` (time, action, squad, actor, product, version, pins, release).
- Need something in another squad's product? File `requests/<from>-to-<owner>-<slug>.md`; do not re-derive it in your own product.
- Limits: this is an accountability check on a shared local filesystem, not access control. Anyone with shell access can set `DP_SQUAD` or edit files; real enforcement would need separate OS users or a server. `dp.py verify` and the audit log detect tampering afterwards.

## New requirements
Every new requirement is registered before work starts, and registration fixes its owner:
```
python3 data_products/dp.py requirement add <product> [--owner finance|ops] --title "..." --question "..." [--consumers "..."] [--acceptance "..."]
python3 data_products/dp.py requirement list [product] | show REQ-0001
python3 data_products/dp.py --as <owner> requirement approve REQ-0001 <version> | reject REQ-0001 --note "..."
```
- **One owner, fixed.** For an existing product it is the registry owner and cannot be chosen. A new product must name `finance` or `ops`; the `ops_` prefix goes with `ops` and only with it. `platform` takes only changes to the shared models.
- **One open requirement per product.** While it is open, the product cannot be transferred.
- **No requirement, no new product.** `build` refuses a product that has never been promoted unless its squad owns an open requirement for it. The products in `baseline_products` (`squads.json`) existed before this rule and are exempt. An owner can still build a new version of an existing product without one.
- **Approval names one version.** While a requirement is open, `promote` accepts only the approved version, which must be tested and built after registration. Promoting it delivers the requirement.
- **Launched squads are confined.** With `DP_REQ` set (the demo's launcher sets it), a process can build and promote only that requirement's product, cannot register, approve or reject, and cannot change releases before approval.
- States: `open`, `approved`, `delivered`, `rejected`. Every decision is in `store/audit.log`.

## Registry schema (`store/registry.json`, schema_version 2)
```
{ "schema_version": 2,
  "current_release": "r1",                                                   # pointer, moved by `release cut` / `release publish`
  "releases": { "r1": { "id", "products": {"<product>": "<version>"},         # immutable once recorded
                        "created_at", "created_by": {squad, actor}, "notes", "previous", "overrides",
                        "tests_run", "tests_passed", "published_at": [times] } },
  "products": { "<product>": {
      "owner": "finance", "layer": "...", "description": "...", "current": "1.0.0",   # current moved only by `promote`
      "versions": { "1.0.0": {
          "version", "status": "published|current|deprecated|withdrawn",
          "built_at", "built_by": {squad, actor}, "build_seconds", "file" (relative to store), "checksum_sha256", "size_bytes",
          "build_script": [sql files], "sql_hash", "tests_hash", "row_counts": {"schema.table": n},
          "upstream": {"<product>": "<pinned version>"},                   # pinned dependencies
          "raw_source": {path,size_bytes,mtime}, "tests_passed", "tests_run", "tests_skipped",
          "change_notes", "duckdb_version", "promoted_at"/"promoted_by", "deprecated_at"/"withdrawn_at" (+_note, _by) } } } } }
```
Registry writes: take an exclusive flock, re-read, modify, write temp file, fsync, `os.replace`. Readers do not lock; they always see a complete old or new document.

## dp.py
```
python3 data_products/dp.py list [product]                                    # versions, owner, current, [release] marks
python3 data_products/dp.py squads | consumers <product> | show|resolve|verify [product] [version]
python3 data_products/dp.py --as <squad> build <product> <new_version> [--upstream dep=ver ...] [--notes "..."] [--promote] [--no-release]
python3 data_products/dp.py test <product> [version]                          # re-run the product's tests against a published version
python3 data_products/dp.py --as <squad> promote <product> <version> [--no-release]   # move `current`, then try to cut a release
python3 data_products/dp.py --as <squad> deprecate|withdraw <product> <version> --note "..."
python3 data_products/dp.py --as <squad> transfer <product> <new_owner>
python3 data_products/dp.py release plan | list | show [rN] | test [rN]
python3 data_products/dp.py --as <squad> release cut [--set product=version ...] [--notes "..."] [--no-publish] | release publish <rN>
python3 data_products/run_all.py [--version X.Y.Z] [--test-only] [--concurrency] [--legacy]
```
Python: `import sys; sys.path.insert(0, 'data_products'); import dp`, then `con = dp.connect_release()` (consistent snapshot of every product, recommended) or `con = dp.connect('sales_margin_pnl', '1.0.0' | 'current' | 'release')` (one product; `deps=True` attaches pinned upstreams read-only as `up_<product>`; `raw=True` attaches raw read-only as `raw`). Connections are in-memory and cannot write to product files; versions are resolved once at connect time.

## Releases
- **Composition** (`release plan` shows it, `release cut` records it): walk products consumers-first. A product nothing else depends on takes its `current`. A product others depend on takes the version they all pin. So when platform promotes a new core, the release keeps the old core until every consumer has been rebuilt on the new one, and readers never see a half-migrated state.
- **Consistency check**: every version exists, is not withdrawn and passed its tests, and every pin equals the version of that upstream in the release. Otherwise the cut is refused (`ReleaseBlocked`, exit code 3) with one line per problem naming the product, its owning squad and the rebuild needed, e.g. `ops_delivery_performance v1.0.0 (squad ops) is built on core_fact_order_line v1.0.0 but the release has core_fact_order_line v1.2.0: squad ops must rebuild ...`.
- **Cross-product tests** (`tests/release/*.sql`, owned by platform): run with every product of the candidate attached under its product name. They check that what products claim in common agrees: P&L = core = customer revenue; backlog = core open lines = customer open-order revenue; ops lines, units and open demand = core; P&L lines = ops lines. They catch inconsistency even if pin metadata were wrong. A failing test means nothing is recorded.
- **Publishing**: a passing candidate becomes release `rN` (immutable) and `current_release` moves to it. Every `promote` (CLI default) tries a cut automatically; a blocked cut is reported and the promote still stands. If another release was published while a candidate was being tested, the candidate is kept unpublished (an older composition never overwrites a newer one). `release publish rN` moves the pointer to any earlier release (rollback), after re-checking it.
- **Builds default to the release**: with no `--upstream`, a build pins each dependency at its version in the current release (else its current). A squad's rebuild therefore never picks up a newer upstream that the other squads have not adopted. Adopting one is explicit: `--upstream core_fact_order_line=1.2.0`.
- **Guards**: a version in the current release cannot be withdrawn; a release holding a withdrawn version cannot be read or published.

## How a squad changes a product safely
1. Check that your squad owns it (`dp.py list`, owner column). If not, file a request (`requests/`). A new product needs a registered requirement first (see "New requirements").
2. Pick the change type and the next number (see semver below). Never reuse a number; `build` refuses an existing one.
3. Edit only your product's SQL (`sql/`), tests (`tests/<product>.sql`) and manifest. Own objects use their schema (`core.`, `marts.`, `ops.`); upstream tables are `up_<upstream_product>.<schema>.<table>`; raw is `raw.<table>`. A new product is a new `products/<name>.json` with your squad as owner.
4. `dp.py --as <squad> build <product> <new_version> --notes "what and why"` (default upstream = the release's versions; `--upstream dep=ver` to adopt another). The build reserves the version (exclusive create), builds in `store/.tmp/` against pinned read-only upstream files, runs the product's tests, checkpoints, checksums, `chmod a-w`, then publishes with an atomic link that fails if the target exists. If any test fails nothing is published.
5. Validate the new version side by side with the old one (both are readable): `dp.connect(p, '1.0.0')` vs `dp.connect(p, '1.1.0')`. Readers are unaffected: nothing moved. In the finance squad the data-analyst signs off; in ops the operations-manager.
6. Update the contract (header, changelog, and column/definition sections). For a MAJOR change, tell consumers (`dp.py consumers <product>`) with a request file and keep the old MAJOR readable.
7. `dp.py --as <squad> promote <product> <new_version>`. Consumers pinned to versions stay put; `current` followers switch atomically; release readers switch when the automatic cut succeeds (or `release plan` tells you who still has to move).
8. Downstream products do not change automatically. If marts should use a new core, each owning squad rebuilds its marts as new versions with `--upstream`, validates, and promotes; the release with the new core is cut when the last one is promoted.
9. Later: `deprecate` the old version (still readable). `withdraw` only versions with wrong numbers (not resolvable by default; file kept; refused while the current release or a current consumer uses it).
Do not: edit a published file, run SQL against it, copy it over, delete it, edit `registry.json`/`audit.log` by hand, or build anything into `finance.duckdb`.

## Semver rules
MAJOR = breaking schema or definition change (column dropped/renamed/retyped, grain/key change, changed meaning of a measure). MINOR = additive columns, new companion tables or new data. PATCH = fix or rebuild with identical schema. A breaking change needs a new MAJOR and the old MAJOR stays readable until deprecated. (Policy, not yet checked by dp.py: nothing compares schemas between versions, and `promote` does not stop a MAJOR jump.)

## How consumers read
- Analyses, dashboards and anything combining products: `dp.connect_release()`. One consistent snapshot; tables keep their names (`core.fact_order_line`, `marts.sales_margin_pnl`, `ops.delivery_performance`); `SELECT * FROM release_info` gives the release id and versions to cite.
- Reproducible reports, validation, month-end packs: pin a release (`dp.connect_release('r1')`) or a version (`dp.connect('order_backlog', '1.0.0')`); you get the same bytes forever.
- Following one product's newest promoted version: `dp.connect('order_backlog')` (current). Current versions of different products may be built on different cores; do not combine them.
- Never open a store file read-write. Deprecated versions still resolve; withdrawn ones need `allow_withdrawn` and should not be used.

## Concurrency, ownership and release guarantees (tested in `tests/concurrency/test_versioning.py`, sandboxed, 71 checks)
(a) a long read on a mart version runs while a new version of it is built, and the old file is byte-identical afterwards; (b) overwriting a published version fails (refusal in `build`, read-only file permissions, read-only connections); (c) publishing core v1.1.0 does not alter mart v1.0.0 results (it pins core v1.0.0), and a version whose own tests or pinned upstream's tests did not pass cannot be promoted; (d) builds of different products by two squads in parallel processes all succeed and are all registered; (e) of several parallel builds of the same product+version exactly one wins, the others refuse cleanly; (f) readers resolving `current` during repeated promotes only ever see the old or new version; (g) a squad cannot build, promote, deprecate or withdraw another squad's product, an actor outside the squad cannot act for it, no squad means no change, claiming a product by editing its manifest is refused, and the audit log records every change; (h) while platform promotes a new core and finance and ops migrate in parallel, the release keeps the old core until every consumer has moved, a mixed cut is refused, the release with the new core is cut automatically when the last consumer is promoted, and three readers reading releases throughout never see a mixed-core snapshot or totals that disagree; (i) a version in the current release cannot be withdrawn; (j) the cross-product tests fail for a P&L built on a different core than the release; (k) a build without `--upstream` pins the dependency's version in the current release, not a newer `current` that is not yet in a release, and promoting a core without cutting a release leaves the release unchanged; (l) a build killed with SIGKILL mid-way publishes nothing, and a retry of the same version reclaims the dead build's reservation and publishes; (m) hundreds of promotes racing another squad's build registration lose no registry update and are all audited; (n) a version pinned by a current downstream, or itself current, cannot be withdrawn, a current version cannot be deprecated, a deprecated version stays readable but cannot be promoted, and a withdrawn version cannot be built on, promoted or opened; (o) a breaking upstream schema change (a dropped column) makes the downstream build fail with nothing registered and no reservation or temp file left, while current, release and readers are unaffected; (p) an upstream file changed in place is refused by `build` and `promote` (size check) and flagged by `verify` (checksum).
Limits: a single-version file supports many concurrent readers but not a writer, which is exactly why published files are never written. The registry is a local-filesystem JSON with flock; it is not safe on network filesystems without flock support. The raw database is assumed static (its size/mtime are recorded per build, not checksummed). Ownership is accountability, not access control (see above). A build killed with SIGKILL leaves its temp file (`.tmp/<product>-v<version>-<pid>.duckdb` and `.wal`) and its `.reserve-v<version>` file; the next build of that version reclaims the reservation, but nothing removes the temp files (delete them by hand when no build is running).

## Legacy snapshot
`data_products/finance.duckdb` (single-file build, ~1 GB) is DEPRECATED: kept read-only for audit and for `analysis/validation_queries/*.py`, which still read it. It is not updated by the versioned store. Rebuild it only with `run_all.py --legacy` (uses `sql/legacy/`, `tests/legacy/`). New work must use the store.

## Documentation revisions
Contract text corrections (wording, test-file references, provenance labels, added documentation sections) do not create a new data version. They are logged in the contract changelog as a `documentation` line (e.g. `1.0.0-doc`); the `SHA-256` in the contract header remains the checksum of the published artifact file, which a documentation revision never changes. `dp.py verify` checks the artifact, not the contract text.
