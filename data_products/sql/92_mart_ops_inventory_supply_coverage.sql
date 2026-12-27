-- Versioned build (92_mart_ops_inventory_supply_coverage). Own objects use their own schema in the build file (default catalog);
-- upstream products are attached read-only as up_<product>; raw as raw. Views are materialised as tables.
-- Ops product 2. Grain: part_key x supplier_key (800,000). Sources: up_core_fact_order_line.core.dim_partsupp/dim_supplier/dim_part/fact_order_line/ref_parameters.

CREATE OR REPLACE TABLE ops.inventory_supply_coverage AS
WITH p AS (SELECT * FROM up_core_fact_order_line.core.ref_parameters),
dem AS (
  SELECT f.part_key, f.supplier_key,
         sum(f.quantity) AS lifetime_units_sold,
         coalesce(sum(f.quantity) FILTER (WHERE f.order_date > p.max_order_date - p.demand_window_days
                                           AND f.order_date <= p.max_order_date), 0) AS demand_units_window,
         coalesce(sum(f.quantity) FILTER (WHERE f.is_open), 0) AS open_demand_units,
         max(f.order_date) AS last_order_date
  FROM up_core_fact_order_line.core.fact_order_line f CROSS JOIN p GROUP BY f.part_key, f.supplier_key),
base AS (
  SELECT ps.part_key, ps.supplier_key, s.supplier_name, s.supplier_nation, s.supplier_region,
         pt.part_name, pt.brand, pt.mfgr, pt.part_type,
         ps.avail_qty, ps.estimated_standard_unit_cost AS unit_cost,
         ps.avail_qty * ps.estimated_standard_unit_cost AS inventory_value,
         coalesce(d.demand_units_window, 0) AS demand_units_window,
         coalesce(d.demand_units_window, 0) / p.demand_window_days AS avg_daily_demand,
         ps.avail_qty / nullif(coalesce(d.demand_units_window, 0) / p.demand_window_days, 0) AS days_of_cover,
         coalesce(d.open_demand_units, 0) AS open_demand_units,
         ps.avail_qty / nullif(d.open_demand_units, 0) AS open_demand_coverage_ratio,
         d.last_order_date,
         date_diff('day', d.last_order_date, p.max_order_date) AS days_since_last_order,
         coalesce(d.lifetime_units_sold, 0) AS lifetime_units_sold,
         p.slow_moving_days_threshold, p.stock_risk_cover_days_threshold, p.overstock_cover_days_threshold
  FROM up_core_fact_order_line.core.dim_partsupp ps
  JOIN up_core_fact_order_line.core.dim_supplier s USING (supplier_key)
  JOIN up_core_fact_order_line.core.dim_part pt USING (part_key)
  LEFT JOIN dem d USING (part_key, supplier_key)
  CROSS JOIN p)
SELECT part_key, supplier_key, supplier_name, supplier_nation, supplier_region,
       part_name, brand, mfgr, part_type, avail_qty, unit_cost, inventory_value,
       demand_units_window, avg_daily_demand, days_of_cover, open_demand_units, open_demand_coverage_ratio,
       last_order_date, days_since_last_order, lifetime_units_sold,
       (open_demand_units > avail_qty OR coalesce(days_of_cover < stock_risk_cover_days_threshold, FALSE)) AS stock_risk_flag,
       (demand_units_window = 0) AS is_no_demand,
       (last_order_date IS NULL OR days_since_last_order > slow_moving_days_threshold) AS is_slow_moving,
       coalesce(days_of_cover > overstock_cover_days_threshold, FALSE) AS is_overstock,
       -- added in 1.1.0: 0-1 percent_rank of days_of_cover among pairs with non-NULL cover (higher = more cover); NULL when days_of_cover is NULL
       CASE WHEN days_of_cover IS NOT NULL
            THEN percent_rank() OVER (PARTITION BY (days_of_cover IS NULL) ORDER BY days_of_cover) END AS days_of_cover_pctile
FROM base;

CREATE OR REPLACE TABLE ops.inventory_supply_coverage_supplier AS
SELECT supplier_key, any_value(supplier_name) AS supplier_name, any_value(supplier_nation) AS supplier_nation,
       any_value(supplier_region) AS supplier_region,
       count(*) AS pair_count,
       sum(avail_qty) AS avail_qty,
       sum(inventory_value) AS inventory_value,
       sum(demand_units_window) AS demand_units_window,
       sum(open_demand_units) AS open_demand_units,
       count(*) FILTER (WHERE stock_risk_flag) AS stock_risk_pairs,
       sum(inventory_value) FILTER (WHERE stock_risk_flag) AS stock_risk_inventory_value,
       count(*) FILTER (WHERE is_no_demand) AS no_demand_pairs,
       sum(inventory_value) FILTER (WHERE is_no_demand) AS no_demand_inventory_value,
       count(*) FILTER (WHERE is_slow_moving) AS slow_moving_pairs,
       sum(inventory_value) FILTER (WHERE is_slow_moving) AS slow_moving_inventory_value,
       count(*) FILTER (WHERE is_overstock) AS overstock_pairs,
       sum(inventory_value) FILTER (WHERE is_overstock) AS overstock_inventory_value,
       sum(avail_qty)::DOUBLE / nullif(sum(demand_units_window) / (SELECT any_value(demand_window_days) FROM up_core_fact_order_line.core.ref_parameters), 0) AS days_of_cover,   -- ratio of sums
       count(*) FILTER (WHERE stock_risk_flag)::DOUBLE / count(*) AS stock_risk_pair_share
FROM ops.inventory_supply_coverage GROUP BY supplier_key;
