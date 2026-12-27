# Finance Data Products: Requirements Index

Source: `tpch_sf1.duckdb` (see `docs/raw_schema.md`). **The data is synthetic** (TPC-H); magnitudes and patterns are not real business signals.

## Priority order
| # | Product | One-line rationale |
|---|---|---|
| 1 | [sales_margin_pnl](sales_margin_pnl.md) | Core revenue/net revenue/gross margin trend; every other product reconciles to it |
| 2 | [customer_revenue_concentration](customer_revenue_concentration.md) | Segment/nation/customer concentration and account-balance exposure |
| 3 | [order_backlog](order_backlog.md) | Open/partial orders = future revenue and cash timing |

## Shared definitions (all products must use these)
- **Line gross revenue** = `l_extendedprice`.
- **Line net revenue** (headline "revenue") = `l_extendedprice * (1 - l_discount)`.
- **Line tax** = `l_extendedprice * (1 - l_discount) * l_tax`. Tax is a pass-through liability, **not** revenue; "gross incl. tax" is shown only as a separate column.
- **Line supply cost** = `l_quantity * ps_supplycost`, joined on (`l_partkey`,`l_suppkey`) to `partsupp`. ASSUMPTION: `ps_supplycost` is the current unit cost, applied to historical lines (no cost history exists).
- **Line gross margin** = net revenue - supply cost; **margin %** = margin / net revenue (null-safe division).
- **Period** = `o_orderdate` (order-date basis) unless the product says otherwise (ship-date basis for shipped-revenue). Every metric must state its date basis in its column name or doc.
- **Returned** = `l_returnflag = 'R'`. **Open line** = `l_linestatus = 'O'`; **closed** = `'F'`. No ship-date cutoff is assumed.
- Currency is unspecified; label as "currency units". Rounding: keep DECIMAL(15,2) or wider; round only at presentation.

## Feasibility findings (read-only checks)
- Orders 1992-01-01 to 1998-08-02; ship dates to 1998-12-01; receipt dates to 1998-12-31 (7 full years + partial 1998).
- Every lineitem joins to partsupp (0 orphans): supply-cost attribution is complete. 6,001,215 lines.
- Total net revenue 218.10bn; supply cost 76.59bn; gross margin 141.51bn (**64.9%**; unrealistically high, an artifact of synthetic cost vs. retail price).
- 20,201 lines have negative margin (net revenue < supply cost).
- Return flags (lines / net revenue): A 1.48M / 53.8bn; R 1.48M / 53.7bn (24.6%); N 3.04M / 110.6bn. Note N/F (38,854 lines) exists: not-returned lines already closed.
- `o_totalprice` does **not** reconcile to sum of line `ext*(1-disc)*(1+tax)` for ~1.33M of 1.5M orders (differences beyond 0.01). Do not use `o_totalprice` for revenue; use lineitem. Reconciliation of the two is an open data-quality item.
- Orders by status: F 729,413; O 732,044; P 38,543. 99,996 of 150,000 customers have orders; 13,692 customers have negative `c_acctbal`.
- Sum of `ps_availqty*ps_supplycost` = 2.00tn (very large vs. revenue; synthetic).
- 3.79M lines have commitdate < receiptdate (63% late).

## Global assumptions
1. Revenue recognized on order-date basis by default; ship-date basis offered where noted.
2. Returned lines stay in gross/net revenue; returns are shown only as a separate deduction column in the P&L ("after returns"), not as a standalone product.
3. No FX, no cost history, no payment data: **receivables/AR cannot be computed**. "Exposure" uses `c_acctbal` and open-order value as proxies only.
