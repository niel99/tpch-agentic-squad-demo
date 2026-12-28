# Data quality and limitations

Full evidence and queries: `data_products/analysis/validation.md` (round 3 on top: the versioned v1.0.0 store; round 2 below it: the legacy single file) and `analysis/validation_queries/`.

## Test coverage (engineer)
Each product has its own test file (`data_products/tests/<product>.sql`; core has two) that runs inside `dp.py build` and is recorded in the registry (`tests_run`, `tests_passed`): stg_tpch 10, core_fact_order_line 19, sales_margin_pnl 14, customer_revenue_concentration 17, order_backlog 21, ops_delivery_performance 13, ops_inventory_supply_coverage 12 (all passed at build). `dp.py test <product> [version]` re-runs them. They cover totals, uniqueness, splits, shares and reconciliation to raw. They do not test what the age basis means; that is covered by the analyst's independent checks (C-series in validation_queries). A separate sandboxed concurrency suite (`tests/concurrency/test_versioning.py`) tests the versioning behaviour; the analyst read it and judged cases (a)-(f) genuine, with gaps listed in `validation.md` round 3. The core product has `tests/core_fact_order_line.sql` and `tests/core_fact_order_line_totalprice.sql`. `tests/legacy/` (numbered files such as `04_marts.sql`, `05_ops.sql`) is history from the deprecated single-file build only. Contract text corrections (the `-doc` changelog rows, e.g. `1.0.0-doc`) do not create a new data version; see [contracts/VERSIONING.md](../data_products/contracts/VERSIONING.md), section Documentation revisions.

## Independent validation results (analyst, from raw tables)
| Product | Result |
|---|---|
| sales_margin_pnl | PASS: net revenue 218,102,223,885.0001, cost 76,587,390,310.93, margin 141,514,833,574.0701 equal raw; no fan-out; splits by flag, segment, supplier region, year, quarter equal raw (diff 0); 6,001,215 lines |
| customer_revenue_concentration | PASS: totals tie to the P&L; 150,000 / 99,996 / 13,692 counts; shares sum to 1; top-N and rollups recomputed from raw match |
| order_backlog | PASS after the engineer's fixes: scopes reconcile to raw (pre_cutoff 5,511,383,449.63 / 151,615 lines; post_cutoff_artifact 103,678,208,447.85 / 2,853,383 lines; total 109,189,591,897.47), age to 1995-06-17 is 0-120 days for pre-cutoff, companion supplier x ship mode table reconciles per scope (diff 0), 0 status violations |
| Contracts | PASS: objects, columns, row counts and quoted numbers match the new names |
| Regression | None: P&L and customer totals identical to the first validation round |
| Versioned store (round 3) | PASS, no FAIL: every total identical to the previous round (net 218,102,223,885.0001, cost 76,587,390,310.93, backlog scopes 5,511,383,449.63 / 103,678,208,447.85, top decile of ordering customers 18.376%, `pre_cutoff_backlog_share` 2.527% = raw); former views (now tables) equal raw; contract headers equal registry (version, checksum, pins, tests, row counts); contract column types and NULL counts equal DESCRIBE for all 31 tables; `dp.py verify` 7/7 OK |
| Ops products (OUTSIDE original finance scope) | Data PASS against raw (delivery performance on all 69,996 rows, scorecard 10,000 suppliers, inventory 800,000 pairs: diff 0). Overstock label defect (67.9% called "of pairs") RESOLVED in the contract text (see concern 12) |

## Concerns finance readers must know
1. **Backlog is mostly a synthetic artifact, now made visible.** Line status was fixed at 1995-06-17 but orders continue to 1998-08-02, so every line of orders placed from 1996 on is open. `backlog_scope` separates `pre_cutoff` (5.51bn, 5.05%, genuine, 0-120 days old against 1995-06-17) from `post_cutoff_artifact` (103.68bn, 94.95%, not aged unfulfilled orders). Always quote both. Age is measured to the as-of date; post-cutoff lines have the `post_cutoff` bucket and a negative `age_days_vs_as_of`.
2. **Backlog share (50.06%) and the fulfilment-by-cohort rate are not KPIs.** They are step functions caused by the generator. Pre-cutoff only, backlog is 2.53% of total net revenue.
3. **Concentration looks perfectly flat** (nation HHI 0.0400 = 1/25, segment/region 0.2000 = 1/5, top 10 customers 0.028%). This is generator uniformity, not evidence of diversification. Quote `top_decile_of_ordering_customers` (18.376%); the 26.169% figure is over all 150,000 customers including 50,004 with no revenue.
4. **Margin of 64.9% is a synthetic artifact.** Cost is the current `ps_supplycost` (about one-third of retail price; average unit cost about 500 vs price about 1,500) applied to all history, with no freight or overhead. It is not an accounting margin and should not be benchmarked.
5. **`open_order_exposure_proxy_not_ar` is 99.99% open-order value** (negative balances 6.84m are 0.0063%), and open orders are themselves about 95% post-cutoff artifact. It is not accounts receivable; do not use for credit decisions.
6. **Non-additive counts:** `order_count_non_additive` (P&L main mart) and `backlog_orders_non_additive` must not be summed after dropping dimensions (summing the P&L column gives 5,986,852 vs 1,500,000). Use the month/year views' `order_count`.
7. **MoM** is not normalised for month length. **1998** is partial.
8. **Returns:** 24.6% of net revenue is flagged returned and is still in net revenue.
9. **Rounding is presentation-only.** Stored values are full precision; rounded figures in docs (for example 218.10bn) are display values. Do not round before summing or dividing.
10. **Cohort rate wording (corrected):** in `order_fulfillment_by_cohort` the rate is 1.0 only for order months up to 1995-01 (37 of 81 rows) and 0.0 for all post_cutoff_artifact rows; the pre_cutoff rows of 1995-02 to 1995-06 are mixed (for example 1995-05: 0.268, 1995-06: 0.065) because scope follows the order date while closure follows the ship date. Across all pre_cutoff rows 95.18% of lines are closed. Not a KPI.
11. **`total_backlog_share` (50.06%) is an inflated artifact**, 94.95% of it post-cutoff generator artifact. `order_status_summary.pre_cutoff_backlog_share` (2.527%) is the usable figure; both are table-level constants repeated on each of the 3 status rows, so never sum them (constants, not per-status shares; summing the three rows triples them).
12. **Ops products (OUTSIDE the original finance scope, added by another session):** data validated, overstock is 538,603 of 800,000 pairs = 67.33% of pairs, and 1,360.65bn of 2,003.61bn = 67.91% of inventory VALUE (re-queried from the ops_inventory_supply_coverage v1.0.0 file). The earlier "67.9% of pairs" wording was wrong; RESOLVED, see the resolved list below. Delivery and stock figures are synthetic (63% of lines late, cover of about 45,000 days) and carry no operational meaning.
13. **DOUBLE columns can differ in the last bit between builds.** Rebuilding the same data into the versioned store changed `revenue_concentration_rollup.hhi_of_dimension_year` on 145 rows (9 dimension-year groups) by at most 5.6e-17 (relative 3.5e-16), floating-point summation order; both builds equal the raw value within 1e-16. Compare DOUBLE columns with a tolerance, never with `=`.
14. **Isolation limits.** Versions are immutable by convention plus file mode 0444 and `dp.py verify` (checksum) rather than hard enforcement: a user with write access to the directory could still delete or replace a file or edit `registry.json`; `dp.connect` does not re-check the checksum; raw is not versioned (size and mtime only). Pins stop a published downstream version from seeing a newer upstream.

## Earlier concerns now RESOLVED (documentation, engineer)
- **Overstock label** ("67.9% of pairs"): contracts and docs now say 67.33% of pairs and 67.91% of value. Re-verified read-only from `ops_inventory_supply_coverage` v1.0.0 (800,000 pairs, 538,603 overstock, 1,360,645,430,339.78 of 2,003,609,409,006.92).
- **Stale "(view)" wording:** `sales_margin_pnl_month`, `sales_margin_pnl_year`, `order_fulfillment_by_cohort` and `inventory_supply_coverage_supplier` are described as tables (materialised from a former view); the store contains no views.
- **Stale test-file paths** in contracts (`tests/04_marts.sql`, `tests/05_ops.sql`, `tests/03_order_totalprice_reconciliation.sql`): contracts now cite `tests/<product>.sql` and `tests/core_fact_order_line_totalprice.sql`.
- **Missing column types for `stg_tpch`:** the contract now has a "Column types and nullability" section.
- These were contract text corrections only (changelog rows `1.0.0-doc` and `1.1.0-doc`); no data version was created and the artifacts and checksums are unchanged. See [contracts/VERSIONING.md](../data_products/contracts/VERSIONING.md).

## Still open (versioning, engineer)
- **Concurrency suite gaps:** the round-3 gaps are now covered by cases (k)-(p): the default upstream pin (it resolves to the dependency's version in the current release), a crashed build and stale reservation, a promote racing a build registration, the guards on `deprecate` and `withdraw`, plus a breaking upstream schema change and an upstream file changed in place. Still not covered: overwriting by deleting or renaming a published file.
- **Crashed builds leave temp files:** case (l) shows that a build killed with SIGKILL leaves `store/.tmp/<product>-v<version>-<pid>.duckdb` (and `.wal`). Nothing is published and a retry works, but nothing removes these files.
- **`dp.connect` does not check the checksum;** only `dp.py verify` does.
- **Immutability is by convention** (file mode 0444, no-replace publish, `verify`), not hard enforcement; see concern 14.

## Synthetic-data caveats
TPC-H uniform random generation: flat year-over-year revenue (about 33.0-33.3bn per full year), flat segment/nation shares, random comments, `o_shippriority` always 0, exactly one customer in three never orders (50,004 never ordered, 50,000 of them with custkey divisible by 3), 63% of lines received after commit date, 20,201 negative-margin lines (0.34%). Do not read business meaning into patterns. Profile: `data_products/analysis/profile.md`.

## What cannot be answered
- **Accounts receivable / DSO / cash collection:** no invoices or payments; `c_acctbal` is a current balance only.
- **Cost history, standard-cost variance, true COGS, inventory valuation:** only the current `ps_supplycost` exists.
- **Backlog trend or true ageing:** a single snapshot, and status is tied to 1995-06-17 (versioning keeps old versions readable, but every version is a snapshot of the same static raw data, so versions do not give a time series).
- **Real currency, FX, budget/forecast, cost centres, headcount:** not in the data.
- **Point-in-time customer credit risk:** balances are not time-variant.
- **Ship-date-basis revenue P&L:** not built (only expected ship month for backlog).
- Part-level backlog analysis: only via `core.fact_order_line`. Supplier and ship mode backlog are in `marts.order_backlog_by_supplier_shipmode`.
