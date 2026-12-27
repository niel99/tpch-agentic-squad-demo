# stg_tpch (staging)

> **Product:** `stg_tpch` | **Version:** `1.0.0` | **Status:** `current` (see `store/registry.json` for the live status) | **Layer:** staging
> **Built at:** 2026-12-25T04:40:25Z | **Tests:** 10 run, all passed at build | **SHA-256:** `b7e2715a26d36c6d...`
> **Upstream (pinned):** none (raw `tpch_sf1.duckdb`, read-only, static)
> **File:** `data_products/store/staging/stg_tpch/v1.0.0/stg_tpch.duckdb` (read-only, immutable). Objects live in schema(s): `staging`.
> **Read it:** `dp.connect('stg_tpch', '1.0.0')` (pinned) or `dp.connect('stg_tpch')` (current). Default catalog is this file, so `staging.<table>` works unqualified; upstream pins are attached read-only as `up_<product>`.
> **Build:** `python3 data_products/dp.py build stg_tpch <new_version>` (SQL: `sql/10_staging.sql`; tests: `tests/stg_tpch.sql`). Refresh = build a NEW version; v1.0.0 is never rebuilt in place.
> **Migration note:** v1.0.0 is the content of the legacy `finance.duckdb` snapshot (DEPRECATED, kept for audit) re-built into the versioned store. Table content is identical (row counts equal; EXCEPT-compared; only floating-point noise in DOUBLE columns such as `hhi_of_dimension_year`). Objects that were VIEWS in `finance.duckdb` are materialised TABLES here (a view cannot span separately versioned files). Statements below that mention `finance.duckdb`, `run_all.py` rebuilds or `core.`/`staging.` schema qualifiers describe the legacy layout; for upstream tables in v1.0.0 use the `up_<product>` alias, and see `contracts/VERSIONING.md`.
> **Row counts (v1.0.0):**
  - `staging.stg_customer`: 150,000
  - `staging.stg_lineitem`: 6,001,215
  - `staging.stg_nation`: 25
  - `staging.stg_orders`: 1,500,000
  - `staging.stg_part`: 200,000
  - `staging.stg_partsupp`: 800,000
  - `staging.stg_region`: 5
  - `staging.stg_supplier`: 10,000

### Changelog
| Version | Date | Type | Notes |
|---|---|---|---|
| 1.0.0 | 2026-12-25 | initial | Baseline in the versioned store, migrated from legacy `finance.duckdb`; 10 tests pass; views materialised as tables. |
| 1.0.0-doc | 2026-12-25 | documentation | documentation correction, no data or schema change; v1.0.0 artifact unchanged |

- **Purpose:** typed, renamed 1:1 copies of the 8 raw TPC-H tables; the only layer that reads raw. No filtering, no business logic.
- **Grain / PK:** `stg_region` region_key; `stg_nation` nation_key; `stg_supplier` supplier_key; `stg_customer` customer_key; `stg_part` part_key; `stg_partsupp` (part_key, supplier_key); `stg_orders` order_key; `stg_lineitem` (order_key, line_number). Uniqueness of every key is tested on raw (tests/stg_tpch.sql); the raw DB declares no keys.
- **Columns:** raw column names without the table prefix; money/rates `DECIMAL(15,2)`, keys `BIGINT`/`INTEGER`, dates `DATE`, text `VARCHAR`. See `sql/10_staging.sql` for the exact mapping.
- **Owner:** platform squad (`platform-engineer`). **Refresh:** new version on demand; raw is static.
- **Tests (10):** row counts equal raw, raw PK uniqueness, referential integrity (no orphans), composite (part,supplier) join to partsupp does not fan out (6,001,215) while part-key-only would (24,004,860).
- **Caveats:** copies raw faithfully, including quirks; nothing is cleaned here.


## Column types and nullability (generated from DESCRIBE on the published stg_tpch v1.0.0 store file)

- Nullable = DESCRIBE `null` flag (CTAS columns carry no NOT NULL constraints, so this is YES everywhere); **Observed NULLs** = actual NULL count in v1.0.0, the useful signal.

### staging.stg_customer (150,000 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| customer_key | BIGINT | YES | 0 |
| customer_name | VARCHAR | YES | 0 |
| nation_key | INTEGER | YES | 0 |
| customer_acctbal | DECIMAL(15,2) | YES | 0 |
| market_segment | VARCHAR | YES | 0 |

### staging.stg_lineitem (6,001,215 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| order_key | BIGINT | YES | 0 |
| line_number | BIGINT | YES | 0 |
| part_key | BIGINT | YES | 0 |
| supplier_key | BIGINT | YES | 0 |
| quantity | DECIMAL(15,2) | YES | 0 |
| extended_price | DECIMAL(15,2) | YES | 0 |
| discount_rate | DECIMAL(15,2) | YES | 0 |
| tax_rate | DECIMAL(15,2) | YES | 0 |
| return_flag | VARCHAR | YES | 0 |
| line_status | VARCHAR | YES | 0 |
| ship_date | DATE | YES | 0 |
| commit_date | DATE | YES | 0 |
| receipt_date | DATE | YES | 0 |
| ship_instruct | VARCHAR | YES | 0 |
| ship_mode | VARCHAR | YES | 0 |

### staging.stg_nation (25 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| nation_key | INTEGER | YES | 0 |
| nation_name | VARCHAR | YES | 0 |
| region_key | INTEGER | YES | 0 |

### staging.stg_orders (1,500,000 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| order_key | BIGINT | YES | 0 |
| customer_key | BIGINT | YES | 0 |
| order_status | VARCHAR | YES | 0 |
| order_total_price | DECIMAL(15,2) | YES | 0 |
| order_date | DATE | YES | 0 |
| order_priority | VARCHAR | YES | 0 |

### staging.stg_part (200,000 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| part_key | BIGINT | YES | 0 |
| part_name | VARCHAR | YES | 0 |
| mfgr | VARCHAR | YES | 0 |
| brand | VARCHAR | YES | 0 |
| part_type | VARCHAR | YES | 0 |
| part_size | INTEGER | YES | 0 |
| container | VARCHAR | YES | 0 |
| retail_price | DECIMAL(15,2) | YES | 0 |

### staging.stg_partsupp (800,000 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| part_key | BIGINT | YES | 0 |
| supplier_key | BIGINT | YES | 0 |
| avail_qty | BIGINT | YES | 0 |
| supply_cost_unit | DECIMAL(15,2) | YES | 0 |

### staging.stg_region (5 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| region_key | INTEGER | YES | 0 |
| region_name | VARCHAR | YES | 0 |

### staging.stg_supplier (10,000 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| supplier_key | BIGINT | YES | 0 |
| supplier_name | VARCHAR | YES | 0 |
| nation_key | INTEGER | YES | 0 |
| supplier_acctbal | DECIMAL(15,2) | YES | 0 |


## Versioning rules
- Version = MAJOR.MINOR.PATCH, one immutable file per version (`store/<layer>/<product>/v<version>/<product>.duckdb`). A published version is never edited, rebuilt in place or deleted; any change is a new version.
- **MAJOR**: breaking change (column removed/renamed/retyped, grain, key or business-definition change). The previous MAJOR stays readable until deprecated; consumers migrate on their own schedule.
- **MINOR**: additive (new columns, new companion tables, new data) with all existing columns and meanings unchanged.
- **PATCH**: fix or rebuild with an identical schema.
- Status lifecycle: `published` -> `current` (explicit `promote` after tests pass) -> `deprecated` (still readable, consumers told to move; at least one MAJOR/MINOR successor must be current first) -> `withdrawn` (not resolvable by default, e.g. wrong numbers; file kept for audit).
- Deprecation policy: a version is deprecated only after its successor is `current`; deprecated versions are kept for at least one full reporting cycle and are never deleted by the data engineering team without the owners' sign-off.
- Upstream dependencies are pinned per version. A new upstream version changes nothing here until this product is rebuilt against it as a new version.
- Consumers: `dp.connect('stg_tpch', '<version>')` to pin, or `'current'` to follow the pointer. Full scheme: `contracts/VERSIONING.md`.
