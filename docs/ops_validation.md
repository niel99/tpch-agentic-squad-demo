# Ops data products: independent validation

> Status note (round 3): written against the legacy `finance.duckdb` before versioning. The ops products now live in the versioned store (`ops_delivery_performance`, `ops_inventory_supply_coverage`, v1.0.0, current) and were re-validated against raw in `data_products/analysis/validation.md` round 3 (all PASS on data). They are OUTSIDE the original finance scope (added by another session). Defect D1 (overstock 67.9% is a share of value, not pairs) is now RESOLVED in the contract text (538,603 of 800,000 pairs = 67.33%; 1,360.65bn of 2,003.61bn = 67.91% of value; re-queried from the v1.0.0 store file). `ops.inventory_supply_coverage_supplier` is a table (materialised from a former view). The test file is now `tests/ops_inventory_supply_coverage.sql` (formerly `tests/05_ops.sql`, now in `tests/legacy/`). Contract text corrections do not create a new data version; see `data_products/contracts/VERSIONING.md`.

Scope: `ops.delivery_performance`, `ops.supplier_delivery_scorecard`, `ops.inventory_supply_coverage`, `ops.inventory_supply_coverage_supplier` (then a view, now a table materialised from a former view) in the legacy `data_products/finance.duckdb` (deprecated; the same objects are in the versioned store). All numbers below come from queries I ran against `tpch_sf1.duckdb` (raw) and the finance DB (read-only). Recomputes use raw tables directly (lineitem, orders, supplier, nation, region, part, partsupp), not core, except where noted. Nothing was modified.

## Verdict
Data is correct. All reconciliations and flag recomputes match with zero differences. One documentation defect (67.9% overstock label, since resolved), one stale number in the requirements doc, and several design observations about meaningfulness. No data defects.

## Defects and discrepancies
| # | Severity | Item |
|---|---|---|
| D1 | Doc defect (RESOLVED) | Overstock share is stated as "67.9% of pairs" (lead/engineer reporting; contract says 538,603 and 67.9%). Actual: 538,603 / 800,000 = **67.33%** of pairs. 67.91% is the **value** share (1,360.65bn / 2,003.61bn). Label fixed in `ops_inventory_supply_coverage.md`. |
| D2 | Doc nit | `docs/ops_requirements.md` (since moved to `data_products/requirements/ops_delivery_performance.md`) says "roughly 84 months". Actual distinct order months = **80** (1992-01 to 1998-08); 69,996 rows. |
| D3 | Design note (not a data bug) | 751 pairs are `is_no_demand` TRUE but `is_slow_moving` FALSE (last order exactly 365 days before max_order_date, i.e. 1997-08-02; window is (d-365, d] so that date is excluded while slow-moving needs > 365). Contract already documents it; just be aware the two flags are not nested. |

## Product 1: delivery
Method: rebuilt the full grain from raw (lineitem x orders x supplier x nation x region, order month via `date_trunc('month', o_orderdate)`) and full-outer-joined to the mart.

- Grain: 69,996 rows, 69,996 distinct (order_month, order_priority, ship_mode, supplier_nation). Raw rebuild also 69,996 cells. Full-outer-join mismatches across line_count, units, late_receipt, late_ship, the three day sums, sum_days_late, max_days_late and region: **0**.
- Totals: line_count 6,001,215; units 153,078,795.00; late receipts 3,793,296; late ship 3,024,925; sum order-to-ship 365,979,195 (avg 60.98); sum ship-to-receipt 93,005,813 (avg 15.50). All equal raw. Overall on-time 0.367912 (raw 0.36791199782).
- Bounds/nulls: on_time_rate within [0,1] everywhere; on_time_rate and avg columns equal recompute to 1e-9; late <= lines everywhere; no nulls in any dimension or order_year. `max_days_late` NULL in 42 cells, exactly the 42 with zero late lines (sum_days_late is not misleading there). Late-when-late average 41.27 days, max 121, min 2 (late means > 0 so min plausible).
- Supplier region functionally dependent on nation (0 nations with >1 region). 5 priorities, 7 ship modes, 25 nations, 5 regions.
- Partial periods: 1998 is_partial_year TRUE (8 months, 6,996 rows); is_partial_month TRUE only for 1998-08 (871 rows, 4,783 lines, max 15 lines per cell, because orders end 1998-08-02, so 2 days). 1998-07 has 77,744 lines (full). Consumers must exclude 1998-08 from trend charts: its cells have 1 to 15 lines and 166 cells show on_time_rate of exactly 0 or 1.
- Receipt dates beyond 1998-08-02: 191,400 lines (to 1998-12-31). Included, as contracted.
- Ship-mode on-time: 0.36674 (MAIL) to 0.36840 (RAIL), spread 0.17 points. Yearly on-time 0.3662 to 0.3693; full-month on-time 36.35% to 37.29%. Nation range 36.54% (JAPAN) to 36.91% (IRAQ). No signal anywhere (synthetic).
- Cell sizes: excluding 1998-08, min 47 lines, median 87. Cell-level on_time_rate (n>=30) spans 15.2% to 59.4%: that is sampling noise, not performance.

### Scorecard
- 10,000 rows, 10,000 distinct supplier_key; totals equal the mart and raw (6,001,215 lines, 153,078,795 units, 3,793,296 late, 3,024,925 late ship). Per-supplier recompute from raw lineitem (lines, units, late, late ship, avg ship-to-receipt, avg days late when late, on_time_rate) and name/nation/region from raw supplier: **0 mismatches**. Nation-level roll-up of scorecard vs mart: 0 differences.
- overall_on_time_rate and on_time_rate_vs_overall_pts correct (recomputed; pts range -8.34 to +8.39). No nulls.
- `low_volume`: never TRUE (min 517 lines per supplier). Guard is inert, as the contract says.
- Rank: equals standard `rank()` over exact fraction late/lines ascending (0 mismatches; 9,963 differ from dense_rank, so it is ranked with gaps, max rank 10,000). Tie handling is exact: I cross-multiplied counts (k1*n2 = k2*n1) and found 16,082 supplier pairs with exactly equal rates, all sharing a rank, and 0 equal-rate pairs with different ranks (no floating-point splitting).

## Product 2: inventory
Method: rebuilt every pair from raw partsupp left join lineitem x orders, with window (1998-08-02 minus 365, 1998-08-02], then compared all columns.

- Rows 800,000, unique (part_key, supplier_key) 800,000. Full-outer-join to raw rebuild: **0 mismatches** on avail_qty, unit_cost, inventory_value, lifetime_units_sold, demand_units_window, open_demand_units, last_order_date, days_since_last_order.
- Totals: sum(avail_qty) 4,002,581,547 = raw; sum(inventory_value) 2,003,609,409,006.92 = raw sum(ps_availqty*ps_supplycost); lifetime units 153,078,795; open_demand_units 76,633,518 = raw `l_linestatus='O'` quantity = core is_open quantity; window demand 23,203,046; 459 pairs with NULL last_order_date.
- Derived columns: avg_daily_demand = window/365, days_of_cover = avail/avg_daily_demand, open_demand_coverage_ratio: 0 deviations. days_of_cover NULL exactly when window demand is 0; no negatives, no division errors. Flags have no NULLs.
- Flags recomputed independently from contract text (stock_risk, no_demand, slow_moving, overstock): 0 disagreements each.

| Flag | Pairs | Inventory value |
|---|---|---|
| stock_risk | 7,631 (all from open_demand > avail; cover < 30 days: 159, all already inside the 7,631) | 244.27m |
| no_demand | 256,717 | 642.82bn |
| slow_moving | 255,966 | 640.91bn |
| overstock | 538,603 (**67.33%** of pairs; 99.14% of the 543,283 pairs with defined cover) | 1,360.65bn (67.91% of value) |

- Edge cases: 459 never-sold pairs (1.136bn value) all have no_demand TRUE, slow_moving TRUE, NULL cover, NULL days_since_last_order, NULL coverage ratio, zero open demand, risk FALSE, overstock FALSE (NULL cover gives FALSE, not NULL). Unsold pairs are therefore never "overstock" even though they are the most overstocked; use no_demand/slow_moving for them. No nulls in names, brand, mfgr, part_type, cost, value. avail_qty 1 to 9,999, unit_cost 1.00 to 1,000.00. Name/brand/mfgr/type/supplier geography equal raw (0 mismatches).
- Supplier table (a view in the legacy file): 10,000 rows, 80 pairs each; sums of pairs, avail_qty, inventory_value, window demand, open demand and all four flag counts and values equal both the pair-level totals and a per-supplier regroup (0 mismatches). days_of_cover is a ratio of sums (matches recompute; range 39,071 to 112,830 days). The naive average of pair cover would be 106,357 days, so consumers must not average the pair column; the table is right. stock_risk_pair_share correct.
- Window boundary: 573 orders dated exactly 1997-08-02 fall outside the window; the window spans 365 order dates (228,232 orders).

## Meaningfulness
Overstock at 730 days (67.3% of pairs) is not meaningful as a binary flag.
- Cover distribution (pairs with demand): p1 863 days, p5 4,236, p10 8,477, median 45,512, p90 197,190, p99 1,287,753, max 3,647,445, min 2.9. Fewer than 1% of pairs are under the 730 threshold; 540,909 exceed 365 days and 520,001 exceed 3,650 days (10 years). Any threshold from 1 to 10 years gives roughly the same answer, so the flag does not separate anything.
- Cause: median stock 5,003 units vs median 22 units of demand in the window (p10 = 0, p90 = 73). Stock is uniform 1-9,999 and demand is about 29 units per pair per year, so cover is dominated by Poisson-like noise in small demand counts. Use cover rank/percentile or value at risk, not the boolean.
- Stock risk is also mostly an artifact: 100% of the 7,631 flagged pairs come from open_demand > avail_qty. Open demand is `is_open` (ship_date > 1995-06-17, verified 0 exceptions in 6,001,215 lines; 94.95% of open lines belong to orders dated after 1995-06-17; open qty is 76.6m vs 23.2m window demand), so it is mostly lifetime shipping history, not unfulfilled demand. 1,696 flagged pairs have zero window demand. Treat stock_risk as "historic open units exceed snapshot stock", not an operational shortage; the 30-day cover rule contributes nothing beyond it.

Supplier rank ties and rank meaning:
- 8,321 of 10,000 suppliers sit in 2,319 tied groups; 1,679 have a unique rank; 3,998 distinct ranks; the largest tie is 34 suppliers at rank 3,596. Ties are expected because rates are ratios of integers (about 600 lines, one late line moves the rate about 0.17 points).
- More importantly, the spread of supplier on-time rates (sd 2.007 points, range 28.4% to 45.2%) matches pure binomial sampling noise at p = 0.368 and n about 600 (expected sd 1.969 points). So the ranking, ties or not, carries no evidence of real supplier differences. The top supplier (5699: 330 late of 602, 45.2%) and bottom are chance. Do not use rank for supplier action; if shown, label as illustrative and consider a confidence interval or exclusion of the rank.

## Caveats
- Synthetic data: 63% late, 61-day order-to-ship, flat ship modes and uniform stock are not business signals.
- The lock on finance.duckdb was held intermittently by other processes, so I retried reads; no effect on results.
- Test SQL was not reviewed; this validation was independent of it (the current per-product tests are `data_products/tests/ops_delivery_performance.sql` and `ops_inventory_supply_coverage.sql`; the old `05_ops.sql` is in `tests/legacy/`).

## Requests
- data-engineer: (done: the pair-share label is fixed, 67.33% of pairs, 67.91% of value); optionally add a percentile column for days_of_cover and a `confidence`/`rank_is_noise` note on the scorecard; consider making is_no_demand and is_slow_moving nested or documenting the 751 boundary pairs in the table description.
- financial-analyst / ops owner: decide whether to keep the stock_risk flag semantics (open demand from the 1995-06-17 status) or switch to window demand vs stock; drop overstock as a binary or raise the threshold relative to the cover percentile.
- Dashboards must exclude 1998-08 from monthly trends.
