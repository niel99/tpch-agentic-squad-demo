# Data products catalog

Contracts (authoritative column lists and test results): `data_products/contracts/`. This page is the user-facing guide. All queries below were run against the versioned v1.0.0 files (they return the same numbers as the deprecated `finance.duckdb`). Currency is unspecified ("currency units"). Date basis is the order date (`o_orderdate`) unless stated.

Definitions of every measure: [kpi_definitions.md](kpi_definitions.md).

## Versions, status and file locations
Every product is an immutable DuckDB file per version under `data_products/store/` (paths relative to it); `current` is a pointer in `store/registry.json`, and readers use the current release (a consistent set of versions). All rows below were read from the registry: v1.0.0, status `current`, tests passed, checksums verified (`dp.py verify`). How to read or rebuild: [versioning_guide.md](versioning_guide.md).

| Product (registry name) | Version / status | File | Tables (rows) | Pinned upstream | Owner squad |
|---|---|---|---|---|---|
| `stg_tpch` | 1.0.0 / current | `staging/stg_tpch/v1.0.0/stg_tpch.duckdb` | 8 `staging.stg_*` | none (raw) | platform |
| `core_fact_order_line` | 1.0.0 / current | `core/core_fact_order_line/v1.0.0/core_fact_order_line.duckdb` | `core.fact_order_line` (6,001,215), `fact_order` (1,500,000), 4 dims, `ref_parameters` | stg_tpch 1.0.0 | platform |
| `sales_margin_pnl` | 1.0.0 / current | `marts/sales_margin_pnl/v1.0.0/sales_margin_pnl.duckdb` | `marts.sales_margin_pnl` (4,304,239), `_month` (80), `_year` (7) | core 1.0.0 | finance |
| `customer_revenue_concentration` | 1.0.0 / current | `marts/customer_revenue_concentration/v1.0.0/customer_revenue_concentration.duckdb` | `customer_revenue_total` (150,000), `customer_revenue_year` (590,631), `customer_concentration_summary` (11), `revenue_concentration_rollup` (245) | core 1.0.0 | finance |
| `order_backlog` | 1.0.0 / current | `marts/order_backlog/v1.0.0/order_backlog.duckdb` | `order_backlog` (28,576), `_by_supplier_shipmode` (132,037), `_by_ship_month` (48), `order_status_summary` (3), `order_fulfillment_by_cohort` (81) | core 1.0.0 | finance |
| `ops_delivery_performance` | 1.0.0 / current | `marts/ops_delivery_performance/v1.0.0/ops_delivery_performance.duckdb` | `ops.delivery_performance` (69,996), `ops.supplier_delivery_scorecard` (10,000) | core 1.0.0 | ops |
| `ops_inventory_supply_coverage` | 1.1.0 / current (promoted 2026-12-25); 1.0.0 / published (readable) | `marts/ops_inventory_supply_coverage/v1.0.0/...duckdb` and `v1.1.0/ops_inventory_supply_coverage.duckdb` | `ops.inventory_supply_coverage` (800,000), `ops.inventory_supply_coverage_supplier` (10,000) | core 1.0.0 | ops |

All products above are in release `r1` (one core, 1.0.0; cross-product tests passed). Reading: use the current release, which exposes every product under the `marts.` / `core.` / `ops.` names used in the examples below, all built on one core (`SELECT * FROM release_info` shows the versions). A single product version can also be opened on its own; pinned upstreams are then attached read-only as `up_<product>`:
```python
import sys; sys.path.insert(0, '/Users/niel/Desktop/Study/multi-agent-arch/data_products'); import dp
con = dp.connect_release()                        # recommended; dp.connect_release('r1') pins the release
# con = dp.connect('order_backlog', '1.0.0')      # one product version (validation)
con.execute("SELECT backlog_scope, sum(backlog_net_revenue) FROM marts.order_backlog GROUP BY 1").fetchall()
```
`sales_margin_pnl_month`, `sales_margin_pnl_year`, `order_fulfillment_by_cohort` and `inventory_supply_coverage_supplier` are tables (materialised from a former view of the legacy single file); their numbers were checked against raw. `stg_tpch`'s contract now has a column-types section (generated from DESCRIBE on the published v1.0.0 file). Contract text corrections (the `-doc` changelog rows, e.g. `1.0.0-doc`) do not create a new data version; see [contracts/VERSIONING.md](../data_products/contracts/VERSIONING.md), section Documentation revisions.

## Shared core: `core.fact_order_line`
- Purpose: single line-level source for all marts. Grain: one row per order line, PK (`order_key`, `line_number`), 6,001,215 rows.
- Key columns: `net_revenue`, `tax_amount`, `estimated_supply_cost`, `gross_margin`, `is_open`, `is_returned`, `is_negative_margin`, order date/month/quarter/year, customer and supplier nation/region, `market_segment`, `brand`.
- Related: `core.fact_order` (one row per order, carries `o_totalprice` for reconciliation only), `core.dim_customer`, `dim_supplier`, `dim_part`, `dim_partsupp`, `core.ref_parameters`.
- Contract: [core_fact_order_line.md](../data_products/contracts/core_fact_order_line.md)

## 1. `marts.sales_margin_pnl`
- **Purpose:** revenue, estimated cost and gross margin trend; the reconciliation anchor for the other products.
- **Grain:** order_month x customer_nation x supplier_nation x market_segment x brand x return_flag (4,304,239 rows). Also carries order_quarter, order_year, customer_region, supplier_region.
- **Key columns:** `gross_revenue`, `discount_amount`, `net_revenue`, `tax_amount_passthrough`, `estimated_supply_cost`, `gross_margin`, `gross_margin_pct`, `net_revenue_after_returns`, `line_count`, `units`, `is_partial_year`, `is_partial_month`.
- **Companion tables:** `marts.sales_margin_pnl_month` (correct distinct order counts, MoM, YoY), `marts.sales_margin_pnl_year` (tables (materialised from a former view) in the versioned store).
- **Order counts:** the main mart carries `order_count_non_additive` (distinct orders within the row; never sum it). The month/year tables carry the additive-safe `order_count`.
- **Contract / version:** v1.0.0, [sales_margin_pnl.md](../data_products/contracts/sales_margin_pnl.md)

Example: annual P&L (use the year table, not the main mart, for order counts).
```sql
SELECT order_year, is_partial_year, order_count, net_revenue, estimated_supply_cost, gross_margin, gross_margin_pct
FROM marts.sales_margin_pnl_year ORDER BY order_year;
```
Example: margin by supplier region and customer segment.
```sql
SELECT supplier_region, market_segment, sum(net_revenue) net_revenue,
       sum(gross_margin) / nullif(sum(net_revenue), 0) AS margin_pct   -- ratio after aggregation
FROM marts.sales_margin_pnl GROUP BY ALL ORDER BY 1, 2;
```
Caveats
- Never sum `order_count_non_additive` in the main mart: summing it gives 5,986,852 instead of 1,500,000. Use `order_count` in the month/year tables.
- Customer region and supplier region are different attributions: always name which one.
- 1998 is partial (orders end 1998-08-02; August has 1,199 orders vs about 19,000 in a full month). YoY and MoM are NULL for partial months.
- **MoM is not normalised for month length** (28 to 31 days): full-month MoM runs from -12.3% to +13.3%, partly a calendar effect (for example February vs January). Prefer YoY for trend reading (full-month range -3.4% to +3.2%).
- Cost is an estimate (current partsupp cost applied to all history). **The 64.9% margin is a synthetic artifact** (average unit cost about 500 vs price about 1,500); do not benchmark it or read it as performance.
- Rounding is presentation-only: stored values are full precision.
- Returned (flag R) lines, 24.6% of net revenue, remain in net revenue; use `net_revenue_after_returns` for the deduction view.

## 2. Customer revenue concentration (`marts.customer_*`, `marts.revenue_concentration_rollup`)
- **Purpose:** revenue concentration by customer, nation, region, segment; customer balance flags.
- **Objects and grain:**
  - `marts.customer_revenue_total`: one row per customer, all 150,000 (50,004 never ordered, revenue 0, `is_never_ordered`). Lifetime revenue, `revenue_rank`, `revenue_decile`, `revenue_share`, `cumulative_revenue_share`, `customer_acctbal`, `is_negative_balance`, `open_order_net_revenue`, `open_order_exposure_proxy_not_ar`.
  - `marts.customer_revenue_year`: customer x order_year (590,631 rows).
  - `marts.customer_concentration_summary`: 11 metric rows with a `description`; typed value columns `value_ratio` (shares, HHI), `value_amount` (money), `value_count` (counts), exactly one populated per row.
  - `marts.revenue_concentration_rollup`: nation | region | segment x order_year, with share, HHI, active customers.
- **Contract / version:** v1.0.0, [customer_revenue_concentration.md](../data_products/contracts/customer_revenue_concentration.md)

Example: concentration summary.
```sql
SELECT metric, value_ratio, value_amount, value_count, description FROM marts.customer_concentration_summary;
```
Example: top 10 customers with balance flag.
```sql
SELECT customer_key, customer_nation, market_segment, net_revenue, revenue_share, customer_acctbal, is_negative_balance
FROM marts.customer_revenue_total ORDER BY revenue_rank LIMIT 10;
```
Caveats
- Verified results: top 10 = 0.028%, top 100 = 0.258%, top 1000 = 2.26%; customer HHI 1.2e-05; nation HHI 0.040 (= 1/25), region and segment 0.200 (= 1/5). The data is uniform by construction; this does NOT show real diversification.
- `top_decile_of_all_150k_customers` (26.2%) divides customers into deciles including the 50,004 customers with zero revenue. Among the 99,996 ordering customers the top 10% hold 18.376% (`top_decile_of_ordering_customers`, the usual meaning; independently recomputed from raw). Quote this one.
- `c_acctbal` is a current snapshot, not point-in-time. 13,692 customers are negative, summing to 6,837,832.80 in absolute value.
- `open_order_exposure_proxy_not_ar` = negative balances + open order value. It is a PROXY, not accounts receivable, and is 99.99% open orders (negative balances are 0.0063% of it; see the backlog caveat).

## 3. Order backlog (`marts.order_backlog*`)
- **Purpose:** revenue sitting in open lines, split by scope and age, with supplier and ship mode detail and expected ship month.
- **Objects and grain:**
  - `marts.order_backlog`: order_month x customer_nation x market_segment x order_priority x `backlog_scope` x `age_bucket` (28,576 rows). `as_of_date` (1995-06-17) is on every row. Measures: `backlog_lines`, `backlog_orders_non_additive`, `backlog_units`, `backlog_net_revenue`, `backlog_estimated_supply_cost`, `backlog_margin`, `age_days_vs_as_of` (line-weighted average), `age_days_vs_as_of_min`, `age_days_vs_as_of_max`.
  - `marts.order_backlog_by_supplier_shipmode` (new): backlog_scope x supplier_key x ship_mode (132,037 rows), with supplier nation/region and additive measures. Use it for supplier and ship mode questions; it reconciles to `order_backlog` per scope.
  - `marts.order_backlog_by_ship_month`: expected ship month x backlog_scope (with `as_of_date`).
  - `marts.order_status_summary`: orders by status O/F/P with status-rule violations (0), plus two table-level constants repeated on each of the 3 rows: `total_backlog_share` (0.5006, ALL open revenue / total net revenue) and `pre_cutoff_backlog_share` (0.02527, pre-cutoff open revenue only / total net revenue). Never sum them over the rows.
  - `marts.order_fulfillment_by_cohort`: closed-line rate per order month x backlog_scope (with `as_of_date`; 81 rows). Not a KPI: the rate is 1.0 only for order months up to 1995-01 (37 of 81 rows), 0.0 on every `post_cutoff_artifact` row, and mixed for the `pre_cutoff` rows of 1995-02 to 1995-06 (for example 1995-05: 0.268, 1995-06: 0.065), because scope follows the order date while closure follows the ship date.
- **Contract / version:** v1.0.0, [order_backlog.md](../data_products/contracts/order_backlog.md)

`backlog_scope`: `pre_cutoff` = order date on or before 1995-06-17 (genuine backlog: 5,511,383,449.63, 151,615 lines, 57,280 orders); `post_cutoff_artifact` = order date after the cutoff (103,678,208,447.85, 2,853,383 lines, 713,307 orders; a generator artifact, not aged unfulfilled orders). They sum to 109,189,591,897.47. Quote the split next to every headline.

Example: backlog by scope (always run this first).
```sql
SELECT backlog_scope, sum(backlog_lines) lines, sum(backlog_net_revenue) net_revenue
FROM marts.order_backlog GROUP BY 1 ORDER BY 1;
```
Example: genuine backlog ageing.
```sql
SELECT age_bucket, sum(backlog_lines) lines, sum(backlog_net_revenue) net_revenue
FROM marts.order_backlog WHERE backlog_scope = 'pre_cutoff' GROUP BY 1 ORDER BY 1;
```
Example: genuine backlog by ship mode and supplier region.
```sql
SELECT ship_mode, supplier_region, sum(backlog_net_revenue) net_revenue
FROM marts.order_backlog_by_supplier_shipmode WHERE backlog_scope = 'pre_cutoff' GROUP BY ALL ORDER BY 3 DESC;
```
Caveats (important)
- Open line = `l_linestatus = 'O'`. Verified: this is exactly `ship_date > 1995-06-17` on all 6,001,215 lines.
- Age is measured to `as_of_date` 1995-06-17 (not 1998-08-02). `age_bucket` values: `0-30`, `31-90`, `91-180`, `post_cutoff`. Pre-cutoff age is 0 to 120 days (0-30: 2.48bn; 31-90: 2.69bn; 91-180: 0.35bn). There is no 181-365 or >365 bucket in the data.
- `post_cutoff_artifact` lines have no meaningful age: `age_days_vs_as_of` is negative (average -571 days, range -1142 to -1). Never present it as ageing.
- `backlog_orders_non_additive` is distinct orders within the row; do not add it after dropping dimensions.
- `order_status_summary.total_backlog_share` (50.06% of total net revenue) is an INFLATED ARTIFACT, not a business KPI: 94.95% of it is the post-cutoff generator artifact. Use `pre_cutoff_backlog_share` (2.53% = 5.51bn / 218.10bn; the pre-cutoff slice is 5.05% of the backlog headline).
- One snapshot only: no backlog trend. `o_shippriority` is constant and unused.

## Ops products (OUTSIDE the original finance scope)
Added by a separate session for an Operations Manager; finance did not request them. Data validated against raw (all comparisons diff 0, `validation.md` round 3); contracts: [ops_delivery_performance.md](../data_products/contracts/ops_delivery_performance.md), [ops_inventory_supply_coverage.md](../data_products/contracts/ops_inventory_supply_coverage.md). `ops_delivery_performance` is v1.0.0, current (contract-only doc revision 1.0.0-doc2). `ops_inventory_supply_coverage` v1.1.0 (adds `days_of_cover_pctile`, otherwise identical) is current; pin `'1.0.0'` for the previous version.

### `ops.delivery_performance` and `ops.supplier_delivery_scorecard` (product `ops_delivery_performance`)
- Grain: order_month x order_priority x ship_mode x supplier_nation (69,996 rows); scorecard one row per supplier (10,000). Late receipt = `l_receiptdate > l_commitdate`. Overall 3,793,296 of 6,001,215 lines late: on-time 36.79%. Supplier on-time range 28.4% to 45.2%; `low_volume` is never TRUE (lines per supplier 517 to 694).
- Roll up by summing counts and then recomputing rates; never average `on_time_rate`. `on_time_rank` carries no real signal (supplier spread sd 2.007 pts equals binomial noise 1.969; 8,321 suppliers in 2,319 tied groups): do not act on it. 1998-08 is partial (4,783 lines): exclude from trends. Synthetic: ship modes look identical and receipt dates run past the last order date.

### `ops.inventory_supply_coverage` and `ops.inventory_supply_coverage_supplier` (product `ops_inventory_supply_coverage`)
- Grain: part x supplier (800,000 pairs); supplier rollup 10,000 rows. Inventory value 2,003,609,409,006.92 (= sum of `ps_availqty * ps_supplycost`); demand window 365 days ending 1998-08-02; flags: stock risk 7,631 pairs, no demand 256,717, slow moving 255,966, never sold 459.
- Overstock (cover over 730 days) is 538,603 pairs = 67.33% of the 800,000 pairs and 67.91% of inventory VALUE (1,360.65bn of 2,003.61bn; the contract's earlier "67.9% of pairs" label was a text defect, corrected in the contract changelog without a new data version). Stock is far above demand (synthetic), so the flag does not discriminate; use `days_of_cover_pctile` (new in 1.1.0, 0-1 percent_rank over the 543,283 pairs with non-NULL cover, NULL otherwise). Stock risk is driven by the 1995-06-17 open flag, not window demand. 751 pairs are no-demand but not slow-moving (boundary day). `avail_qty` is a snapshot without date; "open demand" is mostly the post-cutoff artifact (see backlog).
