-- Versioned build (40_mart_sales_margin_pnl). Own objects use their own schema in the build file (default catalog);
-- upstream products are attached read-only as up_<product>; raw as raw. Views are materialised as tables.
-- Product 1. Grain: order_month x customer_nation x supplier_nation x market_segment x brand x return_flag.
-- Date basis: o_orderdate. Ratios computed after aggregation.
CREATE OR REPLACE TABLE marts.sales_margin_pnl AS
SELECT order_month, order_quarter, order_year,
       any_value(is_partial_year) AS is_partial_year, any_value(is_partial_month) AS is_partial_month,
       customer_nation, customer_region, supplier_nation, supplier_region, market_segment, brand, return_flag,
       count(*) AS line_count, count(DISTINCT order_key) AS order_count_non_additive, sum(quantity) AS units,
       sum(gross_revenue) AS gross_revenue, sum(discount_amount) AS discount_amount, sum(net_revenue) AS net_revenue,
       sum(tax_amount) AS tax_amount_passthrough, sum(estimated_supply_cost) AS estimated_supply_cost,
       sum(gross_margin) AS gross_margin,
       sum(gross_margin) / nullif(sum(net_revenue), 0) AS gross_margin_pct,
       sum(discount_amount) / nullif(sum(gross_revenue), 0) AS avg_discount_pct,
       sum(net_revenue) FILTER (WHERE return_flag <> 'R') AS net_revenue_after_returns,
       count(*) FILTER (WHERE is_negative_margin) AS negative_margin_line_count
FROM up_core_fact_order_line.core.fact_order_line
GROUP BY order_month, order_quarter, order_year, customer_nation, customer_region, supplier_nation, supplier_region,
         market_segment, brand, return_flag;
-- NOTE: order_count_non_additive is distinct per row; summing it across rows overcounts (~4x). An order spans several rows.
-- Full precision is kept in all marts; round only at presentation.
-- Use marts.sales_margin_pnl_month for order counts.

-- Month-level rollup straight from the fact (orders counted correctly) with growth.
-- order_count here is distinct orders per month. YoY is NULL for partial periods.
CREATE OR REPLACE TABLE marts.sales_margin_pnl_month AS
WITH m AS (
  SELECT order_month, any_value(order_year) AS order_year, any_value(is_partial_year) AS is_partial_year,
         any_value(is_partial_month) AS is_partial_month,
         count(*) AS line_count, count(DISTINCT order_key) AS order_count, sum(quantity) AS units,
         sum(gross_revenue) AS gross_revenue, sum(discount_amount) AS discount_amount, sum(net_revenue) AS net_revenue,
         sum(estimated_supply_cost) AS estimated_supply_cost, sum(gross_margin) AS gross_margin,
         sum(net_revenue) FILTER (WHERE return_flag <> 'R') AS net_revenue_after_returns
  FROM up_core_fact_order_line.core.fact_order_line GROUP BY order_month)
SELECT m.*, m.gross_margin / nullif(m.net_revenue, 0) AS gross_margin_pct,
       CASE WHEN m.is_partial_month THEN NULL
            ELSE m.net_revenue / nullif(p.net_revenue, 0) - 1 END AS yoy_net_revenue_growth,
       CASE WHEN m.is_partial_month THEN NULL ELSE m.net_revenue / nullif(lag(m.net_revenue) OVER (ORDER BY m.order_month), 0) - 1 END AS mom_net_revenue_growth
FROM m LEFT JOIN m p ON p.order_month = m.order_month - INTERVAL 1 YEAR;

CREATE OR REPLACE TABLE marts.sales_margin_pnl_year AS
SELECT order_year, any_value(is_partial_year) AS is_partial_year, count(DISTINCT order_key) AS order_count,
       count(*) AS line_count, sum(quantity) AS units, sum(gross_revenue) AS gross_revenue,
       sum(discount_amount) AS discount_amount, sum(net_revenue) AS net_revenue, sum(tax_amount) AS tax_amount_passthrough,
       sum(estimated_supply_cost) AS estimated_supply_cost, sum(gross_margin) AS gross_margin,
       sum(gross_margin) / nullif(sum(net_revenue), 0) AS gross_margin_pct
FROM up_core_fact_order_line.core.fact_order_line GROUP BY order_year;
