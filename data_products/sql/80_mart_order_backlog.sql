-- Versioned build (80_mart_order_backlog). Own objects use their own schema in the build file (default catalog);
-- upstream products are attached read-only as up_<product>; raw as raw. Views are materialised as tables.
-- Product 3. Backlog = lines with line_status='O' (== ship_date > as_of_date 1995-06-17).
-- All open lines are kept, split by backlog_scope:
--   pre_cutoff            : order_date <= as_of_date (1995-06-17): genuine backlog (~5.51bn)
--   post_cutoff_artifact  : order_date >  as_of_date: synthetic artifact of the generator (~103.68bn); not aged backlog
-- Age is measured to as_of_date (not to max order date). age_days_vs_as_of = as_of_date - order_date (negative for post-cutoff).
-- age_bucket: pre_cutoff lines bucketed by age vs as_of; post-cutoff lines get the distinct bucket 'post_cutoff'.
-- Grain: order_month x customer_nation x market_segment x order_priority x backlog_scope x age_bucket.
CREATE OR REPLACE TABLE marts.order_backlog AS
SELECT p.as_of_date, f.order_month, f.customer_nation, f.customer_region, f.market_segment, f.order_priority,
       CASE WHEN f.order_date <= p.as_of_date THEN 'pre_cutoff' ELSE 'post_cutoff_artifact' END AS backlog_scope,
       CASE WHEN f.order_date > p.as_of_date THEN 'post_cutoff'
            WHEN p.as_of_date - f.order_date <= 30 THEN '0-30' WHEN p.as_of_date - f.order_date <= 90 THEN '31-90'
            WHEN p.as_of_date - f.order_date <= 180 THEN '91-180' WHEN p.as_of_date - f.order_date <= 365 THEN '181-365'
            ELSE '>365' END AS age_bucket,
       count(*) AS backlog_lines, count(DISTINCT f.order_key) AS backlog_orders_non_additive, sum(f.quantity) AS backlog_units,
       sum(f.net_revenue) AS backlog_net_revenue, sum(f.estimated_supply_cost) AS backlog_estimated_supply_cost,
       sum(f.gross_margin) AS backlog_margin,
       min(p.as_of_date - f.order_date) AS age_days_vs_as_of_min,
       max(p.as_of_date - f.order_date) AS age_days_vs_as_of_max,
       avg(p.as_of_date - f.order_date) AS age_days_vs_as_of
FROM up_core_fact_order_line.core.fact_order_line f CROSS JOIN up_core_fact_order_line.core.ref_parameters p
WHERE f.line_status = 'O'
GROUP BY ALL;
-- backlog_orders_non_additive is distinct within a row; do not sum across rows (use marts.order_status_summary).

-- Companion: supplier x ship mode dimensions, same measures, additive (lines/revenue only).
CREATE OR REPLACE TABLE marts.order_backlog_by_supplier_shipmode AS
SELECT p.as_of_date,
       CASE WHEN f.order_date <= p.as_of_date THEN 'pre_cutoff' ELSE 'post_cutoff_artifact' END AS backlog_scope,
       f.supplier_key, f.supplier_nation, f.supplier_region, f.ship_mode,
       count(*) AS backlog_lines, sum(f.quantity) AS backlog_units,
       sum(f.net_revenue) AS backlog_net_revenue, sum(f.estimated_supply_cost) AS backlog_estimated_supply_cost,
       sum(f.gross_margin) AS backlog_margin
FROM up_core_fact_order_line.core.fact_order_line f CROSS JOIN up_core_fact_order_line.core.ref_parameters p
WHERE f.line_status = 'O'
GROUP BY ALL;

CREATE OR REPLACE TABLE marts.order_backlog_by_ship_month AS
SELECT p.as_of_date, ship_month AS expected_ship_month,
       CASE WHEN f.order_date <= p.as_of_date THEN 'pre_cutoff' ELSE 'post_cutoff_artifact' END AS backlog_scope,
       count(*) AS backlog_lines, sum(quantity) AS backlog_units,
       sum(net_revenue) AS backlog_net_revenue, sum(gross_margin) AS backlog_margin
FROM up_core_fact_order_line.core.fact_order_line f CROSS JOIN up_core_fact_order_line.core.ref_parameters p
WHERE line_status='O' GROUP BY ALL;

CREATE OR REPLACE TABLE marts.order_status_summary AS
SELECT o.order_status, count(*) AS order_count,
       count(*) FILTER (WHERE NOT (
          (o.order_status='F' AND o.all_lines_closed) OR (o.order_status='O' AND o.all_lines_open)
          OR (o.order_status='P' AND NOT o.all_lines_closed AND NOT o.all_lines_open))) AS orders_violating_status_rule,
       sum(o.net_revenue) AS order_net_revenue,
       (SELECT sum(net_revenue) FROM up_core_fact_order_line.core.fact_order_line WHERE line_status='O') / (SELECT sum(net_revenue) FROM up_core_fact_order_line.core.fact_order_line) AS total_backlog_share,
       (SELECT sum(f.net_revenue) FROM up_core_fact_order_line.core.fact_order_line f CROSS JOIN up_core_fact_order_line.core.ref_parameters p WHERE f.line_status='O' AND f.order_date <= p.as_of_date) / (SELECT sum(net_revenue) FROM up_core_fact_order_line.core.fact_order_line) AS pre_cutoff_backlog_share
FROM up_core_fact_order_line.core.fact_order o GROUP BY o.order_status;

-- Cohort fulfilment by order month AND backlog_scope (scope by order date vs as_of). The rate is a step function
-- (1.0 for pre-cutoff months, 0.0 afterwards): a generator artifact, not a business KPI.
CREATE OR REPLACE TABLE marts.order_fulfillment_by_cohort AS
SELECT p.as_of_date, order_month,
       CASE WHEN f.order_date <= p.as_of_date THEN 'pre_cutoff' ELSE 'post_cutoff_artifact' END AS backlog_scope,
       count(*) AS lines, count(*) FILTER (WHERE line_status='F') AS closed_lines,
       count(*) FILTER (WHERE line_status='F') / count(*)::DOUBLE AS fulfillment_rate
FROM up_core_fact_order_line.core.fact_order_line f CROSS JOIN up_core_fact_order_line.core.ref_parameters p GROUP BY ALL;
