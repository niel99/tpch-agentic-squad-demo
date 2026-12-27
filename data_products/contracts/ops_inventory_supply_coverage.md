# ops.inventory_supply_coverage (and ops.inventory_supply_coverage_supplier)

> **Product:** `ops_inventory_supply_coverage` | **Version:** `1.1.0` | **Status:** `current` (promoted from 1.0.0 on 2026-12-25; see `store/registry.json` for the live status) | **Layer:** marts
> **Built at:** 2026-12-25T05:22:39Z | **Tests:** 14 run, all passed at build | **SHA-256:** `34f1044aba6a8eb5...` (v1.0.0: `553102571185e144...`)
> **Upstream (pinned):** `core_fact_order_line` v1.0.0 (raw read-only for tests only)
> **File:** `data_products/store/marts/ops_inventory_supply_coverage/v1.1.0/ops_inventory_supply_coverage.duckdb` (read-only, immutable; v1.0.0 file unchanged beside it). Objects live in schema(s): `ops`.
> **Read it:** `dp.connect('ops_inventory_supply_coverage', '1.1.0')` (pinned; use '1.0.0' for the previous schema) or `dp.connect('ops_inventory_supply_coverage')` (current). Default catalog is this file, so `ops.<table>` works unqualified; upstream pins are attached read-only as `up_<product>`.
> **Build:** `python3 data_products/dp.py build ops_inventory_supply_coverage <new_version>` (SQL: `sql/92_mart_ops_inventory_supply_coverage.sql`; tests: `tests/ops_inventory_supply_coverage.sql`). Refresh = build a NEW version; published versions are never rebuilt in place.
> **Migration note:** v1.0.0 is the content of the legacy `finance.duckdb` snapshot (DEPRECATED, kept for audit) re-built into the versioned store. Table content is identical (row counts equal; EXCEPT-compared; only floating-point noise in DOUBLE columns such as `hhi_of_dimension_year`). Objects that were VIEWS in `finance.duckdb` are materialised TABLES here (a view cannot span separately versioned files). Statements below that mention `finance.duckdb`, `run_all.py` rebuilds or `core.`/`staging.` schema qualifiers describe the legacy layout; for upstream tables in v1.0.0 use the `up_<product>` alias, and see `contracts/VERSIONING.md`.
> **Row counts (v1.1.0; identical in v1.0.0):**
  - `ops.inventory_supply_coverage`: 800,000
  - `ops.inventory_supply_coverage_supplier`: 10,000

### Changelog
| Version | Date | Type | Notes |
|---|---|---|---|
| 1.0.0 | 2026-12-25 | initial | Baseline in the versioned store, migrated from legacy `finance.duckdb`; 12 tests pass; views materialised as tables. |
| 1.0.0-doc | 2026-12-25 | documentation | documentation correction, no data or schema change; v1.0.0 artifact unchanged |
| 1.1.0 | 2026-12-25 | MINOR (additive) | Added `days_of_cover_pctile` DOUBLE to `ops.inventory_supply_coverage` (last column). All 24 existing columns, flag definitions, the supplier table and the 800,000 rows are identical to 1.0.0 (EXCEPT compare 0 rows each way; supplier table identical). 14 tests pass (2 new for the percentile). Published, not promoted: `current` stays 1.0.0 until approval. |
| 1.1.0-doc | 2026-12-25 | documentation | Defect D1 fixed in text: overstock is 67.3% of pairs (538,603 / 800,000); 67.9% is the share of inventory VALUE (1,360.65bn / 2,003.61bn). Documented the 751 boundary pairs, the stock_risk driver and the non-discriminating overstock flag (analyst `docs/ops_validation.md`). No data change. |

- **Owner:** ops squad (`ops-data-engineer` builds; business owner and acceptance: `operations-manager`). **SQL:** `sql/92_mart_ops_inventory_supply_coverage.sql`. **Tests:** `tests/ops_inventory_supply_coverage.sql` (history: formerly `tests/05_ops.sql`, now in `tests/legacy/`).
- **Purpose:** days of demand covered by current stock per part x supplier; stock-risk, overstock, slow-moving and no-demand flags; inventory value.
- **Grain / PK:** part_key x supplier_key, 800,000 rows (all `core.dim_partsupp` pairs, including the 459 never sold).
- **Sources:** `core.dim_partsupp`, `dim_supplier`, `dim_part`, `fact_order_line` (aggregated to the pair first, so no fan-out), `core.ref_parameters`.

## Columns
part_key, supplier_key (PK); supplier_name, supplier_nation, supplier_region; part_name, brand, mfgr, part_type; `avail_qty` BIGINT (single snapshot, no date); `unit_cost` DECIMAL (estimated standard cost); `inventory_value` = avail_qty * unit_cost DECIMAL; `demand_units_window` (sum quantity, order_date in (max_order_date - 365, max_order_date]); `avg_daily_demand` = window / demand_window_days; `days_of_cover` = avail_qty / avg_daily_demand (NULL if no window demand); `open_demand_units` (sum quantity where is_open; 0 if none); `open_demand_coverage_ratio` (NULL if no open demand); `last_order_date`; `days_since_last_order` (to max_order_date); `lifetime_units_sold`; flags `stock_risk_flag` (open_demand_units > avail_qty OR days_of_cover < stock_risk_cover_days_threshold), `is_no_demand` (window demand = 0), `is_slow_moving` (never sold or days_since_last_order > slow_moving_days_threshold), `is_overstock` (days_of_cover > overstock_cover_days_threshold). Flags are never NULL.
- **New in 1.1.0:** `days_of_cover_pctile` DOUBLE, 0 to 1 = `percent_rank()` of `days_of_cover` ascending, computed only among the 543,283 pairs with non-NULL `days_of_cover` (higher = more cover relative to demand; 0 = least cover, 1 = most). **NULL handling:** NULL exactly when `days_of_cover` is NULL (the 256,717 pairs with no window demand, including the 459 never sold); those pairs are excluded from the ranking population and do not shift anyone's percentile. Ties share a percentile. Percentiles are over the whole table (not per supplier/part group). It is a relative ranking within this snapshot, not an absolute threshold. For no-demand pairs use `is_no_demand`/`is_slow_moving`. Not present in 1.0.0.

## Parameters (core.ref_parameters)
New: `stock_risk_cover_days_threshold` = 30, `overstock_cover_days_threshold` = 730. Existing: max_order_date, demand_window_days, slow_moving_days_threshold.

## ops.inventory_supply_coverage_supplier (table (materialised from a former view))
One row per supplier (10,000): pair_count, avail_qty, inventory_value, demand_units_window, open_demand_units, risk/no-demand/slow-moving/overstock pair counts and inventory values, `days_of_cover` (sum avail / (sum window demand / window days), a ratio of sums), `stock_risk_pair_share`.

## Verified results
800,000 pairs; sum(inventory_value) 2,003,609,409,006.92 (= raw sum of ps_availqty*ps_supplycost); lifetime units 153,078,795; open_demand_units = core open quantity; 459 never sold. Stock risk 7,631 pairs (open demand > stock: 7,631; cover < 30 days: 159, all already within the 7,631), value 244.3m. No-demand 256,717 pairs (642.8bn); slow-moving 255,966 (640.9bn); overstock 538,603 pairs = 67.3% of the 800,000 pairs (538,603 / 800,000; it is 99.1% of the 543,283 pairs with defined cover); its inventory value 1,360.65bn is 67.9% of total inventory VALUE (a different base; do not quote 67.9% as a share of pairs). days_of_cover median 45,512 days, p90 197,190.

## Caveats
- **Stock risk is driven by the 1995-06-17 open flag, not by window demand.** All 7,631 flagged pairs come from `open_demand_units > avail_qty`; the 30-day cover rule adds nothing (159 pairs, all already inside). `is_open` is ship_date > 1995-06-17, so open demand is mostly lifetime shipping history (76.6m open units vs 23.2m window units); 1,696 flagged pairs have zero window demand. Read `stock_risk_flag` as "historic open units exceed snapshot stock", not an operational shortage. Its semantics are unchanged in 1.1.0 (owner decision pending).
- Open demand uses `is_open` (`l_linestatus = 'O'`), which equals ship_date > 1995-06-17 on every line. 94.9% of open lines belong to orders dated after 1995-06-17 (a generator artifact; see order_backlog contract). "Open demand" therefore mostly means "lines shipping after 1995-06-17", not unfulfilled orders.
- Stock is far above demand (synthetic; median cover about 45,000 days), so the 730-day overstock flag marks two thirds of all pairs (99.1% of pairs with defined cover) and does not discriminate; any threshold from 1 to 10 years gives about the same answer. Use `days_of_cover_pctile` (1.1.0) to rank pairs, not the binary flag.
- Boundary: 751 pairs have last order exactly 365 days before max_order_date (1997-08-02). The window is (max-365, max], so that date is excluded: `is_no_demand` TRUE, but `is_slow_moving` needs days_since_last_order > 365, so FALSE. The two flags are therefore not nested (no_demand 256,717 vs slow_moving 255,966; 751 + 255,966 = 256,717). Unchanged in 1.1.0; the percentile and NULL cover treat these pairs like any no-demand pair.
- No stock movement, reorder points, location or lead time: cover is a demand-based proxy. Value = current cost x current snapshot (estimate); 2.0tn dwarfs revenue. avail_qty belongs to the supplier. The window ends at 1998-08-02, not today.
- Never sum ratios (days_of_cover, coverage ratios); recompute from summed numerators and denominators.

## Column types and nullability (generated from DESCRIBE on the published v1.0.0 store file; 1.1.0 adds one column, shown last)

- **Lineage:** raw (read-only) -> **staging** (`staging.stg_*`, typed/renamed 1:1 with raw; see column list in `core_fact_order_line.md`) -> core (`core.fact_order_line`, dims) -> this product.
- Nullable = DESCRIBE `null` flag (CTAS columns carry no NOT NULL constraints, so this is YES everywhere); **Observed NULLs** = actual NULL count in the current build, the useful signal.

### ops.inventory_supply_coverage (800,000 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| part_key | BIGINT | YES | 0 |
| supplier_key | BIGINT | YES | 0 |
| supplier_name | VARCHAR | YES | 0 |
| supplier_nation | VARCHAR | YES | 0 |
| supplier_region | VARCHAR | YES | 0 |
| part_name | VARCHAR | YES | 0 |
| brand | VARCHAR | YES | 0 |
| mfgr | VARCHAR | YES | 0 |
| part_type | VARCHAR | YES | 0 |
| avail_qty | BIGINT | YES | 0 |
| unit_cost | DECIMAL(15,2) | YES | 0 |
| inventory_value | DECIMAL(34,2) | YES | 0 |
| demand_units_window | DECIMAL(38,2) | YES | 0 |
| avg_daily_demand | DOUBLE | YES | 0 |
| days_of_cover | DOUBLE | YES | 256,717 |
| open_demand_units | DECIMAL(38,2) | YES | 0 |
| open_demand_coverage_ratio | DOUBLE | YES | 18,702 |
| last_order_date | DATE | YES | 459 |
| days_since_last_order | BIGINT | YES | 459 |
| lifetime_units_sold | DECIMAL(38,2) | YES | 0 |
| stock_risk_flag | BOOLEAN | YES | 0 |
| is_no_demand | BOOLEAN | YES | 0 |
| is_slow_moving | BOOLEAN | YES | 0 |
| is_overstock | BOOLEAN | YES | 0 |
| days_of_cover_pctile (new in 1.1.0) | DOUBLE | YES | 256,717 |

### ops.inventory_supply_coverage_supplier (10,000 rows)

| Column | Type | Nullable | Observed NULLs |
|---|---|---|---|
| supplier_key | BIGINT | YES | 0 |
| supplier_name | VARCHAR | YES | 0 |
| supplier_nation | VARCHAR | YES | 0 |
| supplier_region | VARCHAR | YES | 0 |
| pair_count | BIGINT | YES | 0 |
| avail_qty | HUGEINT | YES | 0 |
| inventory_value | DECIMAL(38,2) | YES | 0 |
| demand_units_window | DECIMAL(38,2) | YES | 0 |
| open_demand_units | DECIMAL(38,2) | YES | 0 |
| stock_risk_pairs | BIGINT | YES | 0 |
| stock_risk_inventory_value | DECIMAL(38,2) | YES | 4,603 |
| no_demand_pairs | BIGINT | YES | 0 |
| no_demand_inventory_value | DECIMAL(38,2) | YES | 0 |
| slow_moving_pairs | BIGINT | YES | 0 |
| slow_moving_inventory_value | DECIMAL(38,2) | YES | 0 |
| overstock_pairs | BIGINT | YES | 0 |
| overstock_inventory_value | DECIMAL(38,2) | YES | 0 |
| days_of_cover | DOUBLE | YES | 0 |
| stock_risk_pair_share | DOUBLE | YES | 0 |


## Versioning rules
- Version = MAJOR.MINOR.PATCH, one immutable file per version (`store/<layer>/<product>/v<version>/<product>.duckdb`). A published version is never edited, rebuilt in place or deleted; any change is a new version.
- **MAJOR**: breaking change (column removed/renamed/retyped, grain, key or business-definition change). The previous MAJOR stays readable until deprecated; consumers migrate on their own schedule.
- **MINOR**: additive (new columns, new companion tables, new data) with all existing columns and meanings unchanged.
- **PATCH**: fix or rebuild with an identical schema.
- Status lifecycle: `published` -> `current` (explicit `promote` after tests pass) -> `deprecated` (still readable, consumers told to move; at least one MAJOR/MINOR successor must be current first) -> `withdrawn` (not resolvable by default, e.g. wrong numbers; file kept for audit).
- Deprecation policy: a version is deprecated only after its successor is `current`; deprecated versions are kept for at least one full reporting cycle and are never deleted by the data engineering team without the owners' sign-off.
- Upstream dependencies are pinned per version. A new upstream version changes nothing here until this product is rebuilt against it as a new version.
- Consumers: `dp.connect('ops_inventory_supply_coverage', '<version>')` to pin, or `'current'` to follow the pointer. Full scheme: `contracts/VERSIONING.md`.
