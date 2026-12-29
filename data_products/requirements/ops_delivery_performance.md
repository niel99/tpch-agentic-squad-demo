# ops.delivery_performance (ops requirement)

> Shared notes, feasibility facts and open questions for both ops products: [ops_README.md](ops_README.md).

**Purpose / business questions**
- What share of lines are received after the commit date (late), and how long do order-to-ship and ship-to-receipt take?
- Which ship modes, order priorities and supplier nations or regions perform worst, and is the trend improving by month?
- Which suppliers have the worst delivery record (supplier scorecard)?

**Objects and grain**
1. `ops.delivery_performance`: order_month x order_priority x ship_mode x supplier_nation (with supplier_region). 80 order months (1992-01 to 1998-08) x 5 x 7 x 25 = 70,000 cells at most; 69,996 are populated.
2. `ops.supplier_delivery_scorecard`: one row per supplier (10,000), lifetime. Supplier-level numbers need their own grain because rates cannot be summed or averaged from the mart.

**Columns (object 1)**
| Column | Business definition |
|---|---|
| `order_month`, `order_year`, `is_partial_month`, `is_partial_year` | Order-date basis, from core (period basis stated in the table description). |
| `order_priority`, `ship_mode`, `supplier_nation`, `supplier_region` | Dimensions, from core. |
| `line_count` | Count of lines. |
| `units` | `sum(quantity)`. |
| `late_receipt_lines` | Lines with `receipt_date > commit_date` (`is_late_receipt`). |
| `late_ship_lines` | Lines with `ship_date > commit_date` (`is_late_ship`). |
| `sum_order_to_ship_days`, `sum_ship_to_receipt_days`, `sum_order_to_receipt_days` | Additive sums so averages can be recomputed at any roll-up. |
| `sum_days_late_when_late` and `max_days_late` | Sum and max of `commit_vs_receipt_days` where late. |
| `on_time_rate` | `1 - late_receipt_lines / line_count`, null-safe, ratio computed after aggregation. Pre-computed convenience column only. |
| `avg_order_to_ship_days`, `avg_ship_to_receipt_days` | Sum divided by `line_count`. |

Object 2 columns: `supplier_key`, `supplier_name`, `supplier_nation`, `supplier_region`, `line_count`, `units`, `late_receipt_lines`, `on_time_rate`, `avg_ship_to_receipt_days`, `avg_days_late_when_late`, `on_time_rank` (1 = best, ties share rank), `on_time_rate_vs_overall_pts` (supplier minus overall rate, in points).

**Source tables:** `core.fact_order_line` only (supplier name from `core.dim_supplier`).

**Filters and rules**
- Include all lines, open and closed, returned and not. Do not exclude any line; report `is_returned` handling as out of scope.
- "Late" is defined on the receipt date vs the commit date. Ship lateness is a secondary measure and must be labelled as such.
- Lines with receipt dates beyond 1998-08-02 are included; state that receipt dates extend to 1998-12-31 and there is no as-of cutoff for them. Do not call them "not yet received".
- Rates are always ratios of summed counts. Do not average rates.
- Supplier scorecard: flag `low_volume` where `line_count` < 100 and exclude from ranking. (Operations decision; adjust after the data-engineer reports the volume distribution. Average is about 600 lines per supplier.)

**Quality checks**
- `sum(line_count)` = 6,001,215 = `count(*)` of `core.fact_order_line`; same for `units` (153,078,795) and `late_receipt_lines` (3,793,296).
- Object 2 totals equal object 1 totals; 10,000 supplier rows.
- `late_receipt_lines <= line_count`; `0 <= on_time_rate <= 1`; no nulls in dimensions.
- `on_time_rate` recomputed from raw lineitem (`l_receiptdate > l_commitdate`) matches to 6 decimals at overall level.
- No grain duplicates on the declared key.

**Refresh:** rebuild after any `core.fact_order_line` rebuild (static dataset, so on-demand, daily if it ever goes live). Full rebuild is acceptable.

**Caveats for consumers:** synthetic data; 63% late and 61-day order-to-ship are not real signals; all ship modes look identical; 1998 is partial; the only "commit" is the line commit date, no promised-delivery SLA exists.
