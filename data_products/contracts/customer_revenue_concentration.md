# Customer revenue concentration (priority 2)

> **Product:** `customer_revenue_concentration` | **Version:** `1.0.0` | **Status:** `current` (see `store/registry.json` for the live status) | **Layer:** marts
> **Built at:** 2026-12-25T04:40:34Z | **Tests:** 17 run, all passed at build | **SHA-256:** `72694309a75878da...`
> **Upstream (pinned):** `core_fact_order_line` v1.0.0 (raw read-only for tests only)
> **File:** `data_products/store/marts/customer_revenue_concentration/v1.0.0/customer_revenue_concentration.duckdb` (read-only, immutable). Objects live in schema(s): `marts`.
> **Read it:** `dp.connect('customer_revenue_concentration', '1.0.0')` (pinned) or `dp.connect('customer_revenue_concentration')` (current). Default catalog is this file, so `marts.<table>` works unqualified; upstream pins are attached read-only as `up_<product>`.
> **Build:** `python3 data_products/dp.py build customer_revenue_concentration <new_version>` (SQL: `sql/60_mart_customer_revenue_concentration.sql`; tests: `tests/customer_revenue_concentration.sql`). Refresh = build a NEW version; v1.0.0 is never rebuilt in place.
> **Migration note:** v1.0.0 is the content of the legacy `finance.duckdb` snapshot (DEPRECATED, kept for audit) re-built into the versioned store. Table content is identical (row counts equal; EXCEPT-compared; only floating-point noise in DOUBLE columns such as `hhi_of_dimension_year`). Objects that were VIEWS in `finance.duckdb` are materialised TABLES here (a view cannot span separately versioned files). Statements below that mention `finance.duckdb`, `run_all.py` rebuilds or `core.`/`staging.` schema qualifiers describe the legacy layout; for upstream tables in v1.0.0 use the `up_<product>` alias, and see `contracts/VERSIONING.md`.
> **Row counts (v1.0.0):**
  - `marts.customer_concentration_summary`: 11
  - `marts.customer_revenue_total`: 150,000
  - `marts.customer_revenue_year`: 590,631
  - `marts.revenue_concentration_rollup`: 245

### Changelog
| Version | Date | Type | Notes |
|---|---|---|---|
| 1.0.0 | 2026-12-25 | initial | Baseline in the versioned store, migrated from legacy `finance.duckdb`; 17 tests pass; views materialised as tables. |
| 1.0.0-doc | 2026-12-25 | documentation | documentation correction, no data or schema change; v1.0.0 artifact unchanged |

Objects (all in `marts`):
- **customer_revenue_total** - grain: one row per customer (150,000; PK `customer_key`; includes 50,004 never-ordered with zero revenue and `is_never_ordered`). Lifetime net revenue (1998 partial), margin, `revenue_rank` (ties by customer_key), decile, `revenue_share`, `cumulative_revenue_share`, `customer_acctbal` (current snapshot, not point-in-time), `is_negative_balance`, `negative_balance_exposure`, `open_order_net_revenue`, `open_order_exposure_proxy_not_ar` (renamed from `exposure_proxy`; = negative-balance exposure + open order value; **PROXY, not accounts receivable**; it is ~99.99% open order value, 109.2bn vs 6.84m of negative balances, and open order value is itself ~95% post-cutoff synthetic artifact; see order_backlog).
- **customer_revenue_year** - grain: customer x order_year (590,631 rows; PK customer_key+order_year; only years with orders). orders, net revenue, margin, `revenue_share_of_year`, avg_order_value, open_order_net_revenue.
- **customer_concentration_summary** - one row per `metric` with `description` and typed columns: `value_ratio` DOUBLE (shares, HHI), `value_amount` DECIMAL(38,4) (money), `value_count` BIGINT (counts); exactly one is populated per row (the old DOUBLE `value` column is removed). Metrics: top_10/top_100/top_1000, `top_decile_of_all_150k_customers` (26.17%; deciles cut over all 150,000 customers incl. 50,004 with zero revenue, so inflated), `top_decile_of_ordering_customers` (18.38%; over the 99,996 customers with orders, the usual meaning), customers_total, customers_with_orders, customers_negative_balance, negative_balance_exposure_total, open_order_net_revenue_total, hhi_by_customer.
- **revenue_concentration_rollup** - grain: dimension (nation|region|segment) x member x order_year; revenue share, HHI per dimension-year, active customers, avg order value, orders per active customer.

Date basis: order date. Refresh: full rebuild. Owner: finance squad (`data-engineer` builds, `data-analyst` validates).

Results: top 10 = 0.028% of revenue, top 100 = 0.26%, top 1000 = 2.26%, top decile of all 150k customers = 26.2%, top decile of ordering customers = 18.4%; customer HHI 1.2e-5; HHI by nation 0.0400 (= 1/25), by region/segment 0.2000 (= 1/5): essentially perfectly flat. This is synthetic uniform data; it does not imply real diversification. Negative-balance customers 13,692; sum of absolute negative balances 6,837,832.80; open order value 109.19bn dwarfs it, so the proxy is dominated by open orders.

Rounding: full precision is stored; round only at presentation. Margin fields use estimated current standard cost (synthetic data, see sales_margin_pnl). Caveats: no AR/payments data, so true exposure is not computable. `c_acctbal` joined to history is a snapshot. Never sum `order_count` across segment rows of different grain. Tests all pass: revenue ties to P&L within 0.01, shares sum to 1 within 1e-9, 99,996 customers with orders, 13,692 negative.

## Column types and nullability (generated from DESCRIBE on the published v1.0.0 store file)

- **Lineage:** raw (read-only) -> **staging** (`staging.stg_*`, typed/renamed 1:1 with raw; see column list in `core_fact_order_line.md`) -> core (`core.fact_order_line`, dims) -> this product.
- Nullable = DESCRIBE `null` flag (CTAS columns carry no NOT NULL constraints, so this is YES everywhere); **Observed NULLs** = actual NULL count in the current build, the useful signal.

### marts.customer_revenue_total (150,000 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| customer_key | BIGINT | YES | 0 |
| customer_name | VARCHAR | YES | 0 |
| customer_nation | VARCHAR | YES | 0 |
| customer_region | VARCHAR | YES | 0 |
| market_segment | VARCHAR | YES | 0 |
| customer_acctbal | DECIMAL(15,2) | YES | 0 |
| is_negative_balance | BOOLEAN | YES | 0 |
| balance_band | VARCHAR | YES | 0 |
| is_never_ordered | BOOLEAN | YES | 0 |
| order_count | BIGINT | YES | 0 |
| line_count | BIGINT | YES | 0 |
| net_revenue | DECIMAL(20,4) | YES | 0 |
| gross_margin | DECIMAL(20,4) | YES | 0 |
| open_order_net_revenue | DECIMAL(20,4) | YES | 0 |
| revenue_rank | BIGINT | YES | 0 |
| revenue_decile | BIGINT | YES | 0 |
| revenue_share | DOUBLE | YES | 0 |
| cumulative_revenue_share | DOUBLE | YES | 0 |
| customer_margin_pct | DOUBLE | YES | 50,004 |
| avg_order_value | DOUBLE | YES | 50,004 |
| negative_balance_exposure | DECIMAL(15,2) | YES | 0 |
| open_order_exposure_proxy_not_ar | DECIMAL(21,4) | YES | 0 |

### marts.customer_revenue_year (590,631 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| customer_key | BIGINT | YES | 0 |
| order_year | INTEGER | YES | 0 |
| is_partial_year | BOOLEAN | YES | 0 |
| order_count | BIGINT | YES | 0 |
| line_count | BIGINT | YES | 0 |
| net_revenue | DECIMAL(38,4) | YES | 0 |
| gross_margin | DECIMAL(38,4) | YES | 0 |
| open_order_net_revenue | DECIMAL(38,4) | YES | 265,780 |
| customer_nation | VARCHAR | YES | 0 |
| customer_region | VARCHAR | YES | 0 |
| market_segment | VARCHAR | YES | 0 |
| revenue_share_of_year | DOUBLE | YES | 0 |
| customer_margin_pct | DOUBLE | YES | 0 |
| avg_order_value | DOUBLE | YES | 0 |

### marts.customer_concentration_summary (11 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| metric | VARCHAR | YES | 0 |
| description | VARCHAR | YES | 0 |
| value_ratio | DOUBLE | YES | 5 |
| value_amount | DECIMAL(38,4) | YES | 9 |
| value_count | BIGINT | YES | 8 |

### marts.revenue_concentration_rollup (245 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| dimension | VARCHAR | YES | 0 |
| member | VARCHAR | YES | 0 |
| order_year | INTEGER | YES | 0 |
| is_partial_year | BOOLEAN | YES | 0 |
| net_revenue | DECIMAL(38,4) | YES | 0 |
| customer_count_active | BIGINT | YES | 0 |
| order_count | BIGINT | YES | 0 |
| revenue_share | DOUBLE | YES | 0 |
| hhi_of_dimension_year | DOUBLE | YES | 0 |
| avg_order_value | DOUBLE | YES | 0 |
| orders_per_active_customer | DOUBLE | YES | 0 |


## Versioning rules
- Version = MAJOR.MINOR.PATCH, one immutable file per version (`store/<layer>/<product>/v<version>/<product>.duckdb`). A published version is never edited, rebuilt in place or deleted; any change is a new version.
- **MAJOR**: breaking change (column removed/renamed/retyped, grain, key or business-definition change). The previous MAJOR stays readable until deprecated; consumers migrate on their own schedule.
- **MINOR**: additive (new columns, new companion tables, new data) with all existing columns and meanings unchanged.
- **PATCH**: fix or rebuild with an identical schema.
- Status lifecycle: `published` -> `current` (explicit `promote` after tests pass) -> `deprecated` (still readable, consumers told to move; at least one MAJOR/MINOR successor must be current first) -> `withdrawn` (not resolvable by default, e.g. wrong numbers; file kept for audit).
- Deprecation policy: a version is deprecated only after its successor is `current`; deprecated versions are kept for at least one full reporting cycle and are never deleted by the data engineering team without the owners' sign-off.
- Upstream dependencies are pinned per version. A new upstream version changes nothing here until this product is rebuilt against it as a new version.
- Consumers: `dp.connect('customer_revenue_concentration', '<version>')` to pin, or `'current'` to follow the pointer. Full scheme: `contracts/VERSIONING.md`.
