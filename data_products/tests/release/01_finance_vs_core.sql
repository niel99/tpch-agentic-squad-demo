-- requires: core_fact_order_line, sales_margin_pnl, customer_revenue_concentration, order_backlog
-- Release test: the three finance products in one release reconcile to the ONE core in that release (and to each other).
-- Products are attached under their product names: <product>.<schema>.<table>. Each row: (name, ok, detail).
SELECT * FROM (
SELECT 'release: P&L net revenue = core net revenue' AS name,
       (SELECT sum(net_revenue) FROM sales_margin_pnl.marts.sales_margin_pnl) = (SELECT sum(net_revenue) FROM core_fact_order_line.core.fact_order_line) AS ok,
       (SELECT sum(net_revenue) FROM sales_margin_pnl.marts.sales_margin_pnl)::VARCHAR AS detail
UNION ALL SELECT 'release: P&L line_count = core rows',
       (SELECT sum(line_count) FROM sales_margin_pnl.marts.sales_margin_pnl) = (SELECT count(*) FROM core_fact_order_line.core.fact_order_line),
       (SELECT count(*) FROM core_fact_order_line.core.fact_order_line)::VARCHAR
UNION ALL SELECT 'release: P&L gross margin = core gross margin',
       (SELECT sum(gross_margin) FROM sales_margin_pnl.marts.sales_margin_pnl) = (SELECT sum(gross_margin) FROM core_fact_order_line.core.fact_order_line), 'margin'
UNION ALL SELECT 'release: customer revenue total = P&L net revenue',
       (SELECT sum(net_revenue) FROM customer_revenue_concentration.marts.customer_revenue_total) = (SELECT sum(net_revenue) FROM sales_margin_pnl.marts.sales_margin_pnl), 'customer vs pnl'
UNION ALL SELECT 'release: customer count = core dim_customer rows',
       (SELECT count(*) FROM customer_revenue_concentration.marts.customer_revenue_total) = (SELECT count(*) FROM core_fact_order_line.core.dim_customer), 'customers'
UNION ALL SELECT 'release: backlog net revenue = core open-line net revenue',
       (SELECT sum(backlog_net_revenue) FROM order_backlog.marts.order_backlog) = (SELECT sum(net_revenue) FROM core_fact_order_line.core.fact_order_line WHERE is_open), 'backlog vs core'
UNION ALL SELECT 'release: backlog lines = core open lines',
       (SELECT sum(backlog_lines) FROM order_backlog.marts.order_backlog) = (SELECT count(*) FROM core_fact_order_line.core.fact_order_line WHERE is_open), 'lines'
UNION ALL SELECT 'release: customer open-order revenue = backlog net revenue',
       (SELECT sum(open_order_net_revenue) FROM customer_revenue_concentration.marts.customer_revenue_total) = (SELECT sum(backlog_net_revenue) FROM order_backlog.marts.order_backlog), 'customer vs backlog'
UNION ALL SELECT 'release: backlog as_of_date = core ref_parameters.as_of_date',
       (SELECT min(as_of_date) FROM order_backlog.marts.order_backlog) = (SELECT as_of_date FROM core_fact_order_line.core.ref_parameters)
       AND (SELECT count(DISTINCT as_of_date) FROM order_backlog.marts.order_backlog) = 1, 'as_of'
);
