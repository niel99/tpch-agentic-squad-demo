# Finance data products: documentation index

Source data: TPC-H SF1 (`tpch_sf1.duckdb`), which is **synthetic**. Data products live in a **versioned, immutable store** (`data_products/store/`, one read-only DuckDB file per product version, pointers in `store/registry.json`, access through `data_products/dp.py`; see [versioning_guide.md](versioning_guide.md)). The old single file `data_products/finance.duckdb` is DEPRECATED (read-only, audit only). All statements in these docs were verified against the database by the data analyst (see `data_products/analysis/validation.md`).

| Document | Read it if you want to... |
|---|---|
| [design_note.md](../design_note.md) | start here: the design in plain language, the reasons behind it, trade-offs and limits |
| [raw_schema.md](raw_schema.md) | understand the raw TPC-H tables |
| [versioning_guide.md](versioning_guide.md) | read a product version safely (pin or follow `current`), or rebuild a table without affecting others |
| [data_products_catalog.md](data_products_catalog.md) | find a product, its version, file location, grain, key columns, example queries |
| [kpi_definitions.md](kpi_definitions.md) | know exactly how net revenue, cost, margin, backlog etc. are computed |
| [lineage_and_architecture.md](lineage_and_architecture.md) | see the layers (staging, core, marts), the versioned store and registry, rebuild a product, trace lineage |
| [data_quality_and_limitations.md](data_quality_and_limitations.md) | know what is tested, what was validated, and what finance should not conclude |

Related project files (source of truth, not duplicated here):
- Requirements: `data_products/requirements/` (start with `README.md` there)
- Contracts: `data_products/contracts/` (one per product incl. `stg_tpch.md` and `core_fact_order_line.md`; each has a version header, changelog and a column types/nullability section; scheme in `contracts/VERSIONING.md`)
- SQL: `data_products/sql/`; tests: `data_products/tests/` (one file per product, e.g. `tests/sales_margin_pnl.sql`, plus `tests/core_fact_order_line_totalprice.sql`; `tests/legacy/` holds the numbered files of the deprecated single-file build as history only; concurrency tests in `tests/concurrency/`)
- Raw profile: `data_products/analysis/profile.md`; validation: `data_products/analysis/validation.md`

## Three finance products at a glance (all v1.0.0, status current)
| Product | Question it answers | Headline (verified) |
|---|---|---|
| `marts.sales_margin_pnl` | What did we sell, at what estimated cost and margin? | Net revenue 218.10bn, estimated margin 141.51bn (64.9%) |
| `marts.customer_revenue_*` | How concentrated is revenue, who carries balance risk? | Essentially flat: top 10 customers = 0.028% of revenue |
| `marts.order_backlog*` | How much is in open orders? | 109.19bn open = 5.51bn `pre_cutoff` (genuine, 0-120 days old) + 103.68bn `post_cutoff_artifact`; always quote both. Pre-cutoff only = 2.53% of net revenue (`pre_cutoff_backlog_share`) |

## Two ops products (OUTSIDE the original finance scope)
Added by a separate session for an Operations Manager, not requested by the finance analyst: `ops.delivery_performance` (+ `supplier_delivery_scorecard`) in product `ops_delivery_performance`, and `ops.inventory_supply_coverage` (+ `_supplier`) in product `ops_inventory_supply_coverage`. Data validated against raw (see `validation.md` round 3); requirements and an earlier validation are in `data_products/requirements/ops_*.md` (start with `ops_README.md`) and [ops_validation.md](ops_validation.md) (written against the legacy file).

Rounding policy: every mart stores full precision (money DECIMAL, ratios DOUBLE). Round only when presenting (for example bn with 2 decimals, percentages with 1 to 3 decimals); never round inside a query that is then summed or divided.

Read [data_quality_and_limitations.md](data_quality_and_limitations.md) before quoting any number externally. `validation.md` holds round 3 (versioned store re-validated independently from raw: no FAIL, a few documentation concerns) above the earlier round-2 record.
