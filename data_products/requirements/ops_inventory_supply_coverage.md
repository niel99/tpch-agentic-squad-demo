# ops.inventory_supply_coverage (ops requirement)

> Shared notes, feasibility facts and open questions for both ops products: [ops_README.md](ops_README.md).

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
