for t in ['marts.sales_margin_pnl','marts.customer_revenue_total','marts.customer_revenue_year','marts.customer_concentration_summary','marts.revenue_concentration_rollup','marts.order_backlog','marts.order_backlog_by_ship_month','marts.order_backlog_by_supplier_shipmode','marts.order_status_summary','marts.order_fulfillment_by_cohort','marts.sales_margin_pnl_month','marts.sales_margin_pnl_year','core.fact_order','core.dim_customer','core.ref_parameters']:
    r=c.execute(f"select count(*) from {t}").fetchone()[0]
    d=c.execute(f"describe {t}").fetchall()
    print(t,r,'|',', '.join(f"{x[0]}:{x[1]}" for x in d)); print()
q('objects','select table_schema,table_name,table_type from information_schema.tables order by 1,2')
q('D1 negative margin lines distribution','''SELECT count(*), sum(gross_margin), min(gross_margin) FROM core.fact_order_line WHERE is_negative_margin''')
q('D2 neg margin by raw','''SELECT count(*) FROM raw.lineitem l JOIN raw.partsupp ps ON ps_partkey=l_partkey AND ps_suppkey=l_suppkey WHERE l_extendedprice*(1-l_discount) < l_quantity*ps_supplycost''')
q('D3 order totalprice recon','''WITH x AS (SELECT o_orderkey, o_totalprice, sum(l_extendedprice*(1-l_discount)*(1+l_tax)) c, sum(l_extendedprice*(1-l_discount)) n FROM raw.orders JOIN raw.lineitem ON l_orderkey=o_orderkey GROUP BY 1,2) SELECT count(*) FILTER (WHERE abs(o_totalprice-c)>0.15) gt15, count(*) FILTER (WHERE abs(o_totalprice-c)>0.01) gt01, max(abs(o_totalprice-c)) mx, sum(o_totalprice) tp, sum(c) cc, sum(n) nn FROM x''')
q('D4 supply cost vs retail sanity','''SELECT avg(ps_supplycost) avgcost, (SELECT avg(p_retailprice) FROM raw.part) avgretail, sum(l_quantity*ps_supplycost)/sum(l_quantity) cost_per_unit, sum(l_extendedprice)/sum(l_quantity) price_per_unit FROM raw.lineitem JOIN raw.partsupp ON ps_partkey=l_partkey AND ps_suppkey=l_suppkey''')
q('D5 discount avg, nulls','''SELECT sum(l_extendedprice*l_discount)/sum(l_extendedprice) FROM raw.lineitem''')
q('D6 nulls in marts keys','''SELECT count(*) FILTER (WHERE brand IS NULL OR customer_nation IS NULL OR supplier_nation IS NULL OR market_segment IS NULL) FROM marts.sales_margin_pnl''')
q('D7 return flag N/F and R by shipdate','''SELECT l_returnflag, l_linestatus, count(*), min(l_receiptdate), max(l_receiptdate), min(l_shipdate), max(l_shipdate) FROM raw.lineitem GROUP BY 1,2 ORDER BY 1,2''')
q('D8 returned share of net','''SELECT sum(net_revenue) FILTER (WHERE return_flag='R')/sum(net_revenue) FROM marts.sales_margin_pnl''')
q('D9 order_month x seg order_count summing misleading: sum by 1992-01','''SELECT sum(order_count_non_additive) summed, (SELECT order_count FROM marts.sales_margin_pnl_month WHERE order_month='1992-01-01') true_cnt FROM marts.sales_margin_pnl WHERE order_month='1992-01-01' ''')
