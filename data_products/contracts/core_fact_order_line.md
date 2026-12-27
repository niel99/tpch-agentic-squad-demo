# core.fact_order_line (shared line-level fact)

> **Product:** `core_fact_order_line` | **Version:** `1.0.0` | **Status:** `current` (see `store/registry.json` for the live status) | **Layer:** core
> **Built at:** 2026-12-25T04:40:31Z | **Tests:** 19 run, all passed at build | **SHA-256:** `9007835acea48f1e...`
> **Upstream (pinned):** `stg_tpch` v1.0.0 (raw read-only for tests only)
> **File:** `data_products/store/core/core_fact_order_line/v1.0.0/core_fact_order_line.duckdb` (read-only, immutable). Objects live in schema(s): `core`.
> **Read it:** `dp.connect('core_fact_order_line', '1.0.0')` (pinned) or `dp.connect('core_fact_order_line')` (current). Default catalog is this file, so `core.<table>` works unqualified; upstream pins are attached read-only as `up_<product>`.
> **Build:** `python3 data_products/dp.py build core_fact_order_line <new_version>` (SQL: `sql/20_core_dims.sql`, `sql/30_core_fact_order_line.sql`; tests: `tests/core_fact_order_line.sql`, `tests/core_fact_order_line_totalprice.sql`). Refresh = build a NEW version; v1.0.0 is never rebuilt in place.
> **Migration note:** v1.0.0 is the content of the legacy `finance.duckdb` snapshot (DEPRECATED, kept for audit) re-built into the versioned store. Table content is identical (row counts equal; EXCEPT-compared; only floating-point noise in DOUBLE columns such as `hhi_of_dimension_year`). Objects that were VIEWS in `finance.duckdb` are materialised TABLES here (a view cannot span separately versioned files). Statements below that mention `finance.duckdb`, `run_all.py` rebuilds or `core.`/`staging.` schema qualifiers describe the legacy layout; for upstream tables in v1.0.0 use the `up_<product>` alias, and see `contracts/VERSIONING.md`.
> **Row counts (v1.0.0):**
  - `core.dim_customer`: 150,000
  - `core.dim_part`: 200,000
  - `core.dim_partsupp`: 800,000
  - `core.dim_supplier`: 10,000
  - `core.fact_order`: 1,500,000
  - `core.fact_order_line`: 6,001,215
  - `core.ref_parameters`: 1

### Changelog
| Version | Date | Type | Notes |
|---|---|---|---|
| 1.0.0 | 2026-12-25 | initial | Baseline in the versioned store, migrated from legacy `finance.duckdb`; 19 tests pass; views materialised as tables. |
| 1.0.0-doc | 2026-12-25 | documentation | documentation correction, no data or schema change; v1.0.0 artifact unchanged |

- **Purpose:** single source for all marts; every mart aggregates from it.
- **Grain:** one row per order line. **PK:** (`order_key`, `line_number`). 6,001,215 rows (tested = raw lineitem; unique; no nulls).
- **Build:** `sql/30_core_fact_order_line.sql`. Joins lineitem -> orders, customer, supplier, part (all 1:1 on key) and `partsupp` on BOTH `part_key` AND `supplier_key` (tested: 6,001,215 join rows; part-key-only join gives 24,004,860 = 4x fan-out).
- **Owner:** platform squad (`platform-engineer`). **Refresh:** full rebuild (`python3 data_products/run_all.py`); raw is static.
- **Key columns:** `gross_revenue` = l_extendedprice DECIMAL(18,4); `discount_amount`; `net_revenue` = ext*(1-disc) DECIMAL(18,4) (exact, no rounding); `tax_amount` = net*tax (pass-through, NOT revenue); `gross_incl_tax`; `estimated_standard_unit_cost` = current ps_supplycost; `estimated_supply_cost` = qty*unit cost; `gross_margin` = net_revenue - estimated_supply_cost; `is_negative_margin`; flags `is_open`, `is_returned`, `return_status`, `is_shipped_asof`, `is_partial_year` (1998), `is_partial_month` (Aug 1998); delivery day counts; denormalised customer/supplier nation+region, segment, brand, mfgr, type.
- **Deliberately absent:** `o_totalprice` (order-level; would fan out). It lives only in `core.fact_order` (grain: one row per order, 1,500,000) for reconciliation.
- **Related:** `core.dim_customer` (150,000), `core.dim_supplier` (10,000), `core.dim_part` (200,000), `core.dim_partsupp` (800,000), `core.ref_parameters` (as_of_date 1995-06-17, etc.).

## o_totalprice truth (tested, `tests/core_fact_order_line_totalprice.sql`; history: formerly `tests/03_order_totalprice_reconciliation.sql`, now in `tests/legacy/`)
`o_totalprice = SUM(ext*(1-disc)*(1+tax))` per order. At per-order tolerance 0.15: 0 of 1,500,000 orders fail (max abs diff 0.1093). Both earlier claims are consistent: at penny tolerance (0.01), 1,330,650 orders differ, which is the "~1.33M mismatch", but it is rounding in the generator, not a data error. It does not equal net revenue (only 26,658 orders within 0.15 of ex-tax net revenue by chance). Sum of o_totalprice differs from the computed sum by about 51k (0.00002%). Use lineitem for revenue; `o_totalprice` is a tax-inclusive order total.

## Caveats
Cost is an estimated standard cost (current partsupp cost applied to all history). Margin 64.9% is a synthetic-data artifact. 20,201 negative-margin lines are kept.

## Column types and nullability (generated from DESCRIBE on the published v1.0.0 store file)

- **Lineage:** raw (read-only) -> **staging** (`staging.stg_*`: typed, renamed, 1:1 with raw tables, no filtering) -> core (this contract) -> marts/ops.
- Nullable = DESCRIBE `null` flag (CTAS columns carry no NOT NULL constraints, so this is YES everywhere); **Observed NULLs** = actual NULL count in the current build, the useful signal.

### core.fact_order_line (6,001,215 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| order_key | BIGINT | YES | 0 |
| line_number | BIGINT | YES | 0 |
| customer_key | BIGINT | YES | 0 |
| part_key | BIGINT | YES | 0 |
| supplier_key | BIGINT | YES | 0 |
| order_date | DATE | YES | 0 |
| order_month | DATE | YES | 0 |
| order_quarter | DATE | YES | 0 |
| order_year | INTEGER | YES | 0 |
| ship_date | DATE | YES | 0 |
| commit_date | DATE | YES | 0 |
| receipt_date | DATE | YES | 0 |
| receipt_month | DATE | YES | 0 |
| ship_month | DATE | YES | 0 |
| order_status | VARCHAR | YES | 0 |
| order_priority | VARCHAR | YES | 0 |
| ship_mode | VARCHAR | YES | 0 |
| ship_instruct | VARCHAR | YES | 0 |
| return_flag | VARCHAR | YES | 0 |
| line_status | VARCHAR | YES | 0 |
| return_status | VARCHAR | YES | 0 |
| is_returned | BOOLEAN | YES | 0 |
| is_open | BOOLEAN | YES | 0 |
| is_shipped_asof | BOOLEAN | YES | 0 |
| is_partial_year | BOOLEAN | YES | 0 |
| is_partial_month | BOOLEAN | YES | 0 |
| quantity | DECIMAL(15,2) | YES | 0 |
| gross_revenue | DECIMAL(18,4) | YES | 0 |
| discount_rate | DECIMAL(15,2) | YES | 0 |
| tax_rate | DECIMAL(15,2) | YES | 0 |
| discount_amount | DECIMAL(18,4) | YES | 0 |
| net_revenue | DECIMAL(18,4) | YES | 0 |
| tax_amount | DECIMAL(20,6) | YES | 0 |
| gross_incl_tax | DECIMAL(20,6) | YES | 0 |
| estimated_standard_unit_cost | DECIMAL(15,2) | YES | 0 |
| estimated_supply_cost | DECIMAL(18,4) | YES | 0 |
| gross_margin | DECIMAL(18,4) | YES | 0 |
| is_negative_margin | BOOLEAN | YES | 0 |
| order_to_ship_days | BIGINT | YES | 0 |
| ship_to_receipt_days | BIGINT | YES | 0 |
| order_to_receipt_days | BIGINT | YES | 0 |
| commit_vs_receipt_days | BIGINT | YES | 0 |
| is_late_receipt | BOOLEAN | YES | 0 |
| is_late_ship | BOOLEAN | YES | 0 |
| market_segment | VARCHAR | YES | 0 |
| customer_nation | VARCHAR | YES | 0 |
| customer_region | VARCHAR | YES | 0 |
| customer_nation_key | INTEGER | YES | 0 |
| supplier_nation | VARCHAR | YES | 0 |
| supplier_region | VARCHAR | YES | 0 |
| supplier_nation_key | INTEGER | YES | 0 |
| brand | VARCHAR | YES | 0 |
| mfgr | VARCHAR | YES | 0 |
| part_type | VARCHAR | YES | 0 |

### core.fact_order (1,500,000 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| order_key | BIGINT | YES | 0 |
| customer_key | BIGINT | YES | 0 |
| order_status | VARCHAR | YES | 0 |
| order_date | DATE | YES | 0 |
| order_priority | VARCHAR | YES | 0 |
| source_order_total_price | DECIMAL(15,2) | YES | 0 |
| line_count | BIGINT | YES | 0 |
| net_revenue | DECIMAL(38,4) | YES | 0 |
| computed_total_incl_tax | DECIMAL(20,6) | YES | 0 |
| abs_diff_vs_total_price | DECIMAL(38,6) | YES | 0 |
| all_lines_closed | BOOLEAN | YES | 0 |
| all_lines_open | BOOLEAN | YES | 0 |

### core.dim_customer (150,000 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| customer_key | BIGINT | YES | 0 |
| customer_name | VARCHAR | YES | 0 |
| market_segment | VARCHAR | YES | 0 |
| customer_acctbal | DECIMAL(15,2) | YES | 0 |
| is_negative_balance | BOOLEAN | YES | 0 |
| balance_band | VARCHAR | YES | 0 |
| customer_nation_key | INTEGER | YES | 0 |
| customer_nation | VARCHAR | YES | 0 |
| customer_region_key | INTEGER | YES | 0 |
| customer_region | VARCHAR | YES | 0 |
| is_never_ordered | BOOLEAN | YES | 0 |

### core.dim_supplier (10,000 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| supplier_key | BIGINT | YES | 0 |
| supplier_name | VARCHAR | YES | 0 |
| supplier_acctbal | DECIMAL(15,2) | YES | 0 |
| supplier_nation_key | INTEGER | YES | 0 |
| supplier_nation | VARCHAR | YES | 0 |
| supplier_region_key | INTEGER | YES | 0 |
| supplier_region | VARCHAR | YES | 0 |

### core.dim_part (200,000 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| part_key | BIGINT | YES | 0 |
| part_name | VARCHAR | YES | 0 |
| mfgr | VARCHAR | YES | 0 |
| brand | VARCHAR | YES | 0 |
| part_type | VARCHAR | YES | 0 |
| part_size | INTEGER | YES | 0 |
| container | VARCHAR | YES | 0 |
| retail_price | DECIMAL(15,2) | YES | 0 |

### core.dim_partsupp (800,000 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| part_key | BIGINT | YES | 0 |
| supplier_key | BIGINT | YES | 0 |
| avail_qty | BIGINT | YES | 0 |
| estimated_standard_unit_cost | DECIMAL(15,2) | YES | 0 |

### core.ref_parameters (1 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| as_of_date | DATE | YES | 0 |
| max_order_date | DATE | YES | 0 |
| partial_order_year | INTEGER | YES | 0 |
| partial_order_month | DATE | YES | 0 |
| slow_moving_days_threshold | INTEGER | YES | 0 |
| demand_window_days | INTEGER | YES | 0 |
| stock_risk_cover_days_threshold | INTEGER | YES | 0 |
| overstock_cover_days_threshold | INTEGER | YES | 0 |

### staging.stg_lineitem (6,001,215 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| order_key | BIGINT | YES | 0 |
| line_number | BIGINT | YES | 0 |
| part_key | BIGINT | YES | 0 |
| supplier_key | BIGINT | YES | 0 |
| quantity | DECIMAL(15,2) | YES | 0 |
| extended_price | DECIMAL(15,2) | YES | 0 |
| discount_rate | DECIMAL(15,2) | YES | 0 |
| tax_rate | DECIMAL(15,2) | YES | 0 |
| return_flag | VARCHAR | YES | 0 |
| line_status | VARCHAR | YES | 0 |
| ship_date | DATE | YES | 0 |
| commit_date | DATE | YES | 0 |
| receipt_date | DATE | YES | 0 |
| ship_instruct | VARCHAR | YES | 0 |
| ship_mode | VARCHAR | YES | 0 |

### staging.stg_orders (1,500,000 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| order_key | BIGINT | YES | 0 |
| customer_key | BIGINT | YES | 0 |
| order_status | VARCHAR | YES | 0 |
| order_total_price | DECIMAL(15,2) | YES | 0 |
| order_date | DATE | YES | 0 |
| order_priority | VARCHAR | YES | 0 |

### staging.stg_customer (150,000 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| customer_key | BIGINT | YES | 0 |
| customer_name | VARCHAR | YES | 0 |
| nation_key | INTEGER | YES | 0 |
| customer_acctbal | DECIMAL(15,2) | YES | 0 |
| market_segment | VARCHAR | YES | 0 |

### staging.stg_part (200,000 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| part_key | BIGINT | YES | 0 |
| part_name | VARCHAR | YES | 0 |
| mfgr | VARCHAR | YES | 0 |
| brand | VARCHAR | YES | 0 |
| part_type | VARCHAR | YES | 0 |
| part_size | INTEGER | YES | 0 |
| container | VARCHAR | YES | 0 |
| retail_price | DECIMAL(15,2) | YES | 0 |

### staging.stg_partsupp (800,000 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| part_key | BIGINT | YES | 0 |
| supplier_key | BIGINT | YES | 0 |
| avail_qty | BIGINT | YES | 0 |
| supply_cost_unit | DECIMAL(15,2) | YES | 0 |

### staging.stg_nation (25 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| nation_key | INTEGER | YES | 0 |
| nation_name | VARCHAR | YES | 0 |
| region_key | INTEGER | YES | 0 |

### staging.stg_region (5 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| region_key | INTEGER | YES | 0 |
| region_name | VARCHAR | YES | 0 |

### staging.stg_supplier (10,000 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| supplier_key | BIGINT | YES | 0 |
| supplier_name | VARCHAR | YES | 0 |
| nation_key | INTEGER | YES | 0 |
| supplier_acctbal | DECIMAL(15,2) | YES | 0 |


## Versioning rules
- Version = MAJOR.MINOR.PATCH, one immutable file per version (`store/<layer>/<product>/v<version>/<product>.duckdb`). A published version is never edited, rebuilt in place or deleted; any change is a new version.
- **MAJOR**: breaking change (column removed/renamed/retyped, grain, key or business-definition change). The previous MAJOR stays readable until deprecated; consumers migrate on their own schedule.
- **MINOR**: additive (new columns, new companion tables, new data) with all existing columns and meanings unchanged.
- **PATCH**: fix or rebuild with an identical schema.
- Status lifecycle: `published` -> `current` (explicit `promote` after tests pass) -> `deprecated` (still readable, consumers told to move; at least one MAJOR/MINOR successor must be current first) -> `withdrawn` (not resolvable by default, e.g. wrong numbers; file kept for audit).
- Deprecation policy: a version is deprecated only after its successor is `current`; deprecated versions are kept for at least one full reporting cycle and are never deleted by the data engineering team without the owners' sign-off.
- Upstream dependencies are pinned per version. A new upstream version changes nothing here until this product is rebuilt against it as a new version.
- Consumers: `dp.connect('core_fact_order_line', '<version>')` to pin, or `'current'` to follow the pointer. Full scheme: `contracts/VERSIONING.md`.
