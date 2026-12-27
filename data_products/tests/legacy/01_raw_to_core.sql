SELECT * FROM (
SELECT 'rowcount lineitem staging=raw' AS name, (SELECT count(*) FROM staging.stg_lineitem)=(SELECT count(*) FROM raw.lineitem) AS ok, (SELECT count(*) FROM staging.stg_lineitem)::VARCHAR AS detail
UNION ALL SELECT 'rowcount orders staging=raw', (SELECT count(*) FROM staging.stg_orders)=(SELECT count(*) FROM raw.orders), (SELECT count(*) FROM staging.stg_orders)::VARCHAR
UNION ALL SELECT 'rowcount customer/supplier/part/partsupp staging=raw',
  (SELECT count(*) FROM staging.stg_customer)=150000 AND (SELECT count(*) FROM staging.stg_supplier)=10000 AND (SELECT count(*) FROM staging.stg_part)=200000 AND (SELECT count(*) FROM staging.stg_partsupp)=800000, 'expected 150000/10000/200000/800000'
UNION ALL SELECT 'fact_order_line rows = raw lineitem (6,001,215; no fan-out, no drops)', (SELECT count(*) FROM core.fact_order_line)=(SELECT count(*) FROM raw.lineitem), (SELECT count(*) FROM core.fact_order_line)::VARCHAR
UNION ALL SELECT 'fact_order_line PK (order_key,line_number) unique', (SELECT count(*) FROM (SELECT DISTINCT order_key,line_number FROM core.fact_order_line))=(SELECT count(*) FROM core.fact_order_line), 'distinct vs rows'
UNION ALL SELECT 'fact_order rows = 1,500,000 and order_key unique', (SELECT count(*) FROM core.fact_order)=1500000 AND (SELECT count(DISTINCT order_key) FROM core.fact_order)=1500000, 'orders'
UNION ALL SELECT 'raw PK unique: orders, customer, supplier, part, partsupp',
  (SELECT count(DISTINCT o_orderkey) FROM raw.orders)=1500000 AND (SELECT count(DISTINCT c_custkey) FROM raw.customer)=150000 AND (SELECT count(DISTINCT s_suppkey) FROM raw.supplier)=10000
  AND (SELECT count(DISTINCT p_partkey) FROM raw.part)=200000 AND (SELECT count(DISTINCT (ps_partkey,ps_suppkey)) FROM raw.partsupp)=800000, 'distinct key counts'
UNION ALL SELECT 'RI: lineitem.orderkey -> orders (orphans=0)', (SELECT count(*) FROM raw.lineitem l ANTI JOIN raw.orders o ON o.o_orderkey=l.l_orderkey)=0, 'orphans'
UNION ALL SELECT 'RI: lineitem(part,supp) -> partsupp (orphans=0)', (SELECT count(*) FROM raw.lineitem l ANTI JOIN raw.partsupp p ON p.ps_partkey=l.l_partkey AND p.ps_suppkey=l.l_suppkey)=0, 'orphans'
UNION ALL SELECT 'RI: orders.custkey -> customer (orphans=0)', (SELECT count(*) FROM raw.orders o ANTI JOIN raw.customer c ON c.c_custkey=o.o_custkey)=0, 'orphans'
UNION ALL SELECT 'RI: customer/supplier nation, nation region (orphans=0)',
  (SELECT count(*) FROM raw.customer c ANTI JOIN raw.nation n ON n.n_nationkey=c.c_nationkey)+(SELECT count(*) FROM raw.supplier s ANTI JOIN raw.nation n ON n.n_nationkey=s.s_nationkey)+(SELECT count(*) FROM raw.nation n ANTI JOIN raw.region r ON r.r_regionkey=n.n_regionkey)=0, 'orphans'
UNION ALL SELECT 'composite partsupp join does not fan out (join rows = lineitem rows)',
  (SELECT count(*) FROM raw.lineitem l JOIN raw.partsupp p ON p.ps_partkey=l.l_partkey AND p.ps_suppkey=l.l_suppkey)=6001215, 'join rows'
UNION ALL SELECT 'partkey-only join WOULD fan out 4x (documents the trap)',
  (SELECT count(*) FROM raw.lineitem l JOIN raw.partsupp p ON p.ps_partkey=l.l_partkey)=4*6001215, '24,004,860 rows'
UNION ALL SELECT 'no NULLs in key/measure columns of fact_order_line',
  (SELECT count(*) FROM core.fact_order_line WHERE order_key IS NULL OR customer_key IS NULL OR supplier_key IS NULL OR net_revenue IS NULL OR estimated_supply_cost IS NULL OR order_date IS NULL)=0, 'null rows'
UNION ALL SELECT 'dim_customer 150,000 rows, unique key; dim_supplier 10,000',
  (SELECT count(*) FROM core.dim_customer)=150000 AND (SELECT count(DISTINCT customer_key) FROM core.dim_customer)=150000 AND (SELECT count(*) FROM core.dim_supplier)=10000, 'dims'
);
