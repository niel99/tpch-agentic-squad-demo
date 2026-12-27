-- Versioned build (core_fact_order_line). Own objects use their own schema in the build file (default catalog);
-- upstream products are attached read-only as up_<product>; raw as raw. Views are materialised as tables.
CREATE OR REPLACE TABLE core.ref_parameters AS
SELECT DATE '1995-06-17' AS as_of_date,            -- shipped/open/returned cutoff (data-implied "current date")
       DATE '1998-08-02' AS max_order_date,        -- last order date in data
       1998 AS partial_order_year,
       DATE '1998-08-01' AS partial_order_month,
       365 AS slow_moving_days_threshold,
       365 AS demand_window_days,
       30 AS stock_risk_cover_days_threshold,      -- ops: days_of_cover below this = stock risk
       730 AS overstock_cover_days_threshold;      -- ops: days_of_cover above this = overstock

CREATE OR REPLACE TABLE core.dim_customer AS
SELECT c.customer_key, c.customer_name, c.market_segment, c.customer_acctbal,
       (c.customer_acctbal < 0) AS is_negative_balance,
       CASE WHEN c.customer_acctbal < 0 THEN 'negative' WHEN c.customer_acctbal < 2500 THEN '0-2499'
            WHEN c.customer_acctbal < 5000 THEN '2500-4999' WHEN c.customer_acctbal < 7500 THEN '5000-7499' ELSE '7500+' END AS balance_band,
       n.nation_key AS customer_nation_key, n.nation_name AS customer_nation, r.region_key AS customer_region_key,
       r.region_name AS customer_region,
       NOT EXISTS (SELECT 1 FROM up_stg_tpch.staging.stg_orders o WHERE o.customer_key = c.customer_key) AS is_never_ordered
FROM up_stg_tpch.staging.stg_customer c
JOIN up_stg_tpch.staging.stg_nation n USING (nation_key)
JOIN up_stg_tpch.staging.stg_region r ON r.region_key = n.region_key;

CREATE OR REPLACE TABLE core.dim_supplier AS
SELECT s.supplier_key, s.supplier_name, s.supplier_acctbal, n.nation_key AS supplier_nation_key,
       n.nation_name AS supplier_nation, r.region_key AS supplier_region_key, r.region_name AS supplier_region
FROM up_stg_tpch.staging.stg_supplier s
JOIN up_stg_tpch.staging.stg_nation n USING (nation_key)
JOIN up_stg_tpch.staging.stg_region r ON r.region_key = n.region_key;

CREATE OR REPLACE TABLE core.dim_part AS
SELECT part_key, part_name, mfgr, brand, part_type, part_size, container, retail_price FROM up_stg_tpch.staging.stg_part;

-- Grain: one row per (part_key, supplier_key). Cost is CURRENT estimated standard cost (no history).
CREATE OR REPLACE TABLE core.dim_partsupp AS
SELECT ps.part_key, ps.supplier_key, ps.avail_qty, ps.supply_cost_unit AS estimated_standard_unit_cost
FROM up_stg_tpch.staging.stg_partsupp ps;
