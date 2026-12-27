# sales_margin_pnl (Priority 1)

**Business question:** How much did we sell, what did it cost, and what is our gross margin, by period and by region/nation/segment/brand/supplier?

**Consumers:** CFO, FP&A, commercial leadership, other finance products (reconciliation anchor).

## KPIs
| KPI | Formula |
|---|---|
| gross_revenue | sum(l_extendedprice) |
| discount_amount | sum(l_extendedprice * l_discount) |
| net_revenue | sum(l_extendedprice*(1-l_discount)) |
| tax_amount | sum(l_extendedprice*(1-l_discount)*l_tax) |
| supply_cost | sum(l_quantity * ps_supplycost) |
| gross_margin | net_revenue - supply_cost |
| gross_margin_pct | gross_margin / net_revenue |
| avg_discount_pct | discount_amount / gross_revenue |
| net_revenue_after_returns | net_revenue where l_returnflag <> 'R' |
| order_count, line_count, units | count(distinct o_orderkey), count(*), sum(l_quantity) |
| yoy_net_revenue_growth | net_revenue / same period prior year - 1 |
| mom/qoq growth | likewise vs prior month/quarter |

## Grain
Month x customer nation x supplier nation x market segment x part brand x return flag (aggregate mart); month as `date_trunc('month', o_orderdate)`. Derive quarter/year via a date dimension. A line-level fact (one row per `l_orderkey, l_linenumber`) with `net_revenue`, `supply_cost`, `margin` must underlie it.

## Dimensions
Order month/quarter/year; customer nation & region (via `c_nationkey`); supplier nation & region (via `s_nationkey`); `c_mktsegment`; `p_brand`, `p_mfgr`, `p_type`; `o_orderpriority`; `l_shipmode`; `l_returnflag`.

## Edge cases
- Customer region vs supplier region are different attributions; both must be named explicitly, never just "region".
- 1998 is partial (orders end 1998-08-02): flag incomplete periods; YoY only on comparable periods.
- Negative-margin lines (~20k) must be kept, not filtered.
- Never compute margin using `p_retailprice` as cost; cost is `ps_supplycost`.
- Do not use `o_totalprice` (does not reconcile).
- Join to partsupp must be on both keys (fan-out risk if only partkey is used: 4x inflation).
- Ratios are computed after aggregation, never averaged across rows.

## Acceptance criteria
1. Total net_revenue = 218,102,223,885.00 (+/-0.01 rounding) and gross_margin = 141,514,833,574.07 over all data; margin% about 64.9%.
2. Sum over any dimension split equals the grand total (no fan-out, no dropped rows); lineitem row count 6,001,215.
3. net_revenue = gross_revenue - discount_amount holds for every row.
4. Quarter and year totals equal the sum of their months.
5. Every metric documents its date basis; partial period flagged.
