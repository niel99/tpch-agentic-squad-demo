# Data Profile: TPC-H SF1 (`tpch_sf1.duckdb`)

Author: data-analyst. All numbers below come from the read-only queries listed under "Queries and results" (python3 + duckdb, `read_only=True`). Money is DECIMAL(15,2); no currency is stated in the data.

## Key findings

1. **Keys and referential integrity are clean.** Every logical PK is unique (incl. composite `partsupp` and `lineitem`). Zero orphans on all 8 relationships, including `lineitem(l_partkey,l_suppkey) -> partsupp`. No NULLs anywhere, no empty strings, no negative/zero quantities, prices or costs. Every part has exactly 4 suppliers; every order has 1 to 7 lines (avg 4.0).
2. **Row counts match the schema doc**: region 5, nation 25, supplier 10,000, customer 150,000, part 200,000, partsupp 800,000, orders 1,500,000, lineitem 6,001,215.
3. **Dates**: o_orderdate 1992-01-01..1998-08-02; l_shipdate 1992-01-02..1998-12-01; l_commitdate 1992-01-31..1998-10-31; l_receiptdate 1992-01-04..1998-12-31. 1998 is a partial year by order date (133,623 orders vs ~227k a year earlier; August 1998 has only 1,199 orders). Year-over-year growth for 1998 is invalid unless you compare like-for-like periods. Shipments and receipts extend to Dec 1998.
4. **o_totalprice reconciles to the lines, with a formula.** `o_totalprice = SUM(l_extendedprice * (1 - l_discount) * (1 + l_tax))` per order, within rounding. All 1,500,000 orders are within 0.11 of this (max abs diff 0.109; 1,152,063 within 0.05; 169,350 within 0.01). Sum of o_totalprice 226,829,306,447.46 vs 226,829,357,828.87 computed (diff about 51k, 0.00002%). The cause is rounding: the generator rounds per line or per order differently from our unrounded decimal product. It does NOT match plain sum of extended price (2,160 orders) or net of discount without tax (25,595). Hence `o_totalprice` includes tax and discount; do not compare it to net revenue.
5. **Totals (all lines, line grain)**: gross (extendedprice) 229,577,310,901.20; net of discount 218,102,223,885.00; with tax 226,829,357,828.87. Order-level totals tie out through the formula above.
6. **l_extendedprice = l_quantity * p_retailprice exactly** on all 6,001,215 lines (0 off). So price per unit is the part's current retail price; there is no price history.
7. **Supply cost**: lineitem has no cost column. Joining on the composite key (l_partkey, l_suppkey) matches 6,001,215 / 6,001,215 lines (0 unmatched, no fan-out). Joining on partkey only fans out to 24,004,860 rows (4x), which would quadruple revenue. COGS proxy `SUM(l_quantity * ps_supplycost)` = 76,587,390,310.93; margin vs net revenue = 141,514,833,574.07 (about 64.9% of net). 20,201 lines (0.34%) have cost above net revenue; 5,081 have cost above even gross price. 679 partsupp rows have supplycost above part retail price (max ratio 1.105). The cost is current partsupp cost, not a time-varying cost, so margin by period is only an approximation.
8. **Discount/tax/quantity are uniform**: discount 0.00..0.10 in 11 steps, each about 9.09% of lines (mean 0.050); tax 0.00..0.08 in 9 steps, each about 11.1% (mean 0.040); quantity 1..50 uniform (about 120k lines per value, mean 25.5). 544,886 lines have zero discount, 665,254 have zero tax. Do not expect real-world skew or outliers; any "insights" on these are noise.
9. **Status and flags are deterministic functions of dates, not independent facts.**
   - l_linestatus = F if l_shipdate <= 1995-06-17, else O (clean cutoff).
   - l_returnflag = N if l_receiptdate > 1995-06-17 (3,043,852 lines; 38,854 of them are linestatus F, i.e. shipped but received after cutoff), else A or R at about 50/50 (1,478,493 A, 1,478,870 R). Returns are 24.6% of lines (R) with no link to customer, part or supplier.
   - o_orderstatus: F = all lines F (729,413), O = all lines O (732,044), P = mixed (38,543). Fully consistent.
   - The "current date" implied by the data is about 1995-06-17. Everything after it is "open/not shipped" even though dates run to 1998. Shipped-vs-open and returns analysis is a function of that cutoff.
10. **Ship/commit/receipt dates**: receipt > ship on every line (1..30 days, avg 15.5). ship >= order date + 1 (max 121 days; avg 61). commit is 30..90 days after order (avg 60). 3,024,925 lines (50.4%) ship after the commit date; 3,793,296 (63.2%) are received after commit date; 2,158,183 early; 49,736 exactly on commit date. receipt - commit ranges -88..+121 days. No impossible orderings (ship < order, receipt < ship: 0). "Late delivery" is therefore very common by construction, and it is not tied to supplier, mode, or customer (hypothesis; not tested by group).
11. **Categorical mix is near-uniform**: shipmode 7 values about 14.3% each; shipinstruct 4 values 25% each; order priority 5 values 20% each; market segment 5 values about 20% each; regions 5 about 30k customers each; o_shippriority always 0.
12. **Orders by year** (orderdate): 1992 to 1997 about 227k orders each, about 34.3 to 34.6B totalprice each, so flat by design. 1998 is partial (133,623, 20.2B).
13. **Customers**: 50,004 of 150,000 (33.3%) have no orders (all customers with custkey % 3 = 0, plus 4 others). Customers with orders average 15.0 orders (max 41). Every part and every supplier is sold at least once; 459 partsupp rows (0.06%) never sold.
14. **Cross-border**: only 239,917 of 6,001,215 lines (4.0%) have customer nation = supplier nation, consistent with random assignment over 25 nations.
15. **Balances**: c_acctbal range -999.99..9999.99 (13,692 negative); s_acctbal -998.22..9999.72 (886 negative). Both are static snapshots with no date.

## What the data engineer must know

- **Join lineitem to partsupp on BOTH l_partkey and l_suppkey.** Partkey-only join fans out 4x.
- **o_totalprice is a different measure from line revenue.** It equals SUM(ext*(1-disc)*(1+tax)) within 0.11 per order. Build `net_revenue = ext*(1-disc)`, `tax_amount = ext*(1-disc)*tax`, and `gross_incl_tax` at line grain from the lines, and reconcile to o_totalprice with a tolerance of 0.15 per order (use 0.11 if tested at rounding, 0.15 is a safe threshold). Never SUM(o_totalprice) after joining to lineitem (repeats 4.0x on average).
- **Keep full precision when computing money.** Line products are DECIMAL with many digits (e.g. net_rev prints 4 decimals); decide rounding once (suggest round at line grain to 2dp after computing, or keep unrounded and round only for display) and document it. Rounding per line will not exactly reproduce o_totalprice either.
- **Date cutoff**: treat 1995-06-17 as the effective "as-of" date for shipped/open/returned logic. Do not use today's date. Do not present 1998 as a full year; flag partial periods (orderdate through 1998-08-02).
- **Dates to model**: order date for revenue recognition by order; ship date and receipt date are alternate recognition bases and extend to 1998-12; pick one in the data contract and state it. Month/year of shipdate differs from order date by up to 121 days, so totals per year differ by basis.
- **Cost is a static proxy** (partsupp cost x quantity). Label it "estimated standard cost". About 0.34% of lines show negative margin; do not filter them out.
- **No nulls, no dupes, no orphans**, so no defensive cleaning is needed, but keep uniqueness and not-null tests in the pipeline because nothing is enforced by constraints in the source (no PK/FK).
- **Scale**: lineitem 6.0M rows; joins to orders/partsupp/part/customer are fine in DuckDB, but materialise a line-grain fact table once and build aggregates from it.
- **Order keys are sparse** (1..6,000,000, 1.5M rows): use as is, not as a dense index.

## Caveats

- Data is synthetic and uniform: discount, tax, quantity, shipmode, priority are random, so tests for "significant" differences by group will show nothing. Hypothesis (not a finding): late delivery, returns and discounts have no relationship to dimensions. I did not run group-level tests for each.
- The data has no currency, no invoice or payment records, no cash receipts, no AR/AP ledger, and no budget or forecast. Finance questions about DSO, aging, collections, or budget variance cannot be answered from this data, only proxies (e.g. receipt date as a delivery milestone, acctbal as a balance snapshot).
- Reconciliation tolerance of 0.11 per order is empirical (max observed 0.109), not a rule.

## Requests

- To data-engineer: build line-grain fact first with the columns in the engineer notes above; add tests for uniqueness of (orderkey, linenumber), zero orphans, composite partsupp join row count = lineitem row count, and order-level reconciliation within 0.15.
- To financial-analyst: please confirm the revenue definition (net of discount, ex-tax vs incl-tax), the recognition date basis (order, ship, receipt), whether estimated standard cost margin is wanted, and how to treat the 1998 partial year and the 1995-06-17 open/shipped cutoff.

## Queries and results


### Row counts

```sql
SELECT 'region' t,count(*) n FROM region UNION ALL SELECT 'nation' t,count(*) n FROM nation UNION ALL SELECT 'supplier' t,count(*) n FROM supplier UNION ALL SELECT 'customer' t,count(*) n FROM customer UNION ALL SELECT 'part' t,count(*) n FROM part UNION ALL SELECT 'partsupp' t,count(*) n FROM partsupp UNION ALL SELECT 'orders' t,count(*) n FROM orders UNION ALL SELECT 'lineitem' t,count(*) n FROM lineitem
```

| t | n |
|---|---|
| region | 5 |
| nation | 25 |
| supplier | 10000 |
| customer | 150000 |
| part | 200000 |
| partsupp | 800000 |
| orders | 1500000 |
| lineitem | 6001215 |

### PK uniqueness (rows vs distinct keys)

```sql
SELECT 'region',count(*),count(DISTINCT r_regionkey) FROM region UNION ALL
SELECT 'nation',count(*),count(DISTINCT n_nationkey) FROM nation UNION ALL
SELECT 'supplier',count(*),count(DISTINCT s_suppkey) FROM supplier UNION ALL
SELECT 'customer',count(*),count(DISTINCT c_custkey) FROM customer UNION ALL
SELECT 'part',count(*),count(DISTINCT p_partkey) FROM part UNION ALL
SELECT 'partsupp',count(*),count(DISTINCT (ps_partkey,ps_suppkey)) FROM partsupp UNION ALL
SELECT 'orders',count(*),count(DISTINCT o_orderkey) FROM orders UNION ALL
SELECT 'lineitem',count(*),count(DISTINCT (l_orderkey,l_linenumber)) FROM lineitem
```

| 'region' | count_star() | count(DISTINCT r_regionkey) |
|---|---|---|
| region | 5 | 5 |
| nation | 25 | 25 |
| supplier | 10000 | 10000 |
| customer | 150000 | 150000 |
| part | 200000 | 200000 |
| partsupp | 800000 | 800000 |
| orders | 1500000 | 1500000 |
| lineitem | 6001215 | 6001215 |

### Orphan checks (child rows with no parent)

```sql
SELECT 'nation.n_regionkey' rel,count(*) orphans FROM nation WHERE n_regionkey NOT IN (SELECT r_regionkey FROM region) UNION ALL SELECT 'supplier.s_nationkey' rel,count(*) orphans FROM supplier WHERE s_nationkey NOT IN (SELECT n_nationkey FROM nation) UNION ALL SELECT 'customer.c_nationkey' rel,count(*) orphans FROM customer WHERE c_nationkey NOT IN (SELECT n_nationkey FROM nation) UNION ALL SELECT 'partsupp.ps_partkey' rel,count(*) orphans FROM partsupp WHERE ps_partkey NOT IN (SELECT p_partkey FROM part) UNION ALL SELECT 'partsupp.ps_suppkey' rel,count(*) orphans FROM partsupp WHERE ps_suppkey NOT IN (SELECT s_suppkey FROM supplier) UNION ALL SELECT 'orders.o_custkey' rel,count(*) orphans FROM orders WHERE o_custkey NOT IN (SELECT c_custkey FROM customer) UNION ALL SELECT 'lineitem.l_orderkey' rel,count(*) orphans FROM lineitem WHERE l_orderkey NOT IN (SELECT o_orderkey FROM orders) UNION ALL SELECT 'lineitem(partkey,suppkey)->partsupp',count(*) FROM lineitem l ANTI JOIN partsupp ps ON l.l_partkey=ps.ps_partkey AND l.l_suppkey=ps.ps_suppkey
```

| rel | orphans |
|---|---|
| nation.n_regionkey | 0 |
| supplier.s_nationkey | 0 |
| customer.c_nationkey | 0 |
| partsupp.ps_partkey | 0 |
| partsupp.ps_suppkey | 0 |
| orders.o_custkey | 0 |
| lineitem.l_orderkey | 0 |
| lineitem(partkey,suppkey)->partsupp | 0 |

### Parents without children (childless)

```sql
SELECT 'customer w/o orders',count(*) FROM customer WHERE c_custkey NOT IN (SELECT o_custkey FROM orders) UNION ALL
SELECT 'orders w/o lineitem',count(*) FROM orders WHERE o_orderkey NOT IN (SELECT l_orderkey FROM lineitem) UNION ALL
SELECT 'part never sold',count(*) FROM part WHERE p_partkey NOT IN (SELECT l_partkey FROM lineitem) UNION ALL
SELECT 'supplier never sold',count(*) FROM supplier WHERE s_suppkey NOT IN (SELECT l_suppkey FROM lineitem) UNION ALL
SELECT 'partsupp never sold',count(*) FROM partsupp ps ANTI JOIN lineitem l ON l.l_partkey=ps.ps_partkey AND l.l_suppkey=ps.ps_suppkey UNION ALL
SELECT 'parts with != 4 suppliers',count(*) FROM (SELECT ps_partkey FROM partsupp GROUP BY 1 HAVING count(*)<>4)
```

| 'customer w/o orders' | count_star() |
|---|---|
| customer w/o orders | 50004 |
| orders w/o lineitem | 0 |
| part never sold | 0 |
| supplier never sold | 0 |
| partsupp never sold | 459 |
| parts with != 4 suppliers | 0 |

### Orders per customer / lines per order

```sql
SELECT 'orders/cust(with orders)' m,min(n) mn,avg(n) av,max(n) mx FROM (SELECT count(*) n FROM orders GROUP BY o_custkey) UNION ALL
SELECT 'lines/order',min(n),avg(n),max(n) FROM (SELECT count(*) n FROM lineitem GROUP BY l_orderkey)
```

| m | mn | av | mx |
|---|---|---|---|
| orders/cust(with orders) | 1 | 15.00060002400096 | 41 |
| lines/order | 1 | 4.00081 | 7 |

### Date ranges

```sql
SELECT 'o_orderdate',min(o_orderdate),max(o_orderdate) FROM orders UNION ALL
SELECT 'l_shipdate',min(l_shipdate),max(l_shipdate) FROM lineitem UNION ALL
SELECT 'l_commitdate',min(l_commitdate),max(l_commitdate) FROM lineitem UNION ALL
SELECT 'l_receiptdate',min(l_receiptdate),max(l_receiptdate) FROM lineitem
```

| 'o_orderdate' | min(o_orderdate) | max(o_orderdate) |
|---|---|---|
| o_orderdate | 1992-01-01 | 1998-08-02 |
| l_shipdate | 1992-01-02 | 1998-12-01 |
| l_commitdate | 1992-01-31 | 1998-10-31 |
| l_receiptdate | 1992-01-04 | 1998-12-31 |

### Orders per year

```sql
SELECT year(o_orderdate) y,count(*) orders,sum(o_totalprice) totalprice FROM orders GROUP BY 1 ORDER BY 1
```

| y | orders | totalprice |
|---|---|---|
| 1992 | 227089 | 34330674052.43 |
| 1993 | 226645 | 34340410079.03 |
| 1994 | 227597 | 34416369052.97 |
| 1995 | 228637 | 34546133183.60 |
| 1996 | 228626 | 34609364760.86 |
| 1997 | 227783 | 34373633413.04 |
| 1998 | 133623 | 20212721905.53 |

### Null / empty counts (key columns)

```sql
SELECT 'lineitem nulls' t,sum((l_orderkey IS NULL)::int+(l_partkey IS NULL)::int+(l_suppkey IS NULL)::int+(l_quantity IS NULL)::int+(l_extendedprice IS NULL)::int+(l_discount IS NULL)::int+(l_tax IS NULL)::int+(l_returnflag IS NULL)::int+(l_linestatus IS NULL)::int+(l_shipdate IS NULL)::int+(l_commitdate IS NULL)::int+(l_receiptdate IS NULL)::int) n FROM lineitem UNION ALL
SELECT 'orders nulls',sum((o_custkey IS NULL)::int+(o_orderstatus IS NULL)::int+(o_totalprice IS NULL)::int+(o_orderdate IS NULL)::int+(o_orderpriority IS NULL)::int) FROM orders UNION ALL
SELECT 'customer nulls',sum((c_nationkey IS NULL)::int+(c_acctbal IS NULL)::int+(c_mktsegment IS NULL)::int) FROM customer UNION ALL
SELECT 'supplier nulls',sum((s_nationkey IS NULL)::int+(s_acctbal IS NULL)::int) FROM supplier UNION ALL
SELECT 'part nulls',sum((p_retailprice IS NULL)::int+(p_brand IS NULL)::int+(p_type IS NULL)::int) FROM part UNION ALL
SELECT 'partsupp nulls',sum((ps_availqty IS NULL)::int+(ps_supplycost IS NULL)::int) FROM partsupp UNION ALL
SELECT 'empty-string varchars (all tables, key cols)',(SELECT count(*) FROM customer WHERE c_mktsegment='')+(SELECT count(*) FROM orders WHERE o_orderstatus='' OR o_orderpriority='')+(SELECT count(*) FROM lineitem WHERE l_returnflag='' OR l_shipmode='')
```

| t | n |
|---|---|
| lineitem nulls | 0 |
| orders nulls | 0 |
| customer nulls | 0 |
| supplier nulls | 0 |
| part nulls | 0 |
| partsupp nulls | 0 |
| empty-string varchars (all tables, key cols) | 0 |

### Zero / negative rates

```sql
SELECT 'l_quantity<=0',count(*) FROM lineitem WHERE l_quantity<=0 UNION ALL
SELECT 'l_extendedprice<=0',count(*) FROM lineitem WHERE l_extendedprice<=0 UNION ALL
SELECT 'l_discount=0',count(*) FROM lineitem WHERE l_discount=0 UNION ALL
SELECT 'l_tax=0',count(*) FROM lineitem WHERE l_tax=0 UNION ALL
SELECT 'o_totalprice<=0',count(*) FROM orders WHERE o_totalprice<=0 UNION ALL
SELECT 'ps_supplycost<=0',count(*) FROM partsupp WHERE ps_supplycost<=0 UNION ALL
SELECT 'ps_availqty=0',count(*) FROM partsupp WHERE ps_availqty=0 UNION ALL
SELECT 'c_acctbal<0',count(*) FROM customer WHERE c_acctbal<0 UNION ALL
SELECT 's_acctbal<0',count(*) FROM supplier WHERE s_acctbal<0 UNION ALL
SELECT 'o_shippriority<>0',count(*) FROM orders WHERE o_shippriority<>0
```

| 'l_quantity<=0' | count_star() |
|---|---|
| l_quantity<=0 | 0 |
| l_extendedprice<=0 | 0 |
| l_discount=0 | 544886 |
| l_tax=0 | 665254 |
| o_totalprice<=0 | 0 |
| ps_supplycost<=0 | 0 |
| ps_availqty=0 | 0 |
| c_acctbal<0 | 13692 |
| s_acctbal<0 | 886 |
| o_shippriority<>0 | 0 |

### Numeric distributions (lineitem/orders/part/partsupp)

```sql
SELECT 'l_quantity' c,min(l_quantity) mn,quantile_cont(l_quantity,0.5) p50,avg(l_quantity) av,max(l_quantity) mx,count(DISTINCT l_quantity) dist FROM lineitem UNION ALL
SELECT 'l_extendedprice',min(l_extendedprice),quantile_cont(l_extendedprice,0.5),avg(l_extendedprice),max(l_extendedprice),count(DISTINCT l_extendedprice) FROM lineitem UNION ALL
SELECT 'l_discount',min(l_discount),quantile_cont(l_discount,0.5),avg(l_discount),max(l_discount),count(DISTINCT l_discount) FROM lineitem UNION ALL
SELECT 'l_tax',min(l_tax),quantile_cont(l_tax,0.5),avg(l_tax),max(l_tax),count(DISTINCT l_tax) FROM lineitem UNION ALL
SELECT 'o_totalprice',min(o_totalprice),quantile_cont(o_totalprice,0.5),avg(o_totalprice),max(o_totalprice),count(DISTINCT o_totalprice) FROM orders UNION ALL
SELECT 'p_retailprice',min(p_retailprice),quantile_cont(p_retailprice,0.5),avg(p_retailprice),max(p_retailprice),count(DISTINCT p_retailprice) FROM part UNION ALL
SELECT 'ps_supplycost',min(ps_supplycost),quantile_cont(ps_supplycost,0.5),avg(ps_supplycost),max(ps_supplycost),count(DISTINCT ps_supplycost) FROM partsupp UNION ALL
SELECT 'ps_availqty',min(ps_availqty),quantile_cont(ps_availqty,0.5),avg(ps_availqty),max(ps_availqty),count(DISTINCT ps_availqty) FROM partsupp UNION ALL
SELECT 'c_acctbal',min(c_acctbal),quantile_cont(c_acctbal,0.5),avg(c_acctbal),max(c_acctbal),count(DISTINCT c_acctbal) FROM customer UNION ALL
SELECT 's_acctbal',min(s_acctbal),quantile_cont(s_acctbal,0.5),avg(s_acctbal),max(s_acctbal),count(DISTINCT s_acctbal) FROM supplier
```

| c | mn | p50 | av | mx | dist |
|---|---|---|---|---|---|
| l_quantity | 1.00 | 26.0 | 25.507967136654827 | 50.00 | 50 |
| l_extendedprice | 901.00 | 36718.64 | 38255.13848465686 | 104949.50 | 933900 |
| l_discount | 0.00 | 0.05 | 0.04999943011540164 | 0.10 | 11 |
| l_tax | 0.00 | 0.04 | 0.04001350893110812 | 0.08 | 9 |
| o_totalprice | 857.71 | 144409.04 | 151219.53763164 | 555285.16 | 1464556 |
| p_retailprice | 901.00 | 1499.49 | 1499.496 | 2098.99 | 20899 |
| ps_supplycost | 1.00 | 500.41 | 500.52579817500003 | 1000.00 | 99865 |
| ps_availqty | 1.00 | 5003.0 | 5003.22693375 | 9999.00 | 9999 |
| c_acctbal | -999.99 | 4477.3 | 4495.5123316 | 9999.99 | 140187 |
| s_acctbal | -998.22 | 4541.06 | 4510.354865 | 9999.72 | 9955 |

### Discount distribution

```sql
SELECT l_discount,count(*) n,round(100.0*count(*)/sum(count(*)) OVER(),2) pct FROM lineitem GROUP BY 1 ORDER BY 1
```

| l_discount | n | pct |
|---|---|---|
| 0.00 | 544886 | 9.08 |
| 0.01 | 545834 | 9.1 |
| 0.02 | 546173 | 9.1 |
| 0.03 | 545293 | 9.09 |
| 0.04 | 545545 | 9.09 |
| 0.05 | 546395 | 9.1 |
| 0.06 | 544970 | 9.08 |
| 0.07 | 546192 | 9.1 |
| 0.08 | 544803 | 9.08 |
| 0.09 | 545309 | 9.09 |
| 0.10 | 545815 | 9.1 |

### Tax distribution

```sql
SELECT l_tax,count(*) n,round(100.0*count(*)/sum(count(*)) OVER(),2) pct FROM lineitem GROUP BY 1 ORDER BY 1
```

| l_tax | n | pct |
|---|---|---|
| 0.00 | 665254 | 11.09 |
| 0.01 | 666678 | 11.11 |
| 0.02 | 667458 | 11.12 |
| 0.03 | 667175 | 11.12 |
| 0.04 | 666908 | 11.11 |
| 0.05 | 665972 | 11.1 |
| 0.06 | 667463 | 11.12 |
| 0.07 | 666878 | 11.11 |
| 0.08 | 667429 | 11.12 |

### Quantity distribution (deciles of value 1..50)

```sql
SELECT (l_quantity-1)//5*5+1 AS bucket_start,count(*) n FROM lineitem GROUP BY 1 ORDER BY 1
```

| bucket_start | n |
|---|---|
| 1.0 | 120401 |
| 2.0 | 119460 |
| 3.0 | 120047 |
| 4.0 | 119621 |
| 5.0 | 119509 |
| 6.0 | 119432 |
| 7.0 | 120114 |
| 8.0 | 120153 |
| 9.0 | 120503 |
| 10.0 | 119700 |
| 11.0 | 119552 |
| 12.0 | 119913 |
| 13.0 | 119757 |
| 14.0 | 119420 |
| 15.0 | 120324 |
| 16.0 | 120518 |
| 17.0 | 120086 |
| 18.0 | 119429 |
| 19.0 | 120363 |
| 20.0 | 120114 |
| 21.0 | 119926 |
| 22.0 | 119887 |
| 23.0 | 120593 |
| 24.0 | 119971 |
| 25.0 | 120635 |
| 26.0 | 119702 |
| 27.0 | 120013 |
| 28.0 | 120307 |
| 29.0 | 119907 |
| 30.0 | 119671 |
| 31.0 | 119963 |
| 32.0 | 120630 |
| 33.0 | 120127 |
| 34.0 | 119966 |
| 35.0 | 120753 |
| 36.0 | 120372 |
| 37.0 | 120070 |
| 38.0 | 120221 |
| 39.0 | 119851 |
| 40.0 | 119977 |
| 41.0 | 120447 |
| 42.0 | 120372 |
| 43.0 | 119886 |
| 44.0 | 120024 |
| 45.0 | 119638 |
| 46.0 | 120179 |
| 47.0 | 120050 |
| 48.0 | 120191 |
| 49.0 | 119624 |
| 50.0 | 119846 |

### Status/flag mix: orders

```sql
SELECT o_orderstatus,count(*) n,sum(o_totalprice) totalprice FROM orders GROUP BY 1 ORDER BY 1
```

| o_orderstatus | n | totalprice |
|---|---|---|
| F | 729413 | 109702414613.69 |
| O | 732044 | 110017774440.76 |
| P | 38543 | 7109117393.01 |

### Status/flag mix: orderpriority

```sql
SELECT o_orderpriority,count(*) n FROM orders GROUP BY 1 ORDER BY 1
```

| o_orderpriority | n |
|---|---|
| 1-URGENT | 300343 |
| 2-HIGH | 300091 |
| 3-MEDIUM | 298723 |
| 4-NOT SPECIFIED | 300254 |
| 5-LOW | 300589 |

### Status/flag mix: lineitem returnflag x linestatus

```sql
SELECT l_returnflag,l_linestatus,count(*) n,sum(l_extendedprice*(1-l_discount)) net_rev,min(l_shipdate) min_ship,max(l_shipdate) max_ship,min(l_receiptdate) min_rcpt,max(l_receiptdate) max_rcpt FROM lineitem GROUP BY 1,2 ORDER BY 1,2
```

| l_returnflag | l_linestatus | n | net_rev | min_ship | max_ship | min_rcpt | max_rcpt |
|---|---|---|---|---|---|---|---|
| A | F | 1478493 | 53758257134.8700 | 1992-01-02 | 1995-06-16 | 1992-01-05 | 1995-06-17 |
| N | F | 38854 | 1413082168.0541 | 1995-05-19 | 1995-06-17 | 1995-06-18 | 1995-07-17 |
| N | O | 3004998 | 109189591897.4720 | 1995-06-18 | 1998-12-01 | 1995-06-19 | 1998-12-31 |
| R | F | 1478870 | 53741292684.6040 | 1992-01-02 | 1995-06-16 | 1992-01-04 | 1995-06-17 |

### Status/flag mix: shipmode / shipinstruct / mktsegment

```sql
SELECT 'shipmode' d,l_shipmode v,count(*) n FROM lineitem GROUP BY 2 UNION ALL SELECT 'shipinstruct',l_shipinstruct,count(*) FROM lineitem GROUP BY 2 UNION ALL SELECT 'mktsegment',c_mktsegment,count(*) FROM customer GROUP BY 2 ORDER BY 1,2
```

| d | v | n |
|---|---|---|
| mktsegment | AUTOMOBILE | 29752 |
| mktsegment | BUILDING | 30142 |
| mktsegment | FURNITURE | 29968 |
| mktsegment | HOUSEHOLD | 30189 |
| mktsegment | MACHINERY | 29949 |
| shipinstruct | COLLECT COD | 1500547 |
| shipinstruct | DELIVER IN PERSON | 1500048 |
| shipinstruct | NONE | 1500862 |
| shipinstruct | TAKE BACK RETURN | 1499758 |
| shipmode | AIR | 858104 |
| shipmode | FOB | 857324 |
| shipmode | MAIL | 857401 |
| shipmode | RAIL | 856484 |
| shipmode | REG AIR | 856868 |
| shipmode | SHIP | 858036 |
| shipmode | TRUCK | 856998 |

### linestatus vs shipdate cutoff (linestatus O iff shipdate > ?)

```sql
SELECT l_linestatus,min(l_shipdate),max(l_shipdate) FROM lineitem GROUP BY 1
```

| l_linestatus | min(l_shipdate) | max(l_shipdate) |
|---|---|---|
| F | 1992-01-02 | 1995-06-17 |
| O | 1995-06-18 | 1998-12-01 |

### returnflag vs receiptdate cutoff

```sql
SELECT l_returnflag,min(l_receiptdate),max(l_receiptdate) FROM lineitem GROUP BY 1
```

| l_returnflag | min(l_receiptdate) | max(l_receiptdate) |
|---|---|---|
| A | 1992-01-05 | 1995-06-17 |
| N | 1995-06-18 | 1998-12-31 |
| R | 1992-01-04 | 1995-06-17 |

### Date anomalies: ship/commit/receipt

```sql
SELECT 'ship < orderdate' chk,count(*) n FROM lineitem l JOIN orders o ON o_orderkey=l_orderkey WHERE l_shipdate<o_orderdate UNION ALL
SELECT 'commit < orderdate',count(*) FROM lineitem l JOIN orders o ON o_orderkey=l_orderkey WHERE l_commitdate<o_orderdate UNION ALL
SELECT 'receipt < ship',count(*) FROM lineitem WHERE l_receiptdate<l_shipdate UNION ALL
SELECT 'receipt = ship',count(*) FROM lineitem WHERE l_receiptdate=l_shipdate UNION ALL
SELECT 'commit < ship (shipped after commit date)',count(*) FROM lineitem WHERE l_commitdate<l_shipdate UNION ALL
SELECT 'receipt > commit (late vs commit)',count(*) FROM lineitem WHERE l_receiptdate>l_commitdate UNION ALL
SELECT 'receipt < commit (early)',count(*) FROM lineitem WHERE l_receiptdate<l_commitdate UNION ALL
SELECT 'receipt = commit',count(*) FROM lineitem WHERE l_receiptdate=l_commitdate
```

| chk | n |
|---|---|
| ship < orderdate | 0 |
| commit < orderdate | 0 |
| receipt < ship | 0 |
| receipt = ship | 0 |
| commit < ship (shipped after commit date) | 3024925 |
| receipt > commit (late vs commit) | 3793296 |
| receipt < commit (early) | 2158183 |
| receipt = commit | 49736 |

### Date gap ranges (days)

```sql
SELECT 'ship-order' g,min(d) mn,avg(d) av,max(d) mx FROM (SELECT l_shipdate-o_orderdate d FROM lineitem JOIN orders ON o_orderkey=l_orderkey) UNION ALL
SELECT 'commit-order',min(d),avg(d),max(d) FROM (SELECT l_commitdate-o_orderdate d FROM lineitem JOIN orders ON o_orderkey=l_orderkey) UNION ALL
SELECT 'receipt-ship',min(l_receiptdate-l_shipdate),avg(l_receiptdate-l_shipdate),max(l_receiptdate-l_shipdate) FROM lineitem UNION ALL
SELECT 'receipt-commit',min(l_receiptdate-l_commitdate),avg(l_receiptdate-l_commitdate),max(l_receiptdate-l_commitdate) FROM lineitem
```

| g | mn | av | mx |
|---|---|---|---|
| ship-order | 1 | 60.98418320290141 | 121 |
| commit-order | 30 | 59.99793891736923 | 90 |
| receipt-ship | 1 | 15.497830522652496 | 30 |
| receipt-commit | -88 | 16.484074808184676 | 121 |

### Order status vs line statuses consistency

```sql
WITH x AS (SELECT l_orderkey,count(*) n,sum((l_linestatus='F')::int) f,sum((l_linestatus='O')::int) o FROM lineitem GROUP BY 1)
SELECT o_orderstatus,count(*) n,sum((f=n)::int) all_F,sum((o=n)::int) all_O,sum((f>0 AND o>0)::int) mixed FROM orders JOIN x ON l_orderkey=o_orderkey GROUP BY 1 ORDER BY 1
```

| o_orderstatus | n | all_F | all_O | mixed |
|---|---|---|---|---|
| F | 729413 | 729413 | 0 | 0 |
| O | 732044 | 0 | 732044 | 0 |
| P | 38543 | 0 | 0 | 38543 |

### Reconciliation: o_totalprice vs sum(ext*(1+tax)*(1-disc))

```sql
WITH s AS (SELECT l_orderkey,sum(l_extendedprice) ext,sum(l_extendedprice*(1-l_discount)) net,sum(l_extendedprice*(1-l_discount)*(1+l_tax)) gross FROM lineitem GROUP BY 1)
SELECT count(*) orders,
 sum((abs(o_totalprice-ext)<=0.01)::int) match_ext_sum,
 sum((abs(o_totalprice-net)<=0.01)::int) match_net,
 sum((abs(o_totalprice-gross)<=0.01)::int) match_gross_pm1c,
 sum((abs(o_totalprice-gross)<=0.05)::int) match_gross_pm5c,
 sum((abs(o_totalprice-gross)>0.05)::int) mismatch_gross_gt5c,
 max(abs(o_totalprice-gross)) max_abs_diff_gross,
 sum(o_totalprice) total_o, sum(gross) total_gross, sum(ext) total_ext, sum(net) total_net
FROM orders o JOIN s ON s.l_orderkey=o.o_orderkey
```

| orders | match_ext_sum | match_net | match_gross_pm1c | match_gross_pm5c | mismatch_gross_gt5c | max_abs_diff_gross | total_o | total_gross | total_ext | total_net |
|---|---|---|---|---|---|---|---|---|---|---|
| 1500000 | 2160 | 25595 | 169350 | 1152063 | 347937 | 0.109294 | 226829306447.46 | 226829357828.867781 | 229577310901.20 | 218102223885.0001 |

### Lineitem extendedprice vs quantity*retailprice

```sql
SELECT count(*) n,sum((l_extendedprice=l_quantity*p_retailprice)::int) exact,sum((abs(l_extendedprice-l_quantity*p_retailprice)>0.005)::int) off FROM lineitem JOIN part ON p_partkey=l_partkey
```

| n | exact | off |
|---|---|---|
| 6001215 | 6001215 | 0 |

### Supply cost: lineitem has no cost column; partsupp match + margin

```sql
SELECT count(*) lines,sum((ps.ps_partkey IS NOT NULL)::int) matched, count(*)-count(ps.ps_partkey) unmatched,
 sum(l_extendedprice) ext, sum(l_quantity*ps_supplycost) cogs, sum(l_extendedprice*(1-l_discount)) net_rev,
 sum(l_extendedprice*(1-l_discount)-l_quantity*ps_supplycost) margin,
 sum((l_quantity*ps_supplycost>l_extendedprice*(1-l_discount))::int) lines_negative_margin,
 sum((l_quantity*ps_supplycost>l_extendedprice)::int) lines_cost_gt_gross
FROM lineitem l LEFT JOIN partsupp ps ON ps.ps_partkey=l.l_partkey AND ps.ps_suppkey=l.l_suppkey
```

| lines | matched | unmatched | ext | cogs | net_rev | margin | lines_negative_margin | lines_cost_gt_gross |
|---|---|---|---|---|---|---|---|---|
| 6001215 | 6001215 | 0 | 229577310901.20 | 76587390310.9300 | 218102223885.0001 | 141514833574.0701 | 20201 | 5081 |

### Fan-out check: partsupp join on partkey only vs composite

```sql
SELECT (SELECT count(*) FROM lineitem l JOIN partsupp ps ON ps.ps_partkey=l.l_partkey) partkey_only_rows,
       (SELECT count(*) FROM lineitem l JOIN partsupp ps ON ps.ps_partkey=l.l_partkey AND ps.ps_suppkey=l.l_suppkey) composite_rows,
       (SELECT count(*) FROM lineitem) lineitem_rows
```

| partkey_only_rows | composite_rows | lineitem_rows |
|---|---|---|
| 24004860 | 6001215 | 6001215 |

### Part retailprice vs supplycost

```sql
SELECT sum((ps_supplycost>p_retailprice)::int) cost_gt_retail,count(*) n,avg(ps_supplycost/p_retailprice) avg_ratio,min(ps_supplycost/p_retailprice),max(ps_supplycost/p_retailprice) FROM partsupp JOIN part ON p_partkey=ps_partkey
```

| cost_gt_retail | n | avg_ratio | min((ps_supplycost / p_retailprice)) | max((ps_supplycost / p_retailprice)) |
|---|---|---|---|---|
| 679 | 800000 | 0.34767866298774897 | 0.00048675167953426057 | 1.1053650442477876 |

### Revenue per year (orderdate year, via lineitem net)

```sql
SELECT year(o_orderdate) y,count(DISTINCT o_orderkey) orders,count(*) lines,sum(l_extendedprice) gross,sum(l_extendedprice*(1-l_discount)) net,sum(l_extendedprice*(1-l_discount)*(1+l_tax)) net_with_tax FROM lineitem JOIN orders ON o_orderkey=l_orderkey GROUP BY 1 ORDER BY 1
```

| y | orders | lines | gross | net | net_with_tax |
|---|---|---|---|---|---|
| 1992 | 227089 | 907994 | 34746973652.76 | 33009798587.5177 | 34330681824.397864 |
| 1993 | 226645 | 908238 | 34759913936.58 | 33020611207.2674 | 34340417860.432235 |
| 1994 | 227597 | 910519 | 34830676433.61 | 33093172473.7938 | 34416376847.498020 |
| 1995 | 228637 | 913927 | 34964401999.53 | 33216895045.8295 | 34546141007.496661 |
| 1996 | 228626 | 915491 | 35028937025.69 | 33278527983.6914 | 34609372597.150165 |
| 1997 | 227783 | 910019 | 34790050226.37 | 33049396500.2864 | 34373641209.131057 |
| 1998 | 133623 | 535027 | 20456357626.66 | 19433822086.6139 | 20212726482.761779 |

### Orders in last 2 months / open-order share by order month (tail)

```sql
SELECT date_trunc('month',o_orderdate) m,count(*) n,sum((o_orderstatus='O')::int) open_orders,sum((o_orderstatus='P')::int) partial FROM orders GROUP BY 1 ORDER BY 1 DESC LIMIT 8
```

| m | n | open_orders | partial |
|---|---|---|---|
| 1998-08-01 00:00:00 | 1199 | 1199 | 0 |
| 1998-07-01 00:00:00 | 19373 | 19373 | 0 |
| 1998-06-01 00:00:00 | 18590 | 18590 | 0 |
| 1998-05-01 00:00:00 | 19432 | 19432 | 0 |
| 1998-04-01 00:00:00 | 18677 | 18677 | 0 |
| 1998-03-01 00:00:00 | 19462 | 19462 | 0 |
| 1998-02-01 00:00:00 | 17510 | 17510 | 0 |
| 1998-01-01 00:00:00 | 19380 | 19380 | 0 |

### Customers: nation/region distribution & unused-customer share

```sql
SELECT r_name,count(*) customers FROM customer JOIN nation ON n_nationkey=c_nationkey JOIN region ON r_regionkey=n_regionkey GROUP BY 1 ORDER BY 1
```

| r_name | customers |
|---|---|
| AFRICA | 29764 |
| AMERICA | 29952 |
| ASIA | 30183 |
| EUROPE | 30197 |
| MIDDLE EAST | 29904 |

### Customer cust key mod 3 (orders missing)

```sql
SELECT count(*) customers_no_orders,sum((c_custkey%3=0)::int) key_mod3_zero FROM customer WHERE c_custkey NOT IN (SELECT o_custkey FROM orders)
```

| customers_no_orders | key_mod3_zero |
|---|---|
| 50004 | 50000 |

### Cross-nation: customer nation vs supplier nation of lines

```sql
SELECT sum((c.c_nationkey=s.s_nationkey)::int) same_nation,count(*) lines FROM lineitem l JOIN orders o ON o_orderkey=l_orderkey JOIN customer c ON c_custkey=o_custkey JOIN supplier s ON s_suppkey=l_suppkey
```

| same_nation | lines |
|---|---|
| 239917 | 6001215 |

### Orderkey sparsity

```sql
SELECT min(o_orderkey),max(o_orderkey),count(*), count(DISTINCT o_orderkey % 32) mods FROM orders
```

| min(o_orderkey) | max(o_orderkey) | count_star() | mods |
|---|---|---|---|
| 1 | 6000000 | 1500000 | 8 |
