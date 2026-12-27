-- Versioned build (60_mart_customer_revenue_concentration). Own objects use their own schema in the build file (default catalog);
-- upstream products are attached read-only as up_<product>; raw as raw. Views are materialised as tables.
-- Product 3.
-- A) customer_revenue_year: customer x order_year (only years with orders). Shares are of the year total.
CREATE OR REPLACE TABLE marts.customer_revenue_year AS
WITH a AS (
  SELECT customer_key, order_year, any_value(is_partial_year) AS is_partial_year,
         count(DISTINCT order_key) AS order_count, count(*) AS line_count,
         sum(net_revenue) AS net_revenue, sum(gross_margin) AS gross_margin,
         sum(net_revenue) FILTER (WHERE line_status='O') AS open_order_net_revenue
  FROM up_core_fact_order_line.core.fact_order_line GROUP BY customer_key, order_year)
SELECT a.*, c.customer_nation, c.customer_region, c.market_segment,
       a.net_revenue / sum(a.net_revenue) OVER (PARTITION BY a.order_year) AS revenue_share_of_year,
       a.gross_margin / nullif(a.net_revenue,0) AS customer_margin_pct,
       a.net_revenue / a.order_count AS avg_order_value
FROM a JOIN up_core_fact_order_line.core.dim_customer c USING (customer_key);

-- B) customer_revenue_total: ALL 150,000 customers, lifetime (all years; 1998 partial). Ties ranked by customer_key.
-- Balance fields are CURRENT snapshots; open_order_exposure_proxy_not_ar is a PROXY that is ~99.99% open order value (not receivables).
CREATE OR REPLACE TABLE marts.customer_revenue_total AS
WITH t AS (
  SELECT customer_key, count(DISTINCT order_key) AS order_count, count(*) AS line_count,
         sum(net_revenue) AS net_revenue, sum(gross_margin) AS gross_margin,
         sum(net_revenue) FILTER (WHERE line_status='O') AS open_order_net_revenue
  FROM up_core_fact_order_line.core.fact_order_line GROUP BY customer_key),
j AS (
  SELECT c.customer_key, c.customer_name, c.customer_nation, c.customer_region, c.market_segment, c.customer_acctbal,
         c.is_negative_balance, c.balance_band, c.is_never_ordered,
         coalesce(t.order_count,0) AS order_count, coalesce(t.line_count,0) AS line_count,
         coalesce(t.net_revenue,0)::DECIMAL(20,4) AS net_revenue, coalesce(t.gross_margin,0)::DECIMAL(20,4) AS gross_margin,
         coalesce(t.open_order_net_revenue,0)::DECIMAL(20,4) AS open_order_net_revenue
  FROM up_core_fact_order_line.core.dim_customer c LEFT JOIN t USING (customer_key)),
r AS (
  SELECT j.*, row_number() OVER (ORDER BY net_revenue DESC, customer_key) AS revenue_rank,
         ntile(10) OVER (ORDER BY net_revenue DESC, customer_key) AS revenue_decile
  FROM j)
SELECT r.*, net_revenue / sum(net_revenue) OVER () AS revenue_share,
       sum(net_revenue) OVER (ORDER BY revenue_rank) / sum(net_revenue) OVER () AS cumulative_revenue_share,
       gross_margin / nullif(net_revenue,0) AS customer_margin_pct,
       net_revenue / nullif(order_count,0) AS avg_order_value,
       CASE WHEN is_negative_balance THEN abs(customer_acctbal) ELSE 0 END AS negative_balance_exposure,
       (CASE WHEN is_negative_balance THEN abs(customer_acctbal) ELSE 0 END + open_order_net_revenue) AS open_order_exposure_proxy_not_ar
FROM r;

-- C) concentration summary (lifetime; single rows). Typed columns: shares/ratios in value_ratio (DOUBLE),
-- money in value_amount (DECIMAL), counts in value_count (BIGINT). Exactly one value column is non-NULL per row.
CREATE OR REPLACE TABLE marts.customer_concentration_summary AS
WITH tot AS (SELECT sum(net_revenue) AS total FROM marts.customer_revenue_total),
ord AS (SELECT net_revenue, ntile(10) OVER (ORDER BY net_revenue DESC, customer_key) AS dec
        FROM marts.customer_revenue_total WHERE NOT is_never_ordered)
SELECT 'top_10' AS metric, 'share of total net revenue' AS description, sum(net_revenue)/any_value(total) AS value_ratio, NULL::DECIMAL(38,4) AS value_amount, NULL::BIGINT AS value_count FROM marts.customer_revenue_total, tot WHERE revenue_rank<=10
UNION ALL SELECT 'top_100', 'share of total net revenue', sum(net_revenue)/any_value(total), NULL, NULL FROM marts.customer_revenue_total, tot WHERE revenue_rank<=100
UNION ALL SELECT 'top_1000', 'share of total net revenue', sum(net_revenue)/any_value(total), NULL, NULL FROM marts.customer_revenue_total, tot WHERE revenue_rank<=1000
UNION ALL SELECT 'top_decile_of_all_150k_customers', 'share of total net revenue; decile cut over ALL 150,000 customers incl. 50,004 with zero revenue (inflated denominator choice)', sum(net_revenue)/any_value(total), NULL, NULL FROM marts.customer_revenue_total, tot WHERE revenue_decile=1
UNION ALL SELECT 'top_decile_of_ordering_customers', 'share of total net revenue; decile cut over the 99,996 customers with orders (usual meaning of top 10% of customers)', (SELECT sum(net_revenue) FROM ord WHERE dec=1)/(SELECT total FROM tot), NULL, NULL
UNION ALL SELECT 'customers_total', 'customers in dim_customer', NULL, NULL, count(*) FROM marts.customer_revenue_total
UNION ALL SELECT 'customers_with_orders', 'customers with at least one order', NULL, NULL, count(*) FROM marts.customer_revenue_total WHERE NOT is_never_ordered
UNION ALL SELECT 'customers_negative_balance', 'customers with c_acctbal < 0 (current snapshot)', NULL, NULL, count(*) FROM marts.customer_revenue_total WHERE is_negative_balance
UNION ALL SELECT 'negative_balance_exposure_total', 'sum of absolute negative balances (snapshot)', NULL, sum(negative_balance_exposure)::DECIMAL(38,4), NULL FROM marts.customer_revenue_total
UNION ALL SELECT 'open_order_net_revenue_total', 'net revenue on open lines (line_status O); mostly post-cutoff synthetic artifact', NULL, sum(open_order_net_revenue)::DECIMAL(38,4), NULL FROM marts.customer_revenue_total
UNION ALL SELECT 'hhi_by_customer', 'Herfindahl index of customer revenue shares', sum(power(revenue_share,2)), NULL, NULL FROM marts.customer_revenue_total;

-- D) rollups by nation / region / segment x year, with HHI of each dimension's year share
CREATE OR REPLACE TABLE marts.revenue_concentration_rollup AS
WITH u AS (
  SELECT 'nation' AS dimension, customer_nation AS member, order_year, any_value(is_partial_year) AS is_partial_year,
         sum(net_revenue) AS net_revenue, count(DISTINCT customer_key) AS customer_count_active, count(DISTINCT order_key) AS order_count
  FROM up_core_fact_order_line.core.fact_order_line GROUP BY customer_nation, order_year
  UNION ALL SELECT 'region', customer_region, order_year, any_value(is_partial_year), sum(net_revenue), count(DISTINCT customer_key), count(DISTINCT order_key)
  FROM up_core_fact_order_line.core.fact_order_line GROUP BY customer_region, order_year
  UNION ALL SELECT 'segment', market_segment, order_year, any_value(is_partial_year), sum(net_revenue), count(DISTINCT customer_key), count(DISTINCT order_key)
  FROM up_core_fact_order_line.core.fact_order_line GROUP BY market_segment, order_year)
, v AS (SELECT u.*, net_revenue / sum(net_revenue) OVER (PARTITION BY dimension, order_year) AS revenue_share FROM u)
SELECT v.*, sum(power(revenue_share,2)) OVER (PARTITION BY dimension, order_year) AS hhi_of_dimension_year,
       net_revenue / order_count AS avg_order_value, order_count::DOUBLE / customer_count_active AS orders_per_active_customer
FROM v;
