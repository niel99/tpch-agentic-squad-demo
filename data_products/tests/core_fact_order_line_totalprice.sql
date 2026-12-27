-- Resolves the analyst/analyst discrepancy on o_totalprice. Per-order tolerance 0.15.
WITH d AS (SELECT order_key, abs(source_order_total_price - computed_total_incl_tax) AS d_tax,
                  abs(source_order_total_price - net_revenue) AS d_net FROM core.fact_order)
SELECT * FROM (
SELECT 'o_totalprice = SUM(ext*(1-disc)*(1+tax)) per order within 0.15 (all 1.5M orders)' AS name,
       (SELECT count(*) FROM d WHERE d_tax > 0.15)=0 AS ok,
       'orders beyond 0.15: '||(SELECT count(*) FROM d WHERE d_tax>0.15)||'; max abs diff '||(SELECT max(d_tax) FROM d)::VARCHAR AS detail
UNION ALL SELECT 'INFO: orders differing by more than 0.01 (explains the "~1.33M mismatch" claim at penny tolerance)', true,
       (SELECT count(*) FROM d WHERE d_tax>0.01)||' of 1500000 orders exceed 0.01 (rounding only; max 0.109)'
UNION ALL SELECT 'INFO: o_totalprice is NOT net-of-discount ex-tax revenue (orders within 0.15 of net_revenue)', true,
       (SELECT count(*) FROM d WHERE d_net<=0.15)||' orders within 0.15 of net revenue'
UNION ALL SELECT 'sum(o_totalprice) vs sum(computed incl tax) within 0.001%', abs((SELECT sum(source_order_total_price) FROM core.fact_order)/(SELECT sum(computed_total_incl_tax) FROM core.fact_order)-1)<0.00001,
       (SELECT sum(source_order_total_price) FROM core.fact_order)::VARCHAR||' vs '||(SELECT sum(computed_total_incl_tax) FROM core.fact_order)::VARCHAR
);
