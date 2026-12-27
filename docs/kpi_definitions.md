# KPI definitions and assumptions

Implemented in `data_products/sql/30_core_fact_order_line.sql` and the mart SQL files; the definitions below describe the versioned products at v1.0.0 (a definition change is a new MAJOR version, see [versioning_guide.md](versioning_guide.md)). Per-line formulas are computed once in `core.fact_order_line`; marts only aggregate. Numbers quoted were reproduced from raw tables (validation.md).

## Line-level measures (raw column in brackets)
| KPI | Formula | Total (all data) |
|---|---|---|
| Gross revenue | `l_extendedprice` | 229,577,310,901.20 |
| Discount amount | `l_extendedprice * l_discount` | 11,475,087,016.20 |
| **Net revenue** (headline "revenue") | `l_extendedprice * (1 - l_discount)` = gross - discount | 218,102,223,885.00 |
| Tax (pass-through) | `net revenue * l_tax` | 8,727,133,943.87 |
| Gross incl. tax | `net revenue * (1 + l_tax)` | shown separately only |
| **Estimated standard cost** (supply cost) | `l_quantity * ps_supplycost`, joined on BOTH `l_partkey` and `l_suppkey` | 76,587,390,310.93 |
| **Gross margin** | net revenue - estimated standard cost | 141,514,833,574.07 |
| Gross margin % | gross margin / net revenue, computed after aggregation, NULL-safe | 64.885% |
| Average discount % | discount amount / gross revenue | 4.998% |
| Net revenue after returns | net revenue where `l_returnflag <> 'R'` | 164,360,931,200.40 |
| Negative-margin line | net revenue < estimated cost | 20,201 lines, kept |

## Assumptions
1. **Net revenue excludes tax.** Tax is a liability collected for the government, not revenue; it is shown only as `tax_amount_passthrough`. `o_totalprice` is a tax-inclusive order total (it equals sum of ext*(1-disc)*(1+tax) within 0.11 per order) and is not used for revenue.
2. **Estimated standard cost.** `ps_supplycost` is the only cost available and is a current value; it is applied to every historical line. No cost history, freight, overhead or inventory costing exists, so "gross margin" is margin over estimated supply cost, not accounting gross profit. The 64.9% margin is a synthetic-data artifact (average unit cost about 500 vs average unit price about 1,500), not a performance signal.
3. **Order-date basis.** Every period (month, quarter, year) uses `o_orderdate`. Revenue is therefore booked when ordered, not when shipped or received. Ship-date views exist only for backlog (expected ship month).
4. **Returns.** Flag R lines (24.6% of net revenue) remain in net revenue; the deduction view is a separate column.
5. **As-of date 1995-06-17** (`core.ref_parameters.as_of_date`). Verified: the data's open/closed line status flips exactly at this date (open lines ship after it; closed lines ship on or before it; latest closed ship date = 1995-06-17). It is data-implied, not a real reporting date; `current_date` (2026) is never used.
6. **Partial periods.** Orders end 1998-08-02: 1998 is a partial year (7 months plus 2 days) and 1998-08 a partial month (1,199 orders vs about 19,000). Both are flagged (`is_partial_year`, `is_partial_month`). YoY/MoM are NULL for partial months; do not compare 1998 year totals with full years.
7. **Currency** unspecified. No FX.

## Growth
- YoY = month net revenue / same month prior year - 1. MoM = vs previous month. Both in `marts.sales_margin_pnl_month`. Full-month ranges: YoY -3.4% to +3.2%, MoM -12.3% to +13.3%. MoM is affected by month length (28 to 31 days; not day-normalised), so part of the MoM swing is a calendar effect (for example February vs January); read trend from YoY.

## Counting rules
- `order_count_non_additive` (main P&L mart), `backlog_orders_non_additive` and `customer_count_active` are distinct counts within the row's grain. Never sum them across rows or dimensions (summing `order_count_non_additive` in the main P&L mart gives 5,986,852 vs the true 1,500,000). Use `order_count` in `sales_margin_pnl_month` / `_year` (tables), or `order_status_summary`.
- `line_count`, `units` and all money columns are additive.

## Rounding policy
All marts store full precision (money DECIMAL, ratios DOUBLE). Round only for presentation (for example bn to 2 decimals, percentages to 1-3 decimals). Never round before summing, dividing or comparing; ratios are computed after aggregation.

## Customer KPIs
| KPI | Formula |
|---|---|
| customer net revenue | sum of line net revenue by `c_custkey` (lifetime, or per order year) |
| revenue share | customer revenue / total revenue |
| top-N share | cumulative share of customers ranked by revenue, ties by `c_custkey` |
| top decile of ordering customers | top 10% (10,000) of the 99,996 customers with orders: 18.376% (`top_decile_of_ordering_customers`; the usual meaning) |
| top decile of all 150k customers | decile 1 across ALL 150,000 customers incl. 50,004 with zero revenue: 26.169% (`top_decile_of_all_150k_customers`; inflated, not comparable) |
| HHI | sum of squared shares (by customer, or by nation/region/segment per year) |
| negative_balance_exposure | abs(`c_acctbal`) where `c_acctbal < 0` (current snapshot) |
| open_order_net_revenue | net revenue on lines with `l_linestatus = 'O'` |
| **open_order_exposure_proxy_not_ar** | negative_balance_exposure + open_order_net_revenue. PROXY, not receivables; 99.99% open orders |

Summary table `customer_concentration_summary`: `value_ratio` (shares, HHI), `value_amount` (money), `value_count` (counts); one populated per row.

## Backlog KPIs
| KPI | Formula |
|---|---|
| open line | `l_linestatus = 'O'` (equals ship_date > as-of 1995-06-17) |
| backlog net revenue / units / lines | net revenue, quantity, count over open lines |
| backlog margin | backlog net revenue - estimated cost |
| backlog_scope | `pre_cutoff` if order date <= 1995-06-17 (5.51bn, genuine); `post_cutoff_artifact` otherwise (103.68bn, generator artifact) |
| age_days_vs_as_of | as_of_date (1995-06-17) - order date; line-weighted average in `order_backlog`, plus `_min` / `_max`. Pre-cutoff 0 to 120 days (avg 39.95); post-cutoff negative |
| age_bucket | pre_cutoff: 0-30, 31-90, 91-180 (181-365 and >365 defined but empty); post-cutoff lines: `post_cutoff` |
| `total_backlog_share` | ALL open net revenue / total net revenue = 50.06%. INFLATED ARTIFACT (94.95% of the open value is `post_cutoff_artifact`); not a KPI |
| `pre_cutoff_backlog_share` | pre-cutoff open net revenue / total net revenue = 5,511,383,449.63 / 218,102,223,885.00 = 2.527% (0.025269726). Column of `order_status_summary`, a table-level constant repeated on each of the 3 status rows: never sum it |
| fulfilment rate (`order_fulfillment_by_cohort`) | closed lines / lines per order month x scope. 1.0 only for order months up to 1995-01, 0.0 on all `post_cutoff_artifact` rows, mixed for pre-cutoff 1995-02 to 1995-06 (scope follows order date, closure follows ship date). Not a KPI |
| order status O / F / P | as in `o_orderstatus`; verified consistent with its lines (0 violations) |

Warning for readers: only `pre_cutoff` is a plausible backlog. `post_cutoff_artifact` exists because order creation continues to 1998-08-02 while line status was fixed at 1995-06-17. Quote the 5.51bn / 103.68bn split with every headline.

## Ops KPIs (OUTSIDE the original finance scope; ops products added by another session)
| KPI | Formula | Verified |
|---|---|---|
| late receipt | `l_receiptdate > l_commitdate` (primary lateness measure); late ship = `l_shipdate > l_commitdate` (secondary) | 3,793,296 / 3,024,925 of 6,001,215 lines |
| on-time rate | 1 - late receipt lines / lines, computed after summing | 36.79% overall |
| days of cover | `avail_qty` / (units ordered in the 365 days to 1998-08-02 / 365); NULL if no window demand | 0 mismatches vs recompute |
| stock risk | open demand units > `avail_qty` OR days of cover < 30 | 7,631 pairs |
| overstock | days of cover > 730 | 538,603 pairs (67.33% of the 800,000 pairs; 1,360.65bn = 67.91% of the 2,003.61bn inventory value) |
| inventory value | `ps_availqty * ps_supplycost` (current snapshot, estimate) | 2,003,609,409,006.92 |
Never sum or average ratios (on-time rate, days of cover); recompute from summed numerators and denominators.
