-- Versioned build (90_mart_ops_delivery_performance). Own objects use their own schema in the build file (default catalog);
-- upstream products are attached read-only as up_<product>; raw as raw. Views are materialised as tables.
-- Ops product 1. Source: up_core_fact_order_line.core.fact_order_line only (supplier name from up_core_fact_order_line.core.dim_supplier).

CREATE OR REPLACE TABLE ops.delivery_performance AS
SELECT f.order_month, f.order_year, f.is_partial_month, f.is_partial_year,
       f.order_priority, f.ship_mode, f.supplier_nation, f.supplier_region,
       count(*)::BIGINT                                   AS line_count,
       sum(f.quantity)                                    AS units,
       count(*) FILTER (WHERE f.is_late_receipt)::BIGINT  AS late_receipt_lines,
       count(*) FILTER (WHERE f.is_late_ship)::BIGINT     AS late_ship_lines,   -- secondary measure
       sum(f.order_to_ship_days)::BIGINT                  AS sum_order_to_ship_days,
       sum(f.ship_to_receipt_days)::BIGINT                AS sum_ship_to_receipt_days,
       sum(f.order_to_receipt_days)::BIGINT               AS sum_order_to_receipt_days,
       coalesce(sum(f.commit_vs_receipt_days) FILTER (WHERE f.is_late_receipt),0)::BIGINT AS sum_days_late_when_late,
       max(f.commit_vs_receipt_days) FILTER (WHERE f.is_late_receipt) AS max_days_late,
       1 - count(*) FILTER (WHERE f.is_late_receipt)::DOUBLE / nullif(count(*),0) AS on_time_rate,
       sum(f.order_to_ship_days)::DOUBLE / nullif(count(*),0)    AS avg_order_to_ship_days,
       sum(f.ship_to_receipt_days)::DOUBLE / nullif(count(*),0)  AS avg_ship_to_receipt_days
FROM up_core_fact_order_line.core.fact_order_line f
GROUP BY f.order_month, f.order_year, f.is_partial_month, f.is_partial_year,
         f.order_priority, f.ship_mode, f.supplier_nation, f.supplier_region;

CREATE OR REPLACE TABLE ops.supplier_delivery_scorecard AS
WITH s AS (
  SELECT f.supplier_key,
         count(*)::BIGINT AS line_count, sum(f.quantity) AS units,
         count(*) FILTER (WHERE f.is_late_receipt)::BIGINT AS late_receipt_lines,
         count(*) FILTER (WHERE f.is_late_ship)::BIGINT AS late_ship_lines,
         sum(f.ship_to_receipt_days)::BIGINT AS sum_ship_to_receipt_days,
         sum(f.commit_vs_receipt_days) FILTER (WHERE f.is_late_receipt) AS sum_days_late_when_late
  FROM up_core_fact_order_line.core.fact_order_line f GROUP BY f.supplier_key),
o AS (SELECT 1 - count(*) FILTER (WHERE is_late_receipt)::DOUBLE / count(*) AS overall_on_time_rate FROM up_core_fact_order_line.core.fact_order_line),
b AS (
  SELECT d.supplier_key, d.supplier_name, d.supplier_nation, d.supplier_region,
         coalesce(s.line_count,0) AS line_count, coalesce(s.units,0) AS units,
         coalesce(s.late_receipt_lines,0) AS late_receipt_lines, coalesce(s.late_ship_lines,0) AS late_ship_lines,
         (coalesce(s.line_count,0) < 100) AS low_volume,
         1 - s.late_receipt_lines::DOUBLE / nullif(s.line_count,0) AS on_time_rate,
         s.sum_ship_to_receipt_days::DOUBLE / nullif(s.line_count,0) AS avg_ship_to_receipt_days,
         s.sum_days_late_when_late::DOUBLE / nullif(s.late_receipt_lines,0) AS avg_days_late_when_late
  FROM up_core_fact_order_line.core.dim_supplier d LEFT JOIN s USING (supplier_key))
SELECT b.*,
       CASE WHEN NOT b.low_volume THEN rank() OVER (PARTITION BY b.low_volume ORDER BY b.on_time_rate DESC) END::BIGINT AS on_time_rank,
       (b.on_time_rate - o.overall_on_time_rate) * 100 AS on_time_rate_vs_overall_pts,
       o.overall_on_time_rate
FROM b CROSS JOIN o;
