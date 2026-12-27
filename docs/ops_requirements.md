# Operations data requirements (2 products)

> Status note: the ops products are OUTSIDE the original finance scope (added by another session). References below to `finance.duckdb` are historical; the products are now built in the versioned store (see [data_products_catalog.md](data_products_catalog.md) and [versioning_guide.md](versioning_guide.md)).

Owner: ops squad (requirements and acceptance: `operations-manager`; builder: `ops-data-engineer`). Sources: `tpch_sf1.duckdb` (raw) and the platform squad's `core_fact_order_line` in the versioned store (read via `dp.connect_release()`; built on as `up_core_fact_order_line`). Shared definitions (net revenue, open line, returned, order-date period basis) come from `data_products/requirements/README.md` and `docs/kpi_definitions.md`. Do not redefine them.

## Reuse check (no duplication)
| Existing | What it gives | Decision |
|---|---|---|
| `core.fact_order_line` | Already has `order_to_ship_days`, `ship_to_receipt_days`, `order_to_receipt_days`, `commit_vs_receipt_days`, `is_late_receipt`, `is_late_ship`, `ship_mode`, `order_priority`, supplier nation/region | REUSE as the only source for product 1. No new core columns. |
| `core.dim_partsupp` (`avail_qty`, unit cost) | Stock per part x supplier | REUSE as base for product 2. |
| `core.ref_parameters` | `max_order_date` 1998-08-02, `as_of_date` 1995-06-17, `slow_moving_days_threshold` 365, `demand_window_days` 365 | REUSE; no hard-coded dates. |
| `marts.order_backlog*` | Open revenue by age and priority (finance view) | NOT rebuilt. Open-order pipeline is excluded to stay at 2 products. |
| `marts.sales_margin_pnl` | Revenue/margin | Not touched; ops products carry units and counts, not margin. |

Not built (out of the 2-product cap): open-order pipeline by age (covered partly by `order_backlog`), return handling volumes (`is_returned` is available in core for a later product).

## Feasibility facts (queries run on finance.duckdb)
- 6,001,215 lines; none with null commit or receipt date; 0 lines with receipt before ship.
- `is_late_receipt` equals `receipt_date > commit_date` on every line (3,793,296 late = 63.2%). `is_late_ship` equals `ship_date > commit_date` (3,024,925 lines).
- Average order-to-ship 61.0 days, ship-to-receipt 15.5 days; `commit_vs_receipt_days` ranges -88 to 121.
- Late-receipt rate by ship mode is flat (63.16% to 63.33%) and supplier late rates range 54.8% to 71.6%. The data is synthetic and uniform: do not expect meaningful differences between modes.
- `dim_partsupp`: 800,000 rows, 10,000 suppliers, `avail_qty` 1 to 9,999, no zeros. 799,541 pairs have sales history; 459 never sold.
- Total quantity sold 153,078,795 units. 15,278 of 800,000 pairs have lifetime quantity above `avail_qty`. 7,631 pairs have open-line quantity above `avail_qty`.
- Limits: no warehouse, carrier, stock movement history, reorder point, lead time from supplier to us, or cost of delay exists. `avail_qty` is one current snapshot. Orders end 1998-08-02 (1998 partial); ship dates run to 1998-12-01 and receipts to 1998-12-31. Raw "open" status is set at 1995-06-17 (see the backlog caveats).

---

## Product 1: `ops.delivery_performance`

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

---

## Product 2: `ops.inventory_supply_coverage`

**Purpose / business questions**
- For each part x supplier, how many days of demand does current `avail_qty` cover?
- Which pairs are at stock risk (low coverage, or open demand above stock) and which are overstocked or slow-moving?
- How much inventory value sits in slow-moving or no-demand pairs, by supplier and brand?

**Grain:** one row per part_key x supplier_key (800,000 rows). A roll-up table `ops.inventory_supply_coverage_supplier` (materialised from a former view; one row per supplier, 10,000) gives risk counts and values per supplier.

**Columns**
| Column | Business definition |
|---|---|
| `part_key`, `supplier_key` | PK, from `core.dim_partsupp`. |
| `supplier_name`, `supplier_nation`, `supplier_region` | From `core.dim_supplier`. |
| `part_name`, `brand`, `mfgr`, `part_type` | From `core.dim_part`. |
| `avail_qty` | Current available quantity (single snapshot, no date). |
| `unit_cost` | `estimated_standard_unit_cost` (current supply cost). |
| `inventory_value` | `avail_qty * unit_cost`, currency units. |
| `demand_units_window` | Sum of `quantity` for this pair with `order_date` in (`max_order_date` - `demand_window_days`, `max_order_date`] using `core.ref_parameters` (365 days to 1998-08-02). |
| `avg_daily_demand` | `demand_units_window / demand_window_days`. |
| `days_of_cover` | `avail_qty / avg_daily_demand`; NULL when demand is 0. |
| `open_demand_units` | Sum of `quantity` where `is_open` for this pair. |
| `open_demand_coverage_ratio` | `avail_qty / open_demand_units`; NULL when none. |
| `last_order_date` | Latest `order_date` for the pair (NULL if never sold). |
| `days_since_last_order` | `max_order_date - last_order_date`. |
| `lifetime_units_sold` | Sum of `quantity`, all history. |
| `stock_risk_flag` | TRUE when `open_demand_units > avail_qty` OR `days_of_cover` < 30. The 30-day threshold is an operations choice, to be held in `ref_parameters` (see questions). |
| `is_no_demand` | TRUE when `demand_units_window = 0`. |
| `is_slow_moving` | TRUE when `days_since_last_order > slow_moving_days_threshold` (365) or never sold. |
| `is_overstock` | TRUE when `days_of_cover` > 730. |

**Source tables:** `core.dim_partsupp`, `core.dim_supplier`, `core.dim_part`, `core.fact_order_line` (demand, open demand, last order date). Raw tables are not needed.

**Filters and rules**
- Keep all 800,000 pairs, including the 459 never sold (no demand, `is_slow_moving` TRUE, NULL cover).
- Demand is attributed to the exact (part_key, supplier_key) on the line.
- `open_demand_units` uses `is_open` as defined (`l_linestatus = 'O'`), a finance-shared definition; note the as-of oddity from the backlog docs.
- The demand window ends at `max_order_date`, not the current date. Value columns are estimates: current cost applied to a current snapshot.
- Ratios are not summed; supplier roll-up recomputes ratios from summed numerators and denominators.

**Quality checks**
- 800,000 rows, unique (part_key, supplier_key); `sum(avail_qty)` equals the raw `sum(ps_availqty)`; `sum(inventory_value)` equals raw `sum(ps_availqty*ps_supplycost)` (about 2.00tn per the finance README).
- `sum(lifetime_units_sold)` = 153,078,795; 459 pairs with NULL `last_order_date`.
- `sum(open_demand_units)` equals `sum(quantity)` of open lines in core.
- `days_of_cover >= 0`, no division-by-zero; `stock_risk_flag` count where `open_demand_units > avail_qty` is 7,631 (matches the feasibility check; flag count overall will be higher once the cover rule applies).
- Supplier roll-up has 10,000 rows and its `inventory_value` sums to the pair-level total.

**Refresh:** rebuild after core rebuild. `avail_qty` is a snapshot, so if a live feed existed daily would be needed; for this dataset on-demand. Parameters are read from `core.ref_parameters`.

**Caveats for consumers:** no stock movement history, reorder points, warehouse location or supplier lead time, so "days of cover" is a demand-based proxy, not a replenishment plan. Inventory value of 2.00tn dwarfs revenue (synthetic). `avail_qty` belongs to the supplier, not necessarily to us.

---

## Priority
1. `ops.delivery_performance` (plus supplier scorecard): core data already has all measures, highest value, low build effort.
2. `ops.inventory_supply_coverage`: the only product that uses `ps_availqty`; moderate effort (aggregation of demand per pair).

## Open questions for the data-engineer / owners
1. Add `stock_risk_cover_days_threshold` (30) and `overstock_cover_days_threshold` (730) to `core.ref_parameters`, or hold them in the mart? Preference: `ref_parameters`.
2. Confirm schema name `ops` is acceptable alongside `marts` (otherwise use `marts.ops_*`).
3. Report the distribution of lines per supplier so the `low_volume` cut-off (100) can be confirmed.
4. Confirm `is_open` semantics are acceptable for open demand despite the 1995-06-17 status cutoff (94.9% of open lines belong to later orders).
