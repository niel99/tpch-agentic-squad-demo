SELECT * FROM (
SELECT 'rowcount lineitem staging=raw' AS name, (SELECT count(*) FROM staging.stg_lineitem)=(SELECT count(*) FROM raw.lineitem) AS ok, (SELECT count(*) FROM staging.stg_lineitem)::VARCHAR AS detail
UNION ALL SELECT 'rowcount orders staging=raw', (SELECT count(*) FROM staging.stg_orders)=(SELECT count(*) FROM raw.orders), (SELECT count(*) FROM staging.stg_orders)::VARCHAR
UNION ALL SELECT 'rowcount customer/supplier/part/partsupp staging=raw',
  (SELECT count(*) FROM staging.stg_customer)=150000 AND (SELECT count(*) FROM staging.stg_supplier)=10000 AND (SELECT count(*) FROM staging.stg_part)=200000 AND (SELECT count(*) FROM staging.stg_partsupp)=800000, 'expected 150000/10000/200000/800000'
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
);
