# Order backlog (priority 3)

> **Product:** `order_backlog` | **Version:** `1.0.0` | **Status:** `current` (see `store/registry.json` for the live status) | **Layer:** marts
> **Built at:** 2026-12-25T04:40:35Z | **Tests:** 21 run, all passed at build | **SHA-256:** `f6eecb2623319cc7...`
> **Upstream (pinned):** `core_fact_order_line` v1.0.0 (raw read-only for tests only)
> **File:** `data_products/store/marts/order_backlog/v1.0.0/order_backlog.duckdb` (read-only, immutable). Objects live in schema(s): `marts`.
> **Read it:** `dp.connect('order_backlog', '1.0.0')` (pinned) or `dp.connect('order_backlog')` (current). Default catalog is this file, so `marts.<table>` works unqualified; upstream pins are attached read-only as `up_<product>`.
> **Build:** `python3 data_products/dp.py build order_backlog <new_version>` (SQL: `sql/80_mart_order_backlog.sql`; tests: `tests/order_backlog.sql`). Refresh = build a NEW version; v1.0.0 is never rebuilt in place.
> **Migration note:** v1.0.0 is the content of the legacy `finance.duckdb` snapshot (DEPRECATED, kept for audit) re-built into the versioned store. Table content is identical (row counts equal; EXCEPT-compared; only floating-point noise in DOUBLE columns such as `hhi_of_dimension_year`). Objects that were VIEWS in `finance.duckdb` are materialised TABLES here (a view cannot span separately versioned files). Statements below that mention `finance.duckdb`, `run_all.py` rebuilds or `core.`/`staging.` schema qualifiers describe the legacy layout; for upstream tables in v1.0.0 use the `up_<product>` alias, and see `contracts/VERSIONING.md`.
> **Row counts (v1.0.0):**
  - `marts.order_backlog`: 28,576
  - `marts.order_backlog_by_ship_month`: 48
  - `marts.order_backlog_by_supplier_shipmode`: 132,037
  - `marts.order_fulfillment_by_cohort`: 81
  - `marts.order_status_summary`: 3

### Changelog
| Version | Date | Type | Notes |
|---|---|---|---|
| 1.0.0 | 2026-12-25 | initial | Baseline in the versioned store, migrated from legacy `finance.duckdb`; 21 tests pass; views materialised as tables. |
| 1.0.0-doc | 2026-12-25 | documentation | documentation correction, no data or schema change; v1.0.0 artifact unchanged |

- **as_of_date:** 1995-06-17 (data-implied cutoff; `core.ref_parameters`). Backlog = lines with `l_linestatus='O'`, which tests confirm equals `ship_date > as_of_date` on every line, and all have return flag N.
- **marts.order_backlog** - grain: order_month x customer_nation x market_segment x order_priority x backlog_scope x age_bucket (28,576 rows; was 29,413 under the old grain). Measures: backlog_lines, `backlog_orders_non_additive` (renamed from backlog_orders; distinct within the row only), backlog_units, backlog_net_revenue, backlog_estimated_supply_cost, backlog_margin, `age_days_vs_as_of_min/_max/` and `age_days_vs_as_of` (line-weighted average) = as_of_date minus order_date (negative for post-cutoff). `as_of_date` states the date used. `age_basis_date` and `order_after_cutoff_flag` are removed (replaced by backlog_scope).
- **backlog_scope:** `pre_cutoff` (order_date <= 1995-06-17; genuine backlog, 5,511,383,449.63, 151,615 lines, 57,280 orders) vs `post_cutoff_artifact` (order_date after the cutoff; 103,678,208,447.85, 2,853,383 lines, 713,307 orders; synthetic generator artifact, NOT aged unfulfilled orders). Both sum to 109,189,591,897.47. Always show the split next to the headline.
- **Age basis:** age is measured to as_of_date 1995-06-17 (not 1998-08-02). `age_bucket`: pre_cutoff lines 0-30 / 31-90 / 91-180 / 181-365 / >365 (actual data: only 0-30, 31-90, 91-180; real age is 0-120 days); post-cutoff lines get the distinct bucket `post_cutoff` (no age).
- **marts.order_backlog_by_supplier_shipmode** (companion, new) - grain: backlog_scope x supplier_key x ship_mode (132,037 rows); columns as_of_date, supplier_nation, supplier_region, backlog_lines, backlog_units, backlog_net_revenue, backlog_estimated_supply_cost, backlog_margin (all additive).
- **marts.order_backlog_by_ship_month** (expected ship month; now also `as_of_date` and `backlog_scope`; grain expected_ship_month x backlog_scope), **marts.order_status_summary** (orders by O/F/P, status-rule violations = 0, `total_backlog_share` = 50.06% = ALL open net revenue / total net revenue, INFLATED by the post-cutoff artifact (95% of open value is synthetic) and not a business KPI; `pre_cutoff_backlog_share` = pre-cutoff open net revenue / total net revenue = 2.53% (5,511,383,449.63 / 218,102,223,885.00), the genuine figure; both repeated on every row), **marts.order_fulfillment_by_cohort** (table (materialised from a former view); now grain order_month x backlog_scope, with `as_of_date`; the rate is 1.0 for pre_cutoff only up to order month 1995-01 and 0.0 for every post_cutoff_artifact row; pre_cutoff rows for 1995-02..1995-06 are mixed, e.g. 1995-02 0.977, 1995-03 0.772, 1995-04 0.519, 1995-05 0.268, 1995-06 0.0648; overall 95.18% of pre_cutoff lines are closed; the post-cutoff zero is a generator artifact, not a KPI; 1995-06 has two rows).
- **order_status_summary caveat:** `total_backlog_share` and `pre_cutoff_backlog_share` are table-level constants repeated on each of the 3 status rows (O/F/P). They are not per-status shares and must NOT be summed across rows (summing would triple-count); read them from any one row.
- Results: 3,004,998 open lines; backlog net revenue 109,189,591,897.47; orders F 729,413 / O 732,044 / P 38,543. Pre-cutoff open lines: 151,615 lines, 5.51bn (5.05% of the headline); total_backlog_share 50.06% is a consequence of the artifact, not a business KPI; use pre_cutoff_backlog_share (2.53%).
- Refresh: full rebuild. Owner: finance squad (`data-engineer` builds, `data-analyst` validates). Single snapshot only: no backlog trend possible. `o_shippriority` unused (always 0).
- Tests all pass (see `tests/order_backlog.sql`; history: formerly `tests/04_marts.sql`, now in `tests/legacy/`).

- Margin uses estimated current standard cost (synthetic). Full precision is stored in marts; round only at presentation.

## Column types and nullability (generated from DESCRIBE on the published v1.0.0 store file)

- **Lineage:** raw (read-only) -> **staging** (`staging.stg_*`, typed/renamed 1:1 with raw; see column list in `core_fact_order_line.md`) -> core (`core.fact_order_line`, dims) -> this product.
- Nullable = DESCRIBE `null` flag (CTAS columns carry no NOT NULL constraints, so this is YES everywhere); **Observed NULLs** = actual NULL count in the current build, the useful signal.

### marts.order_backlog (28,576 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| as_of_date | DATE | YES | 0 |
| order_month | DATE | YES | 0 |
| customer_nation | VARCHAR | YES | 0 |
| customer_region | VARCHAR | YES | 0 |
| market_segment | VARCHAR | YES | 0 |
| order_priority | VARCHAR | YES | 0 |
| backlog_scope | VARCHAR | YES | 0 |
| age_bucket | VARCHAR | YES | 0 |
| backlog_lines | BIGINT | YES | 0 |
| backlog_orders_non_additive | BIGINT | YES | 0 |
| backlog_units | DECIMAL(38,2) | YES | 0 |
| backlog_net_revenue | DECIMAL(38,4) | YES | 0 |
| backlog_estimated_supply_cost | DECIMAL(38,4) | YES | 0 |
| backlog_margin | DECIMAL(38,4) | YES | 0 |
| age_days_vs_as_of_min | BIGINT | YES | 0 |
| age_days_vs_as_of_max | BIGINT | YES | 0 |
| age_days_vs_as_of | DOUBLE | YES | 0 |

### marts.order_backlog_by_supplier_shipmode (132,037 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| as_of_date | DATE | YES | 0 |
| backlog_scope | VARCHAR | YES | 0 |
| supplier_key | BIGINT | YES | 0 |
| supplier_nation | VARCHAR | YES | 0 |
| supplier_region | VARCHAR | YES | 0 |
| ship_mode | VARCHAR | YES | 0 |
| backlog_lines | BIGINT | YES | 0 |
| backlog_units | DECIMAL(38,2) | YES | 0 |
| backlog_net_revenue | DECIMAL(38,4) | YES | 0 |
| backlog_estimated_supply_cost | DECIMAL(38,4) | YES | 0 |
| backlog_margin | DECIMAL(38,4) | YES | 0 |

### marts.order_backlog_by_ship_month (48 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| as_of_date | DATE | YES | 0 |
| expected_ship_month | DATE | YES | 0 |
| backlog_scope | VARCHAR | YES | 0 |
| backlog_lines | BIGINT | YES | 0 |
| backlog_units | DECIMAL(38,2) | YES | 0 |
| backlog_net_revenue | DECIMAL(38,4) | YES | 0 |
| backlog_margin | DECIMAL(38,4) | YES | 0 |

### marts.order_status_summary (3 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| order_status | VARCHAR | YES | 0 |
| order_count | BIGINT | YES | 0 |
| orders_violating_status_rule | BIGINT | YES | 0 |
| order_net_revenue | DECIMAL(38,4) | YES | 0 |
| total_backlog_share | DOUBLE | YES | 0 |
| pre_cutoff_backlog_share | DOUBLE | YES | 0 |

### marts.order_fulfillment_by_cohort (81 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| as_of_date | DATE | YES | 0 |
| order_month | DATE | YES | 0 |
| backlog_scope | VARCHAR | YES | 0 |
| lines | BIGINT | YES | 0 |
| closed_lines | BIGINT | YES | 0 |
| fulfillment_rate | DOUBLE | YES | 0 |


## Versioning rules
- Version = MAJOR.MINOR.PATCH, one immutable file per version (`store/<layer>/<product>/v<version>/<product>.duckdb`). A published version is never edited, rebuilt in place or deleted; any change is a new version.
- **MAJOR**: breaking change (column removed/renamed/retyped, grain, key or business-definition change). The previous MAJOR stays readable until deprecated; consumers migrate on their own schedule.
- **MINOR**: additive (new columns, new companion tables, new data) with all existing columns and meanings unchanged.
- **PATCH**: fix or rebuild with an identical schema.
- Status lifecycle: `published` -> `current` (explicit `promote` after tests pass) -> `deprecated` (still readable, consumers told to move; at least one MAJOR/MINOR successor must be current first) -> `withdrawn` (not resolvable by default, e.g. wrong numbers; file kept for audit).
- Deprecation policy: a version is deprecated only after its successor is `current`; deprecated versions are kept for at least one full reporting cycle and are never deleted by the data engineering team without the owners' sign-off.
- Upstream dependencies are pinned per version. A new upstream version changes nothing here until this product is rebuilt against it as a new version.
- Consumers: `dp.connect('order_backlog', '<version>')` to pin, or `'current'` to follow the pointer. Full scheme: `contracts/VERSIONING.md`.
