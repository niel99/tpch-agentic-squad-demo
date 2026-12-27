# marts.sales_margin_pnl (priority 1)

> **Product:** `sales_margin_pnl` | **Version:** `1.0.0` | **Status:** `current` (see `store/registry.json` for the live status) | **Layer:** marts
> **Built at:** 2026-12-25T04:40:33Z | **Tests:** 14 run, all passed at build | **SHA-256:** `1b4ee3c06c17ee84...`
> **Upstream (pinned):** `core_fact_order_line` v1.0.0 (raw read-only for tests only)
> **File:** `data_products/store/marts/sales_margin_pnl/v1.0.0/sales_margin_pnl.duckdb` (read-only, immutable). Objects live in schema(s): `marts`.
> **Read it:** `dp.connect('sales_margin_pnl', '1.0.0')` (pinned) or `dp.connect('sales_margin_pnl')` (current). Default catalog is this file, so `marts.<table>` works unqualified; upstream pins are attached read-only as `up_<product>`.
> **Build:** `python3 data_products/dp.py build sales_margin_pnl <new_version>` (SQL: `sql/40_mart_sales_margin_pnl.sql`; tests: `tests/sales_margin_pnl.sql`). Refresh = build a NEW version; v1.0.0 is never rebuilt in place.
> **Migration note:** v1.0.0 is the content of the legacy `finance.duckdb` snapshot (DEPRECATED, kept for audit) re-built into the versioned store. Table content is identical (row counts equal; EXCEPT-compared; only floating-point noise in DOUBLE columns such as `hhi_of_dimension_year`). Objects that were VIEWS in `finance.duckdb` are materialised TABLES here (a view cannot span separately versioned files). Statements below that mention `finance.duckdb`, `run_all.py` rebuilds or `core.`/`staging.` schema qualifiers describe the legacy layout; for upstream tables in v1.0.0 use the `up_<product>` alias, and see `contracts/VERSIONING.md`.
> **Row counts (v1.0.0):**
  - `marts.sales_margin_pnl`: 4,304,239
  - `marts.sales_margin_pnl_month`: 80
  - `marts.sales_margin_pnl_year`: 7

### Changelog
| Version | Date | Type | Notes |
|---|---|---|---|
| 1.0.0 | 2026-12-25 | initial | Baseline in the versioned store, migrated from legacy `finance.duckdb`; 14 tests pass; views materialised as tables. |
| 1.0.0-doc | 2026-12-25 | documentation | documentation correction, no data or schema change; v1.0.0 artifact unchanged |

- **Purpose:** revenue, estimated standard cost and gross margin trend; reconciliation anchor.
- **Grain:** `order_month` x `customer_nation` x `supplier_nation` x `market_segment` x `brand` x `return_flag` (4,304,239 rows). **PK:** those six columns (tested unique). Also carries `order_quarter`, `order_year`, `customer_region`, `supplier_region` (functionally dependent).
- **Date basis:** `o_orderdate` (all columns). Tax is pass-through (`tax_amount_passthrough`, not in revenue). Cost = estimated standard cost. As-of for open/shipped logic: 1995-06-17.
- **Columns:** line_count, order_count_non_additive (renamed from order_count; distinct orders within the row, NEVER sum across rows, overcounts about 4x; use the month/year tables for order counts), units, gross_revenue, discount_amount, net_revenue (=gross-discount), tax_amount_passthrough, estimated_supply_cost, gross_margin, gross_margin_pct, avg_discount_pct, net_revenue_after_returns (return_flag<>'R'), negative_margin_line_count, is_partial_year, is_partial_month. Money DECIMAL(18,4)+; ratios DOUBLE, NULL-safe, computed after aggregation.
- **Companions:** `marts.sales_margin_pnl_month` (table (materialised from a former view); correct distinct order_count per month, MoM, YoY NULL for partial months), `marts.sales_margin_pnl_year` (table (materialised from a former view)).
- **Refresh:** full rebuild via `run_all.py`. **Owner:** finance squad (`data-engineer` builds, `data-analyst` validates).
- **Caveats:** `order_count_non_additive` is distinct within a row; do NOT sum it across rows (use `sales_margin_pnl_month` / `_year`, whose `order_count` is correct). 1998 is partial (orders to 1998-08-02; 133,623 orders vs ~227k): YoY not comparable. Customer region and supplier region are different attributions. **Margin caveat:** margin ~64.9% is synthetic: cost is the CURRENT estimated standard cost (`ps_supplycost`, no history, no landed cost), about one-third of retail price, so margin is an estimate and not an accounting margin. **Rounding:** all marts keep full precision (money DECIMAL, ratios DOUBLE); round only at presentation. Per year net revenue is flat by design (about 33.0-33.3bn per full year).
- **MoM caveat:** month-over-month growth in `sales_margin_pnl_month` is affected by month length (28-31 days; no day normalisation).
- **Tests (all pass):** net revenue 218,102,223,885.0001 (within 0.01 of 218,102,223,885.00; exact value carries 4 decimal places), margin 141,514,833,574.0701, 6,001,215 lines, splits by segment/region sum to total, net = gross - discount, quarters/years = months, partial flags.

## Column types and nullability (generated from DESCRIBE on the published v1.0.0 store file)

- **Lineage:** raw (read-only) -> **staging** (`staging.stg_*`, typed/renamed 1:1 with raw; see column list in `core_fact_order_line.md`) -> core (`core.fact_order_line`, dims) -> this product.
- Nullable = DESCRIBE `null` flag (CTAS columns carry no NOT NULL constraints, so this is YES everywhere); **Observed NULLs** = actual NULL count in the current build, the useful signal.

### marts.sales_margin_pnl (4,304,239 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| order_month | DATE | YES | 0 |
| order_quarter | DATE | YES | 0 |
| order_year | INTEGER | YES | 0 |
| is_partial_year | BOOLEAN | YES | 0 |
| is_partial_month | BOOLEAN | YES | 0 |
| customer_nation | VARCHAR | YES | 0 |
| customer_region | VARCHAR | YES | 0 |
| supplier_nation | VARCHAR | YES | 0 |
| supplier_region | VARCHAR | YES | 0 |
| market_segment | VARCHAR | YES | 0 |
| brand | VARCHAR | YES | 0 |
| return_flag | VARCHAR | YES | 0 |
| line_count | BIGINT | YES | 0 |
| order_count_non_additive | BIGINT | YES | 0 |
| units | DECIMAL(38,2) | YES | 0 |
| gross_revenue | DECIMAL(38,4) | YES | 0 |
| discount_amount | DECIMAL(38,4) | YES | 0 |
| net_revenue | DECIMAL(38,4) | YES | 0 |
| tax_amount_passthrough | DECIMAL(38,6) | YES | 0 |
| estimated_supply_cost | DECIMAL(38,4) | YES | 0 |
| gross_margin | DECIMAL(38,4) | YES | 0 |
| gross_margin_pct | DOUBLE | YES | 0 |
| avg_discount_pct | DOUBLE | YES | 0 |
| net_revenue_after_returns | DECIMAL(38,4) | YES | 1,174,237 |
| negative_margin_line_count | BIGINT | YES | 0 |

### marts.sales_margin_pnl_month (80 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| order_month | DATE | YES | 0 |
| order_year | INTEGER | YES | 0 |
| is_partial_year | BOOLEAN | YES | 0 |
| is_partial_month | BOOLEAN | YES | 0 |
| line_count | BIGINT | YES | 0 |
| order_count | BIGINT | YES | 0 |
| units | DECIMAL(38,2) | YES | 0 |
| gross_revenue | DECIMAL(38,4) | YES | 0 |
| discount_amount | DECIMAL(38,4) | YES | 0 |
| net_revenue | DECIMAL(38,4) | YES | 0 |
| estimated_supply_cost | DECIMAL(38,4) | YES | 0 |
| gross_margin | DECIMAL(38,4) | YES | 0 |
| net_revenue_after_returns | DECIMAL(38,4) | YES | 0 |
| gross_margin_pct | DOUBLE | YES | 0 |
| yoy_net_revenue_growth | DOUBLE | YES | 13 |
| mom_net_revenue_growth | DOUBLE | YES | 2 |

### marts.sales_margin_pnl_year (7 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| order_year | INTEGER | YES | 0 |
| is_partial_year | BOOLEAN | YES | 0 |
| order_count | BIGINT | YES | 0 |
| line_count | BIGINT | YES | 0 |
| units | DECIMAL(38,2) | YES | 0 |
| gross_revenue | DECIMAL(38,4) | YES | 0 |
| discount_amount | DECIMAL(38,4) | YES | 0 |
| net_revenue | DECIMAL(38,4) | YES | 0 |
| tax_amount_passthrough | DECIMAL(38,6) | YES | 0 |
| estimated_supply_cost | DECIMAL(38,4) | YES | 0 |
| gross_margin | DECIMAL(38,4) | YES | 0 |
| gross_margin_pct | DOUBLE | YES | 0 |


## Versioning rules
- Version = MAJOR.MINOR.PATCH, one immutable file per version (`store/<layer>/<product>/v<version>/<product>.duckdb`). A published version is never edited, rebuilt in place or deleted; any change is a new version.
- **MAJOR**: breaking change (column removed/renamed/retyped, grain, key or business-definition change). The previous MAJOR stays readable until deprecated; consumers migrate on their own schedule.
- **MINOR**: additive (new columns, new companion tables, new data) with all existing columns and meanings unchanged.
- **PATCH**: fix or rebuild with an identical schema.
- Status lifecycle: `published` -> `current` (explicit `promote` after tests pass) -> `deprecated` (still readable, consumers told to move; at least one MAJOR/MINOR successor must be current first) -> `withdrawn` (not resolvable by default, e.g. wrong numbers; file kept for audit).
- Deprecation policy: a version is deprecated only after its successor is `current`; deprecated versions are kept for at least one full reporting cycle and are never deleted by the data engineering team without the owners' sign-off.
- Upstream dependencies are pinned per version. A new upstream version changes nothing here until this product is rebuilt against it as a new version.
- Consumers: `dp.connect('sales_margin_pnl', '<version>')` to pin, or `'current'` to follow the pointer. Full scheme: `contracts/VERSIONING.md`.
