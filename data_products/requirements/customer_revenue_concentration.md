# customer_revenue_concentration (Priority 3)

**Business question:** How concentrated is revenue across customers, nations and segments, and which customers carry balance/credit risk?

**Consumers:** CFO, credit/treasury, sales leadership, risk.

## KPIs
| KPI | Formula |
|---|---|
| customer_net_revenue | sum line net revenue per `c_custkey` |
| revenue_share | customer revenue / total |
| top_n_share (N=10, 100, 1000), top_decile_share | cumulative share of revenue by ranked customers |
| hhi_by_nation / segment | sum(share^2) |
| customer_count_active | count(distinct customers with orders in period) |
| avg_order_value | net revenue / orders |
| orders_per_customer | orders / active customers |
| c_acctbal, negative_balance_flag | `c_acctbal < 0` |
| negative_balance_exposure | sum(abs(c_acctbal)) where c_acctbal<0 |
| open_order_value_by_customer | net revenue on lines with `l_linestatus='O'` |
| exposure_proxy | negative_balance_exposure + open_order_value (labelled PROXY) |
| customer_margin_pct | per-customer margin / net revenue |

## Grain
One row per customer per year (customer-year), plus rollups by nation, region, segment x year.

## Dimensions
Customer, nation, region, `c_mktsegment`, order year, `o_orderpriority`, balance band.

## Edge cases
- 99,996 of 150,000 customers have orders; the remaining ~50k have zero revenue (keep them in the customer dimension; revenue = 0; flag "never ordered").
- 13,692 customers have negative `c_acctbal`; `c_acctbal` is a current snapshot, not time-variant: do not join it to historical periods as if point-in-time.
- **True accounts receivable is not computable** (no invoices/payments). Anything labelled "exposure" must say proxy.
- Concentration in synthetic data will be flat; report honestly rather than concluding diversification is strong.
- Ties in ranking: break by `c_custkey`.

## Acceptance criteria
1. Sum of customer revenue equals total net revenue from `sales_margin_pnl`.
2. Customer count = 150,000 in dimension; 99,996 with orders.
3. Shares sum to 1 (+/-1e-9); top-N share is monotonic non-decreasing in N.
4. Negative-balance count = 13,692.
5. Proxy fields are labelled in column names/docs.
