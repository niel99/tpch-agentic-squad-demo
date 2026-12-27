# Raw Schema: TPC-H (SF 1)

Database file: `tpch_sf1.duckdb` (about 267 MB), generated with:

```sql
INSTALL tpch; LOAD tpch; CALL dbgen(sf = 1);
```

TPC-H models a wholesale supplier. Customers place orders, each order has line items, and each line item is a part bought from a supplier. All column types below were read from the database with `DESCRIBE`.

## Overview

| Table | Rows | Role | Primary key |
|---|---|---|---|
| `region` | 5 | Dimension | `r_regionkey` |
| `nation` | 25 | Dimension | `n_nationkey` |
| `supplier` | 10,000 | Dimension | `s_suppkey` |
| `customer` | 150,000 | Dimension | `c_custkey` |
| `part` | 200,000 | Dimension | `p_partkey` |
| `partsupp` | 800,000 | Bridge (part x supplier) | (`ps_partkey`, `ps_suppkey`) |
| `orders` | 1,500,000 | Fact (header) | `o_orderkey` |
| `lineitem` | 6,001,215 | Fact (detail) | (`l_orderkey`, `l_linenumber`) |

**Note:** DuckDB's generator creates no PRIMARY KEY or FOREIGN KEY constraints, and no column is declared nullable. The keys and relationships in this document are logical only, and the database does not enforce them.

## Relationships

```
region ─< nation ─< supplier ─< partsupp >─ part
              └──< customer ─< orders ─< lineitem >─ (partsupp: part + supplier)
```

| Child column | Parent column | Cardinality |
|---|---|---|
| `nation.n_regionkey` | `region.r_regionkey` | many to one |
| `supplier.s_nationkey` | `nation.n_nationkey` | many to one |
| `customer.c_nationkey` | `nation.n_nationkey` | many to one |
| `partsupp.ps_partkey` | `part.p_partkey` | many to one (4 suppliers per part) |
| `partsupp.ps_suppkey` | `supplier.s_suppkey` | many to one |
| `orders.o_custkey` | `customer.c_custkey` | many to one |
| `lineitem.l_orderkey` | `orders.o_orderkey` | many to one (about 4 lines per order) |
| `lineitem.l_partkey`, `lineitem.l_suppkey` | `partsupp.ps_partkey`, `partsupp.ps_suppkey` | many to one (composite) |

Column names carry a table prefix (`r_`, `n_`, `s_`, `c_`, `p_`, `ps_`, `o_`, `l_`), so they do not collide in joins.

## Tables

### region (5 rows)
The world regions: Africa, America, Asia, Europe, Middle East.

| Column | Type | Description |
|---|---|---|
| `r_regionkey` | INTEGER | Primary key |
| `r_name` | VARCHAR | Region name |
| `r_comment` | VARCHAR | Free-text comment |

### nation (25 rows)

| Column | Type | Description |
|---|---|---|
| `n_nationkey` | INTEGER | Primary key |
| `n_name` | VARCHAR | Nation name |
| `n_regionkey` | INTEGER | FK to `region.r_regionkey` |
| `n_comment` | VARCHAR | Free-text comment |

### supplier (10,000 rows)
Companies that supply parts.

| Column | Type | Description |
|---|---|---|
| `s_suppkey` | BIGINT | Primary key |
| `s_name` | VARCHAR | Supplier name (`Supplier#000000001` style) |
| `s_address` | VARCHAR | Street address |
| `s_nationkey` | INTEGER | FK to `nation.n_nationkey` |
| `s_phone` | VARCHAR | Phone number |
| `s_acctbal` | DECIMAL(15,2) | Account balance |
| `s_comment` | VARCHAR | Free-text comment |

### customer (150,000 rows)
Buyers who place orders.

| Column | Type | Description |
|---|---|---|
| `c_custkey` | BIGINT | Primary key |
| `c_name` | VARCHAR | Customer name (`Customer#000000001` style) |
| `c_address` | VARCHAR | Street address |
| `c_nationkey` | INTEGER | FK to `nation.n_nationkey` |
| `c_phone` | VARCHAR | Phone number |
| `c_acctbal` | DECIMAL(15,2) | Account balance |
| `c_mktsegment` | VARCHAR | Market segment (AUTOMOBILE, BUILDING, FURNITURE, HOUSEHOLD, MACHINERY) |
| `c_comment` | VARCHAR | Free-text comment |

### part (200,000 rows)
The product catalogue.

| Column | Type | Description |
|---|---|---|
| `p_partkey` | BIGINT | Primary key |
| `p_name` | VARCHAR | Part name, built from several colour words |
| `p_mfgr` | VARCHAR | Manufacturer (`Manufacturer#1` to `#5`) |
| `p_brand` | VARCHAR | Brand (`Brand#11` to `#55`) |
| `p_type` | VARCHAR | Type, such as `STANDARD ANODIZED TIN` |
| `p_size` | INTEGER | Size (1 to 50) |
| `p_container` | VARCHAR | Container, such as `SM CASE` or `LG BOX` |
| `p_retailprice` | DECIMAL(15,2) | Retail price |
| `p_comment` | VARCHAR | Free-text comment |

### partsupp (800,000 rows)
Which supplier sells which part, with stock and cost. Each part has 4 suppliers.

| Column | Type | Description |
|---|---|---|
| `ps_partkey` | BIGINT | FK to `part.p_partkey` (part of the composite key) |
| `ps_suppkey` | BIGINT | FK to `supplier.s_suppkey` (part of the composite key) |
| `ps_availqty` | BIGINT | Quantity available |
| `ps_supplycost` | DECIMAL(15,2) | Cost of the part from this supplier |
| `ps_comment` | VARCHAR | Free-text comment |

### orders (1,500,000 rows)
One row per order (the header).

| Column | Type | Description |
|---|---|---|
| `o_orderkey` | BIGINT | Primary key (sparse, not contiguous) |
| `o_custkey` | BIGINT | FK to `customer.c_custkey` |
| `o_orderstatus` | VARCHAR | `F` fulfilled, `O` open, `P` partial |
| `o_totalprice` | DECIMAL(15,2) | Total price of the order |
| `o_orderdate` | DATE | Order date |
| `o_orderpriority` | VARCHAR | `1-URGENT`, `2-HIGH`, `3-MEDIUM`, `4-NOT SPECIFIED`, `5-LOW` |
| `o_clerk` | VARCHAR | Clerk who handled the order |
| `o_shippriority` | INTEGER | Ship priority (always 0 in generated data) |
| `o_comment` | VARCHAR | Free-text comment |

### lineitem (6,001,215 rows)
One row per line of an order. This is the largest table.

| Column | Type | Description |
|---|---|---|
| `l_orderkey` | BIGINT | FK to `orders.o_orderkey` (part of the composite key) |
| `l_partkey` | BIGINT | FK to `part` (via `partsupp`) |
| `l_suppkey` | BIGINT | FK to `supplier` (via `partsupp`) |
| `l_linenumber` | BIGINT | Line number within the order (part of the composite key) |
| `l_quantity` | DECIMAL(15,2) | Quantity ordered |
| `l_extendedprice` | DECIMAL(15,2) | Quantity times the part's retail price |
| `l_discount` | DECIMAL(15,2) | Discount fraction (0.00 to 0.10) |
| `l_tax` | DECIMAL(15,2) | Tax fraction (0.00 to 0.08) |
| `l_returnflag` | VARCHAR | `R` returned, `A` accepted, `N` not yet shipped |
| `l_linestatus` | VARCHAR | `O` open, `F` fulfilled |
| `l_shipdate` | DATE | Ship date |
| `l_commitdate` | DATE | Date committed to the customer |
| `l_receiptdate` | DATE | Receipt date |
| `l_shipinstruct` | VARCHAR | `DELIVER IN PERSON`, `COLLECT COD`, `NONE`, `TAKE BACK RETURN` |
| `l_shipmode` | VARCHAR | `AIR`, `FOB`, `MAIL`, `RAIL`, `REG AIR`, `SHIP`, `TRUCK` |
| `l_comment` | VARCHAR | Free-text comment |

## Notes
- The data is synthetic. The `*_comment` columns are random text.
- Money columns use `DECIMAL(15,2)`. Discount and tax are stored as fractions, so a 5% discount is `0.05`.
- Revenue per line is usually computed as `l_extendedprice * (1 - l_discount)`.
- `CALL tpch_queries()` lists the 22 standard benchmark queries. `PRAGMA tpch(N)` runs query N.
