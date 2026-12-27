# order_backlog (Priority 5)

**Business question:** How much revenue is in open or partially fulfilled orders, how old is it, and how much is expected to ship when?

**Consumers:** CFO, revenue planning, operations, treasury (cash timing).

## KPIs
| KPI | Formula |
|---|---|
| open_orders / partial_orders / fulfilled_orders | count by `o_orderstatus` O / P / F |
| backlog_net_revenue | sum(line net revenue) where `l_linestatus='O'` |
| backlog_lines, backlog_units | count / sum(l_quantity) for those lines |
| backlog_share | backlog net revenue / total net revenue |
| backlog_age_days | as_of_date - o_orderdate (as_of_date = parameter; default max(o_orderdate)) |
| backlog_by_age_bucket | 0-30, 31-90, 91-180, 181-365, >365 days |
| backlog_by_expected_ship_month | by `l_shipdate` of open lines |
| backlog_margin | backlog net revenue - supply cost |
| fulfillment_rate | fulfilled lines / total lines in the order cohort month |

## Grain
Snapshot (as_of_date) x order month x customer nation x segment x priority; line-level feed for drilldown.

## Dimensions
Order status, order priority, order month, customer nation/region, segment, supplier, shipmode.

## Edge cases
- Order status (O/F/P) is derived from line statuses; verify consistency: an `F` order must have all lines `F`; `P` mixed; `O` all `O`. Report breaks.
- There is only one snapshot (no history); trend of backlog is not possible.
- `l_linestatus='O'` lines have future ship dates relative to the generation cutoff; define as_of_date explicitly (do not use `current_date`, which is 2026).
- `o_shippriority` is always 0: do not use.
- Open orders carry old order dates (back to 1990s) in synthetic data: ageing buckets will look extreme; flag, don't "fix".

## Acceptance criteria
1. Order counts: F 729,413 / O 732,044 / P 38,543 (total 1,500,000).
2. Open line count (`l_linestatus='O'`) = 3,004,998; open net revenue = 109,189,591,897.47 (all open lines are flag N).
3. Status consistency check results published (count of orders violating the rule).
4. Age buckets sum to total backlog; as_of_date is stated in the output.
