SELECT * FROM (
SELECT 'fact_order_line rows = raw lineitem (6,001,215; no fan-out, no drops)', (SELECT count(*) FROM core.fact_order_line)=(SELECT count(*) FROM raw.lineitem), (SELECT count(*) FROM core.fact_order_line)::VARCHAR
UNION ALL SELECT 'fact_order_line PK (order_key,line_number) unique', (SELECT count(*) FROM (SELECT DISTINCT order_key,line_number FROM core.fact_order_line))=(SELECT count(*) FROM core.fact_order_line), 'distinct vs rows'
UNION ALL SELECT 'fact_order rows = 1,500,000 and order_key unique', (SELECT count(*) FROM core.fact_order)=1500000 AND (SELECT count(DISTINCT order_key) FROM core.fact_order)=1500000, 'orders'
UNION ALL SELECT 'no NULLs in key/measure columns of fact_order_line',
  (SELECT count(*) FROM core.fact_order_line WHERE order_key IS NULL OR customer_key IS NULL OR supplier_key IS NULL OR net_revenue IS NULL OR estimated_supply_cost IS NULL OR order_date IS NULL)=0, 'null rows'
UNION ALL SELECT 'dim_customer 150,000 rows, unique key; dim_supplier 10,000',
  (SELECT count(*) FROM core.dim_customer)=150000 AND (SELECT count(DISTINCT customer_key) FROM core.dim_customer)=150000 AND (SELECT count(*) FROM core.dim_supplier)=10000, 'dims'
UNION ALL SELECT 'net_revenue total = 218,102,223,885.00 (fact)' AS name, abs((SELECT sum(net_revenue) FROM core.fact_order_line)-218102223885.00)<=0.01 AS ok, (SELECT sum(net_revenue) FROM core.fact_order_line)::VARCHAR AS detail
UNION ALL SELECT 'net_revenue fact = raw independent calc', (SELECT sum(net_revenue) FROM core.fact_order_line)=(SELECT sum(l_extendedprice*(1-l_discount)) FROM raw.lineitem), 'fact vs raw'
UNION ALL SELECT 'gross_revenue fact = raw sum(l_extendedprice) = 229,577,310,901.20', (SELECT sum(gross_revenue) FROM core.fact_order_line)=(SELECT sum(l_extendedprice) FROM raw.lineitem), (SELECT sum(gross_revenue) FROM core.fact_order_line)::VARCHAR
UNION ALL SELECT 'gross_margin = 141,514,833,574.07 and supply_cost = 76,587,390,310.93', abs((SELECT sum(gross_margin) FROM core.fact_order_line)-141514833574.07)<=0.01 AND abs((SELECT sum(estimated_supply_cost) FROM core.fact_order_line)-76587390310.93)<=0.01, (SELECT sum(gross_margin) FROM core.fact_order_line)::VARCHAR
UNION ALL SELECT 'gross_margin_pct about 64.9%', abs((SELECT sum(gross_margin)/sum(net_revenue) FROM core.fact_order_line)-0.649)<0.001, (SELECT sum(gross_margin)/sum(net_revenue) FROM core.fact_order_line)::VARCHAR
UNION ALL SELECT 'row identity net = gross - discount on every line', (SELECT count(*) FROM core.fact_order_line WHERE net_revenue <> gross_revenue - discount_amount)=0, 'violations'
UNION ALL SELECT 'row identity margin = net - cost on every line', (SELECT count(*) FROM core.fact_order_line WHERE gross_margin <> net_revenue - estimated_supply_cost)=0, 'violations'
UNION ALL SELECT 'negative-margin lines = 20,201 (kept, not filtered)', (SELECT count(*) FROM core.fact_order_line WHERE is_negative_margin)=20201, (SELECT count(*) FROM core.fact_order_line WHERE is_negative_margin)::VARCHAR
UNION ALL SELECT 'tax total pass-through: net + tax = gross_incl_tax', (SELECT sum(net_revenue+tax_amount) FROM core.fact_order_line)=(SELECT sum(gross_incl_tax) FROM core.fact_order_line), 'identity'
UNION ALL SELECT 'gross_incl_tax total = 226,829,357,828.87 (rounded 2dp)', round((SELECT sum(gross_incl_tax) FROM core.fact_order_line),2)=226829357828.87, (SELECT sum(gross_incl_tax) FROM core.fact_order_line)::VARCHAR
);
