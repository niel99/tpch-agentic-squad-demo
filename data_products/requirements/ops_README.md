# Operations data requirements (2 products)

> Status note: the ops products are OUTSIDE the original finance scope (added by another session). References below to `finance.duckdb` are historical; the products are now built in the versioned store (see [data_products_catalog.md](../../docs/data_products_catalog.md) and [versioning_guide.md](../../docs/versioning_guide.md)).

Owner: ops squad (requirements and acceptance: `operations-manager`; builder: `ops-data-engineer`). Sources: `tpch_sf1.duckdb` (raw) and the platform squad's `core_fact_order_line` in the versioned store (read via `dp.connect_release()`; built on as `up_core_fact_order_line`). Shared definitions (net revenue, open line, returned, order-date period basis) come from `data_products/requirements/README.md` and `docs/kpi_definitions.md`. Do not redefine them.

Specs: [ops_delivery_performance](ops_delivery_performance.md) and [ops_inventory_supply_coverage](ops_inventory_supply_coverage.md).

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

## Priority
1. `ops.delivery_performance` (plus supplier scorecard): core data already has all measures, highest value, low build effort.
2. `ops.inventory_supply_coverage`: the only product that uses `ps_availqty`; moderate effort (aggregation of demand per pair).

## Open questions for the data-engineer / owners
1. Add `stock_risk_cover_days_threshold` (30) and `overstock_cover_days_threshold` (730) to `core.ref_parameters`, or hold them in the mart? Preference: `ref_parameters`.
2. Confirm schema name `ops` is acceptable alongside `marts` (otherwise use `marts.ops_*`).
3. Report the distribution of lines per supplier so the `low_volume` cut-off (100) can be confirmed.
4. Confirm `is_open` semantics are acceptable for open demand despite the 1995-06-17 status cutoff (94.9% of open lines belong to later orders).
