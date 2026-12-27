# ops.delivery_performance and ops.supplier_delivery_scorecard

> **Product:** `ops_delivery_performance` | **Version:** `1.0.0` | **Status:** `current` (see `store/registry.json` for the live status) | **Layer:** marts
> **Built at:** 2026-12-25T04:40:35Z | **Tests:** 13 run, all passed at build | **SHA-256:** `b8bc3a533ebb577d...`
> **Upstream (pinned):** `core_fact_order_line` v1.0.0 (raw read-only for tests only)
> **File:** `data_products/store/marts/ops_delivery_performance/v1.0.0/ops_delivery_performance.duckdb` (read-only, immutable). Objects live in schema(s): `ops`.
> **Read it:** `dp.connect('ops_delivery_performance', '1.0.0')` (pinned) or `dp.connect('ops_delivery_performance')` (current). Default catalog is this file, so `ops.<table>` works unqualified; upstream pins are attached read-only as `up_<product>`.
> **Build:** `python3 data_products/dp.py build ops_delivery_performance <new_version>` (SQL: `sql/90_mart_ops_delivery_performance.sql`; tests: `tests/ops_delivery_performance.sql`). Refresh = build a NEW version; v1.0.0 is never rebuilt in place.
> **Migration note:** v1.0.0 is the content of the legacy `finance.duckdb` snapshot (DEPRECATED, kept for audit) re-built into the versioned store. Table content is identical (row counts equal; EXCEPT-compared; only floating-point noise in DOUBLE columns such as `hhi_of_dimension_year`). Objects that were VIEWS in `finance.duckdb` are materialised TABLES here (a view cannot span separately versioned files). Statements below that mention `finance.duckdb`, `run_all.py` rebuilds or `core.`/`staging.` schema qualifiers describe the legacy layout; for upstream tables in v1.0.0 use the `up_<product>` alias, and see `contracts/VERSIONING.md`.
> **Row counts (v1.0.0):**
  - `ops.delivery_performance`: 69,996
  - `ops.supplier_delivery_scorecard`: 10,000

### Changelog
| Version | Date | Type | Notes |
|---|---|---|---|
| 1.0.0 | 2026-12-25 | initial | Baseline in the versioned store, migrated from legacy `finance.duckdb`; 13 tests pass; views materialised as tables. |
| 1.0.0-doc | 2026-12-25 | documentation | documentation correction, no data or schema change; v1.0.0 artifact unchanged |
| 1.0.0-doc2 | 2026-12-25 | documentation | Added scorecard note that `on_time_rank` carries no real signal, and that 1998-08 is partial and must be excluded from trends (analyst `docs/ops_validation.md`). No schema or data change, no new data version; v1.0.0 artifact and SHA-256 unchanged. |

- **Owner:** ops squad (`ops-data-engineer` builds; business owner and acceptance: `operations-manager`). **SQL:** `sql/90_mart_ops_delivery_performance.sql`. **Tests:** `tests/ops_delivery_performance.sql` (history: formerly `tests/05_ops.sql`, now in `tests/legacy/`).
- **Purpose:** late-receipt rate and delivery durations by month, priority, ship mode and supplier nation/region; supplier scorecard.
- **Source:** `core.fact_order_line` only (supplier name from `core.dim_supplier`). All lines included (open/closed, returned or not).

## ops.delivery_performance
- **Grain / PK:** order_month x order_priority x ship_mode x supplier_nation (69,996 rows). supplier_region is functionally dependent on nation.
- **Columns:** order_month, order_year, is_partial_month, is_partial_year (order-date basis); order_priority, ship_mode, supplier_nation, supplier_region; `line_count` BIGINT; `units` DECIMAL (sum quantity); `late_receipt_lines` (receipt_date > commit_date; the primary lateness measure); `late_ship_lines` (ship_date > commit_date; SECONDARY measure); `sum_order_to_ship_days`, `sum_ship_to_receipt_days`, `sum_order_to_receipt_days` BIGINT (additive); `sum_days_late_when_late`, `max_days_late` (of commit_vs_receipt_days where late); `on_time_rate` = 1 - late/lines; `avg_order_to_ship_days`, `avg_ship_to_receipt_days` DOUBLE.
- **Roll-ups:** sum the counts and sums, then recompute ratios. Never average `on_time_rate` or the avg columns.

## ops.supplier_delivery_scorecard
- **Grain / PK:** one row per supplier_key (10,000), lifetime.
- **Columns:** supplier_key, supplier_name, supplier_nation, supplier_region, line_count, units, late_receipt_lines, late_ship_lines, `low_volume` (line_count < 100), on_time_rate, avg_ship_to_receipt_days, avg_days_late_when_late, `on_time_rank` (1 = best, ties share rank, NULL for low_volume), `on_time_rate_vs_overall_pts` (supplier minus overall, percentage points), overall_on_time_rate.
- **Rank is noise (read before using `on_time_rank`):** the spread of supplier on-time rates (sd 2.007 points, range 28.4% to 45.2%) matches pure binomial sampling noise at p = 0.368 and about 600 lines per supplier (expected sd 1.969 points), so the ranking carries no evidence of real supplier differences. Ties are common: 8,321 of 10,000 suppliers sit in 2,319 tied groups (1,679 unique ranks; 3,998 distinct rank values; largest tie 34 suppliers at rank 3,596). Do not use rank for supplier action; if shown, label it illustrative. No column was added for this (doc-only revision).
- **low_volume cut-off:** lines per supplier: min 517, p5 560, median 600, p95 641, max 694 (stdev 24). No supplier is below 100 (or 500), so the flag is currently never TRUE; 100 is kept as a guard and needs no adjustment.

## Refresh
Full rebuild after any `core.fact_order_line` rebuild (`run_all.py`).

## Verified results
6,001,215 lines; 153,078,795 units; 3,793,296 late receipts (overall on-time 36.79%); late ship 3,024,925. Avg order-to-ship 60.98 days, ship-to-receipt 15.50. Supplier on-time range 28.4% to 45.2% (late 54.8% to 71.6%). 3,998 distinct ranks (many ties).

## Caveats
- Synthetic data: 63% late and 61-day order-to-ship are not real signals; ship modes look identical.
- Receipt dates run to 1998-12-31, beyond the last order date (1998-08-02); there is no as-of cutoff for them. Do not read them as "not yet received".
- 1998 is partial (orders end 1998-08-02); partial flags are carried. **1998-08 is a partial month (orders end 1998-08-02): 4,783 lines in 871 cells with 1 to 15 lines each, 166 cells at on_time_rate exactly 0 or 1. Exclude it from monthly trends** (filter `is_partial_month`). 1998-07 (77,744 lines) is full.
- The only commit is the line commit date; no SLA exists. Returns are not analysed here.
- See the scorecard note: `on_time_rank` carries no real signal. Ties are common in the rank because rates are ratios of small integer counts; rank differences among nearby suppliers are not meaningful.

## Column types and nullability (generated from DESCRIBE on the published v1.0.0 store file)

- **Lineage:** raw (read-only) -> **staging** (`staging.stg_*`, typed/renamed 1:1 with raw; see column list in `core_fact_order_line.md`) -> core (`core.fact_order_line`, dims) -> this product.
- Nullable = DESCRIBE `null` flag (CTAS columns carry no NOT NULL constraints, so this is YES everywhere); **Observed NULLs** = actual NULL count in the current build, the useful signal.

### ops.delivery_performance (69,996 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| order_month | DATE | YES | 0 |
| order_year | INTEGER | YES | 0 |
| is_partial_month | BOOLEAN | YES | 0 |
| is_partial_year | BOOLEAN | YES | 0 |
| order_priority | VARCHAR | YES | 0 |
| ship_mode | VARCHAR | YES | 0 |
| supplier_nation | VARCHAR | YES | 0 |
| supplier_region | VARCHAR | YES | 0 |
| line_count | BIGINT | YES | 0 |
| units | DECIMAL(38,2) | YES | 0 |
| late_receipt_lines | BIGINT | YES | 0 |
| late_ship_lines | BIGINT | YES | 0 |
| sum_order_to_ship_days | BIGINT | YES | 0 |
| sum_ship_to_receipt_days | BIGINT | YES | 0 |
| sum_order_to_receipt_days | BIGINT | YES | 0 |
| sum_days_late_when_late | BIGINT | YES | 0 |
| max_days_late | BIGINT | YES | 42 |
| on_time_rate | DOUBLE | YES | 0 |
| avg_order_to_ship_days | DOUBLE | YES | 0 |
| avg_ship_to_receipt_days | DOUBLE | YES | 0 |

### ops.supplier_delivery_scorecard (10,000 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| supplier_key | BIGINT | YES | 0 |
| supplier_name | VARCHAR | YES | 0 |
| supplier_nation | VARCHAR | YES | 0 |
| supplier_region | VARCHAR | YES | 0 |
| line_count | BIGINT | YES | 0 |
| units | DECIMAL(38,2) | YES | 0 |
| late_receipt_lines | BIGINT | YES | 0 |
| late_ship_lines | BIGINT | YES | 0 |
| low_volume | BOOLEAN | YES | 0 |
| on_time_rate | DOUBLE | YES | 0 |
| avg_ship_to_receipt_days | DOUBLE | YES | 0 |
| avg_days_late_when_late | DOUBLE | YES | 0 |
| on_time_rank | BIGINT | YES | 0 |
| on_time_rate_vs_overall_pts | DOUBLE | YES | 0 |
| overall_on_time_rate | DOUBLE | YES | 0 |


## Versioning rules
- Version = MAJOR.MINOR.PATCH, one immutable file per version (`store/<layer>/<product>/v<version>/<product>.duckdb`). A published version is never edited, rebuilt in place or deleted; any change is a new version.
- **MAJOR**: breaking change (column removed/renamed/retyped, grain, key or business-definition change). The previous MAJOR stays readable until deprecated; consumers migrate on their own schedule.
- **MINOR**: additive (new columns, new companion tables, new data) with all existing columns and meanings unchanged.
- **PATCH**: fix or rebuild with an identical schema.
- Status lifecycle: `published` -> `current` (explicit `promote` after tests pass) -> `deprecated` (still readable, consumers told to move; at least one MAJOR/MINOR successor must be current first) -> `withdrawn` (not resolvable by default, e.g. wrong numbers; file kept for audit).
- Deprecation policy: a version is deprecated only after its successor is `current`; deprecated versions are kept for at least one full reporting cycle and are never deleted by the data engineering team without the owners' sign-off.
- Upstream dependencies are pinned per version. A new upstream version changes nothing here until this product is rebuilt against it as a new version.
- Consumers: `dp.connect('ops_delivery_performance', '<version>')` to pin, or `'current'` to follow the pointer. Full scheme: `contracts/VERSIONING.md`.
