-- requires: core_fact_order_line, ops_delivery_performance, ops_inventory_supply_coverage
-- Release test: the ops products in one release reconcile to the ONE core in that release.
SELECT * FROM (
SELECT 'release: ops delivery line_count = core rows' AS name,
       (SELECT sum(line_count) FROM ops_delivery_performance.ops.delivery_performance) = (SELECT count(*) FROM core_fact_order_line.core.fact_order_line) AS ok,
       (SELECT sum(line_count) FROM ops_delivery_performance.ops.delivery_performance)::VARCHAR AS detail
UNION ALL SELECT 'release: ops delivery units = core quantity',
       (SELECT sum(units) FROM ops_delivery_performance.ops.delivery_performance) = (SELECT sum(quantity) FROM core_fact_order_line.core.fact_order_line), 'units'
UNION ALL SELECT 'release: ops late receipt lines = core is_late_receipt',
       (SELECT sum(late_receipt_lines) FROM ops_delivery_performance.ops.delivery_performance) = (SELECT count(*) FROM core_fact_order_line.core.fact_order_line WHERE is_late_receipt), 'late'
UNION ALL SELECT 'release: ops inventory lifetime units = core quantity',
       (SELECT sum(lifetime_units_sold) FROM ops_inventory_supply_coverage.ops.inventory_supply_coverage) = (SELECT sum(quantity) FROM core_fact_order_line.core.fact_order_line), 'lifetime units'
UNION ALL SELECT 'release: ops inventory open demand = core open quantity',
       (SELECT sum(open_demand_units) FROM ops_inventory_supply_coverage.ops.inventory_supply_coverage) = (SELECT sum(quantity) FROM core_fact_order_line.core.fact_order_line WHERE is_open), 'open demand'
UNION ALL SELECT 'release: ops inventory pairs and stock = core dim_partsupp',
       (SELECT count(*) FROM ops_inventory_supply_coverage.ops.inventory_supply_coverage) = (SELECT count(*) FROM core_fact_order_line.core.dim_partsupp)
       AND (SELECT sum(avail_qty) FROM ops_inventory_supply_coverage.ops.inventory_supply_coverage) = (SELECT sum(avail_qty) FROM core_fact_order_line.core.dim_partsupp), 'partsupp'
);
