-- requires: sales_margin_pnl, ops_delivery_performance, order_backlog, ops_inventory_supply_coverage
-- Release test: what finance and ops report in one release agrees where they measure the same thing.
SELECT * FROM (
SELECT 'release: finance P&L and ops delivery cover the same lines and units' AS name,
       (SELECT sum(line_count) FROM sales_margin_pnl.marts.sales_margin_pnl) = (SELECT sum(line_count) FROM ops_delivery_performance.ops.delivery_performance)
       AND (SELECT sum(units) FROM sales_margin_pnl.marts.sales_margin_pnl) = (SELECT sum(units) FROM ops_delivery_performance.ops.delivery_performance) AS ok,
       'pnl vs ops delivery' AS detail
UNION ALL SELECT 'release: finance backlog units = ops open demand units',
       (SELECT sum(backlog_units) FROM order_backlog.marts.order_backlog) = (SELECT sum(open_demand_units) FROM ops_inventory_supply_coverage.ops.inventory_supply_coverage), 'backlog vs open demand'
);
