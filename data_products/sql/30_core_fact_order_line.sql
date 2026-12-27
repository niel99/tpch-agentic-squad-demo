-- Grain: one row per order line (order_key, line_number). All measures are additive at this grain.
-- partsupp is joined on BOTH part_key and supplier_key. Order-level o_totalprice is deliberately NOT carried
-- (it would fan out when summed over lines).
CREATE OR REPLACE TABLE core.fact_order_line AS
SELECT
  l.order_key, l.line_number,
  o.customer_key, l.part_key, l.supplier_key,
  o.order_date, date_trunc('month', o.order_date)::DATE AS order_month,
  date_trunc('quarter', o.order_date)::DATE AS order_quarter, year(o.order_date)::INTEGER AS order_year,
  l.ship_date, l.commit_date, l.receipt_date,
  date_trunc('month', l.receipt_date)::DATE AS receipt_month,
  date_trunc('month', l.ship_date)::DATE AS ship_month,
  o.order_status, o.order_priority, l.ship_mode, l.ship_instruct,
  l.return_flag, l.line_status,
  CASE l.return_flag WHEN 'R' THEN 'returned' WHEN 'A' THEN 'accepted' ELSE 'undecided' END AS return_status,
  (l.return_flag = 'R') AS is_returned,
  (l.line_status = 'O') AS is_open,
  (l.ship_date <= p.as_of_date) AS is_shipped_asof,
  (year(o.order_date) = p.partial_order_year) AS is_partial_year,
  (date_trunc('month', o.order_date) >= p.partial_order_month) AS is_partial_month,
  l.quantity,
  l.extended_price::DECIMAL(18,4)                                         AS gross_revenue,
  l.discount_rate, l.tax_rate,
  (l.extended_price * l.discount_rate)::DECIMAL(18,4)                      AS discount_amount,
  (l.extended_price * (1 - l.discount_rate))::DECIMAL(18,4)                AS net_revenue,
  (l.extended_price * (1 - l.discount_rate) * l.tax_rate)::DECIMAL(20,6)   AS tax_amount,
  (l.extended_price * (1 - l.discount_rate) * (1 + l.tax_rate))::DECIMAL(20,6) AS gross_incl_tax,
  ps.estimated_standard_unit_cost,
  (l.quantity * ps.estimated_standard_unit_cost)::DECIMAL(18,4)            AS estimated_supply_cost,
  (l.extended_price * (1 - l.discount_rate) - l.quantity * ps.estimated_standard_unit_cost)::DECIMAL(18,4) AS gross_margin,
  (l.extended_price * (1 - l.discount_rate) < l.quantity * ps.estimated_standard_unit_cost) AS is_negative_margin,
  -- delivery
  (l.ship_date - o.order_date) AS order_to_ship_days,
  (l.receipt_date - l.ship_date) AS ship_to_receipt_days,
  (l.receipt_date - o.order_date) AS order_to_receipt_days,
  (l.receipt_date - l.commit_date) AS commit_vs_receipt_days,
  (l.receipt_date > l.commit_date) AS is_late_receipt,
  (l.ship_date > l.commit_date) AS is_late_ship,
  -- dimensions denormalised for convenience
  c.market_segment, c.customer_nation, c.customer_region, c.customer_nation_key,
  s.supplier_nation, s.supplier_region, s.supplier_nation_key,
  pt.brand, pt.mfgr, pt.part_type
FROM up_stg_tpch.staging.stg_lineitem l
JOIN up_stg_tpch.staging.stg_orders o ON o.order_key = l.order_key
JOIN core.dim_partsupp ps ON ps.part_key = l.part_key AND ps.supplier_key = l.supplier_key
JOIN core.dim_customer c ON c.customer_key = o.customer_key
JOIN core.dim_supplier s ON s.supplier_key = l.supplier_key
JOIN core.dim_part pt ON pt.part_key = l.part_key
CROSS JOIN core.ref_parameters p;

-- Grain: one row per order. Order-level descriptive facts + o_totalprice reconciliation (kept OUT of the line fact).
CREATE OR REPLACE TABLE core.fact_order AS
SELECT o.order_key, o.customer_key, o.order_status, o.order_date, o.order_priority,
       o.order_total_price AS source_order_total_price,
       count(*) AS line_count,
       sum(f.net_revenue) AS net_revenue,
       sum(f.gross_incl_tax)::DECIMAL(20,6) AS computed_total_incl_tax,
       abs(o.order_total_price - sum(f.gross_incl_tax)) AS abs_diff_vs_total_price,
       bool_and(f.line_status = 'F') AS all_lines_closed, bool_and(f.line_status = 'O') AS all_lines_open
FROM up_stg_tpch.staging.stg_orders o JOIN core.fact_order_line f USING (order_key)
GROUP BY o.order_key, o.customer_key, o.order_status, o.order_date, o.order_priority, o.order_total_price;
