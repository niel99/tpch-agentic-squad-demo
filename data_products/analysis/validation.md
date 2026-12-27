# Independent validation of the finance data products

This file has two parts. **Round 3 (below) re-validates the versioned v1.0.0 store.** The earlier "Round 2" text further down (re-validation after the engineer's fixes, run against the legacy `finance.duckdb`) is kept unchanged as the baseline that round 3 is compared with.

## Round 3: re-validation of the migrated versioned store (v1.0.0)

Validator: data-analyst. Method: every product was read through `dp.connect(<product>, '1.0.0', raw=True)` (read-only, pinned) and compared with the RAW tables (`tpch_sf1.duckdb`, read-only). Nothing under `data_products/store/` or `tpch_sf1.duckdb` was written; no build, publish or promote was run. The deprecated `finance.duckdb` was opened read-only only where a legacy comparison was asked for (H-series). The engineer's tests were read, not relied on as evidence.

Scope marker: the 2 ops products (`ops_delivery_performance`, `ops_inventory_supply_coverage`) were added by ANOTHER session OUTSIDE the original finance scope (3 finance products: sales_margin_pnl, customer_revenue_concentration, order_backlog). They are validated in 3.10 and marked as such.

Reproduce (all read-only; outputs next to the scripts):
| Script | Output | What |
|---|---|---|
| `validation_queries/harness.py` (repointed: dp.connect on every product, tables exposed under their original schema names) + the 6 round-2 check files | `out_pnl.txt`, `out_pnl_b.txt`, `out_customer.txt`, `out_backlog.txt`, `out_misc.txt`, `out_followup.txt` (previous round saved in `validation_queries/prev_round2_outputs/`) | all earlier checks re-run on the store |
| `validation_queries/round3_checks.py` | `out_round3.txt` | headline totals, materialised former views vs raw, new column |
| `validation_queries/round3_hhi_ops_checks.py`, `ops_overstock_check.py` | `out_round3_hhi_ops.txt` | HHI discrepancy, cohort, ops products |
| `validation_queries/store_contract_checks.py` (standalone, dp.connect) | `out_store_contracts.txt` | contract header vs registry, column types / NULL counts / row counts vs DESCRIBE |
Run, for example: `python3 .../validation_queries/harness.py .../validation_queries/round3_checks.py`.

### Round 3 verdicts

| # | Check | Result | Verdict |
|---|---|---|---|
| 3.1 | Headline totals identical to previous round (R1a-d, plus all six round-2 check files: row-for-row comparison of old vs new outputs) | net 218,102,223,885.0001; cost 76,587,390,310.93 (margin 141,514,833,574.0701); 6,001,215 lines; backlog pre_cutoff 5,511,383,449.626 / 151,615 lines, post_cutoff_artifact 103,678,208,447.846 / 2,853,383 lines; top decile of ordering customers 0.18376286 (own raw ranking at 10,000 customers: 0.18376286). All equal to raw. All 6 check files: 0 errors. Output differences are limited to the new column (3.3), the two new `ref_parameters` threshold columns, row/list ordering, and the object list (now views created by the harness) | PASS |
| 3.2 | Former views, now tables, vs raw (R2a-d, H1) | `sales_margin_pnl_month`: 80/80 months, max diff net 0.0000, lines 0, distinct orders 0. `sales_margin_pnl_year`: 7/7 years, diff 0. `order_fulfillment_by_cohort`: 81/81 order_month x scope rows, lines and closed lines diff 0, rate diff 0.0. `customer_revenue_total` (checked as well): 150,000 customers, net revenue diff 0.0000, orders diff 0. `ops.inventory_supply_coverage_supplier`: see 3.10 (O7). 0 views remain in any of the 7 store files (R2e) | PASS |
| 3.3 | New `order_status_summary.pre_cutoff_backlog_share` | 0.025269726 on all 3 rows (F/O/P); raw expectation (pre-cutoff open net revenue / total net revenue) = 0.025269726055301558, exact. `total_backlog_share` 0.5006349 unchanged | PASS. CONCERN (minor, design): it is a table-level constant repeated on each of the 3 status rows, so it must not be summed or read per status (same trap as `total_backlog_share`) |
| 3.4 | Contract headers vs `registry.json` (store_contract_checks.py, 203 PASS) | For all 7 products: header version 1.0.0; checksum prefix equals registry sha256; tests run equals registry `tests_run` (10 / 19 / 14 / 17 / 21 / 13 / 12) with `tests_passed` true; pinned upstreams equal registry (`stg_tpch` has none, `core_fact_order_line` pins stg_tpch 1.0.0, all five marts pin core_fact_order_line 1.0.0); file path equals registry `file`; header row counts equal registry row counts equal live `count(*)` for all 31 tables | PASS |
| 3.5 | Checksums | `dp.py verify`: 7/7 OK (sha256 recomputed from file; files not writable). Store files are mode 0444 | PASS |
| 3.6 | Column types in contracts vs DESCRIBE | All 31 documented tables: column names, order and types equal DESCRIBE; "Observed NULLs" equal a live NULL count per column; section row counts equal. Only gap: `stg_tpch.md` has no type sections (the 8 staging tables are documented in `core_fact_order_line.md`, which matched DESCRIBE of the stg_tpch file). | PASS, with CONCERN (minor, staging types live in another contract) |
| 3.7 | Rollup HHI differs vs legacy (H2, H2b, H2c, H3) | Rows differing: **145 rows, in 9 (dimension, year) groups** (each group repeats its HHI on every member row; the engineer's "9 rows" is the 9 groups). Max abs difference 5.55e-17, max relative 3.47e-16 (about 1 to 2 ULP, i.e. floating-point summation order). All other columns of the rollup are identical (EXCEPT both ways = 0 rows). Independent HHI from raw (sum of squared member shares, own query) vs store: max abs diff 2.8e-17; vs legacy: 5.6e-17. Neither build is systematically closer (store closer on 65 of 245 rows, legacy closer on 55, rest equal). | PASS: pure float noise. No value is "wrong": both equal the raw value within 1e-16; the store is not worse. Do not compare DOUBLE columns with `=`; use a tolerance |
| 3.8 | Isolation of pins (dp.py and registry read, no write) | see 3.9 | PASS |
| 3.9 | Concurrency suite `tests/concurrency/test_versioning.py` (read, NOT run) | see section below | PASS for (a)-(f) as stated, CONCERN on missing cases |
| 3.10 | OPS products (outside finance scope), vs raw | see section below | PASS (data); CONCERN (doc defects) |

### Isolation: can a downstream product silently see a newer upstream?
Read from `dp.py` and `registry.json`. Findings:
- Pins are written into the registry entry of the downstream VERSION at build time (`entry['upstream']`), resolved from the dependency's `current` pointer (or an explicit `--upstream dep=ver`). `promote` and `_set_status` only touch the `current` pointer and the status/timestamps of the promoted/deprecated version; nothing in the code rewrites another version's `upstream`. So a published mart v1.0.0 keeps pointing at core v1.0.0 after core v1.1.0 is published or promoted.
- `connect()` attaches upstreams read-only from the pins of the resolved version (verified live: `connect('order_backlog','1.0.0',raw=True)` attached `up_core_fact_order_line` = `.../core_fact_order_line/v1.0.0/...duckdb`, all attachments `readonly=True`; a CREATE on the product raised "Cannot execute statement of type CREATE"). The version is resolved once at connect time.
- Because all former views are materialised tables (3.2: 0 views in the store), a mart file contains no live reference to its upstream at all; the pin matters for lineage, `dp.py test` and rebuilds. A newer upstream therefore cannot leak into old mart data through a view.
- A new build only picks up a newer core when it is promoted to `current` (default) or when the builder passes `--upstream`; either way the choice is recorded. Untested/withdrawn upstreams are refused at build (`tests_passed`, withdrawn checks).
Limits (CONCERN, minor): (i) immutability is enforced by `chmod 0444` and the registry convention, and `verify` detects tampering after the fact; the directories are writable, so a user can still rename/delete/replace a file, and `registry.json` (mode 0644) can be edited by hand. (ii) `connect()` does not verify the checksum (only `build` and `promote` compare file size; `verify` is explicit). (iii) raw is not versioned: only its size and mtime are recorded, so `connect(raw=True)` and tests read whatever raw is on disk. Product data is unaffected (materialised), but the lineage claim "raw is static" is an assumption.

### Does the concurrency suite really test (a)-(f)?
Read-only assessment; the suite runs in a sandbox store (`data_products/.sandbox`, hard links to the real files) and also re-checks the real store checksums. Not executed here because it writes (to the sandbox, never to `store/`), as instructed.
| Case | Verdict | Why |
|---|---|---|
| (a) long read while a new version is built | genuine | a child process runs a heavy self-join loop for 12 s on mart v1.0.0 while another process builds v1.1.0 of the same product; the test asserts the time windows overlap, both exit 0, v1.0.0 sha256 equal before, after and registry, v1.1.0 registered and `current` unchanged |
| (b) overwrite refused | genuine, partly environment-dependent | rebuild of an existing number refused (API and CLI rc=2), read-write open and a write through `connect` fail, file hash unchanged. The read-write failure test accepts any exception and relies on file mode 0444 (would not hold for root). Delete/rename/replace of a file is not attempted |
| (c) new upstream does not alter downstream | genuine for pins, partly trivial for data | builds core v1.1.0 with a hostile change (net revenue x2, tests_passed false), shows mart v1.0.0 totals unchanged, still pinned to core 1.0.0 and reading the old file, promote of untested core refused, and only an explicit downstream rebuild (v1.2.0) doubles. Because marts are materialised, "mart totals unchanged" is true by construction; the meaningful assertions are the pin and the refusal. MISSING: a downstream build WITHOUT `--upstream` while core 1.1.0 is published but not promoted, asserting it pins 1.0.0 (the default-resolution path) |
| (d) parallel builds of different products | genuine | 4 processes, all rc 0, all 4 versions registered (tests lost registry updates under the flock) |
| (e) same product+version race | genuine | 4 racers: return codes exactly [0,2,2,2], winner's registry checksum equals the file's sha256, no temp/reservation leftovers, losers print a clean error |
| (f) readers vs `promote` | genuine but narrow | 3 reader processes resolve+connect+query `current` for 15 s while the parent flips the pointer between two versions; asserts 0 errors and that both versions were seen. Both versions have identical data, so it proves no partial registry reads or broken connects, not data consistency. Not tested: promote racing with a build registering at the same time; a crashed build (kill -9) and stale-reservation recovery; deprecate/withdraw guards |

### 3.10 OPS products (OUTSIDE the original finance scope, added by another session)
Validated for correctness only, from raw; no requirement from the financial analyst exists for them.
| # | Check | Result | Verdict |
|---|---|---|---|
| O1 | `ops.delivery_performance` totals (O1) | 6,001,215 lines, 3,793,296 late receipts, 3,024,925 late ships, 153,078,795 units: equal raw | PASS |
| O2 | Grain recompute from raw (O1b): month x priority x ship_mode x supplier nation | 69,996/69,996 rows matched; diff 0 on lines, late receipt, late ship, order-to-ship, ship-to-receipt and order-to-receipt day sums, days-late sum, max days late; on_time_rate diff 0.0 | PASS |
| O3 | Overall on-time (O1c) | 36.791% (contract: 36.79%) | PASS |
| O4 | `ops.supplier_delivery_scorecard` per supplier vs raw (O1d, O1e) | 10,000 suppliers; lines, late counts, units, rates, avg days diff 0; line_count 517 to 694, `low_volume` TRUE for 0; on_time_rate 28.45% to 45.18%; `on_time_rank` = 1 + number of suppliers strictly better on all 10,000 | PASS |
| O5 | `ops.inventory_supply_coverage` vs raw (O2, O2b) | 800,000 distinct pairs; inventory value 2,003,609,409,006.92 and avail_qty 4,002,581,547 equal raw partsupp; lifetime units, 365-day window demand, open demand and last order date equal raw per pair on all 800,000 (diff 0; window ends 1998-08-02) | PASS |
| O6 | Derived columns (O2c, O2d) | days_of_cover = avail / (window demand / 365) and the stock_risk, no_demand flags recomputed: 0 mismatches; counts 7,631 risk / 256,717 no-demand / 255,966 slow-moving / 459 never sold equal the contract | PASS |
| O7 | `ops.inventory_supply_coverage_supplier` (O2e) | 10,000 rows; pair counts, avail, value, demand, open demand, days_of_cover (ratio of sums) and risk share equal an aggregation of the pair table; now a table, not a view | PASS |
| O8 | Contract statement "overstock 538,603 (1,360.6bn, 67.9% of pairs)" (O3) | 538,603 pairs = 67.33% of pairs; 1,360.65bn = 67.91% of VALUE. The label "of pairs" was wrong; reported in `docs/ops_validation.md` (D1). Superseded: the contract text was corrected afterwards (changelog `-doc` rows; re-verified 538,603 / 800,000 = 67.33%, 1,360.65bn / 2,003.61bn = 67.91%) | RESOLVED after round 3 (was CONCERN) |
| O9 | Contract text staleness | `ops_inventory_supply_coverage.md` still has a heading "ops.inventory_supply_coverage_supplier (view)"; `ops_*` contracts cite `tests/05_ops.sql` (now `tests/legacy/05_ops.sql` and `tests/ops_*.sql`) | CONCERN (minor) at the time of round 3; RESOLVED afterwards by contract text corrections |

### Other round-3 observations
- 3.11 CONCERN (minor, documentation, engineer; superseded: RESOLVED after round 3 by the contract `1.0.0-doc` text corrections, which also added a column-types section to `stg_tpch`; no new data version, see `data_products/contracts/VERSIONING.md`): stale wording left in contracts after the migration: `sales_margin_pnl.md` line 24 calls `_month`/`_year` "(view)"; `order_backlog.md` points at `tests/04_marts.sql`, `core_fact_order_line.md` at `tests/03_order_totalprice_reconciliation.sql` (both are now under `tests/legacy/`; the store tests are `tests/<product>.sql`); the type sections say "generated from DESCRIBE on finance.duckdb" (content verified equal to the store files, so only the provenance label is stale).
- 3.12 Previously open items, status now: MoM calendar-day effect is documented in the contract (line 27) and in the docs (RESOLVED as documentation, still not normalised); the contract wording for the cohort rate is corrected (see docs/data_quality_and_limitations.md, item 10); contract column types and nullability now exist (RESOLVED, 3.6); `total_backlog_share` is labelled as inflated and `pre_cutoff_backlog_share` added (RESOLVED, 3.3).

### Round 3 summary
No FAIL. All numeric totals identical to the previous round. Concerns: 3.3 repeated constant, 3.6 stg_tpch types, 3.8/3.9 residual isolation limits and missing concurrency cases, O8 and O9 and 3.11 (documentation only).

---

# Round 2 (baseline, against the legacy finance.duckdb): re-validation after the engineer's fixes

Note: the text below is the round-2 record as written. Its references to `finance.duckdb` describe what was read then; the scripts it names (`harness.py` and the check files) now read the versioned store (see Round 3 above).

Validator: data-analyst. Method: every check re-derives the number from the RAW tables (`tpch_sf1.duckdb`, attached read-only) and compares it with `data_products/finance.duckdb` (opened read-only; not rebuilt). The engineer's tests in `data_products/tests/` were read for coverage but not reused as evidence. First validation round found one high concern (backlog semantics) and several minor ones; this document records each as RESOLVED / STILL OPEN / NEW.

Reproduce: `python3 /Users/niel/Desktop/Study/multi-agent-arch/data_products/analysis/validation_queries/harness.py <check_file.py>`. All six check files were updated to the new names and rerun on this round (0 errors); saved raw output is next to them in `/Users/niel/Desktop/Study/multi-agent-arch/data_products/analysis/validation_queries/`. Check ids (A1, B6, C14 ...) refer to query ids in those files:

| Files | Check ids | Product |
|---|---|---|
| `pnl_checks.py`, `pnl_checks_b.py` (outputs `out_pnl.txt`, `out_pnl_b.txt`) | A*, B0 | sales_margin_pnl |
| `customer_checks.py` (`out_customer.txt`) | B1-B17 | customer concentration |
| `backlog_checks.py` (`out_backlog.txt`) | C1-C18 | order backlog (C14-C18 are new) |
| `contracts_and_misc_checks.py` (`out_misc.txt`) | D* | contracts, misc |
| `followup_checks.py` (`out_followup.txt`) | E* | follow-ups |

## Summary of verdicts

| Product | Overall |
|---|---|
| sales_margin_pnl | PASS, no regression: every total identical to round 1 (net 218,102,223,885.0001; cost 76,587,390,310.93; margin 141,514,833,574.0701, 64.885%; 6,001,215 lines). Only open item: MoM calendar effect (minor). |
| customer_revenue_concentration | PASS, no regression (net revenue ties to P&L and raw; 99,996 / 13,692 / 6,837,832.80; top-N unchanged). Top-decile and typed-summary concerns RESOLVED; proxy labelled. |
| order_backlog | PASS. The high concern is RESOLVED: headline is split by `backlog_scope` (pre_cutoff 5,511,383,449.63 + post_cutoff_artifact 103,678,208,447.85 = 109,189,591,897.47), age is measured to 1995-06-17 (pre-cutoff 0-120 days), post-cutoff lines have a separate bucket, the new companion table reconciles per scope. Remaining items are semantic limits of the synthetic data, not defects. |
| Contracts vs actual | PASS; new names match the contracts. |

No FAILs. No regressions found.

## Status of earlier concerns

| Earlier # | Concern | Status | Evidence |
|---|---|---|---|
| 1.14 | `order_count` summing trap in the main P&L mart | RESOLVED | column is `order_count_non_additive` (A9, D9): summing gives 5,986,852; month/year view `order_count` sum 1,500,000 |
| 1.17 | MoM is a calendar-day effect | STILL OPEN (minor) | MoM range -12.3% to +13.3% unchanged; no normalisation |
| 1.18 | 64.9% margin is a synthetic artifact | RESOLVED (documented) | contract and docs now carry the caveat; avg unit cost 500.3 vs price 1,499.7 (D4) |
| 2.10 | Top-decile headline inflated by 50,004 zero-revenue customers | RESOLVED | `top_decile_of_ordering_customers` = 0.18376286 matches raw ranking at ceil(10%) = 10,000 customers (B16: 0.18376286); the 150k-based 0.26169220 kept with description |
| 2.11 | Exposure proxy is 99.99% open orders | RESOLVED as labelling / STILL OPEN as economics (minor) | renamed `open_order_exposure_proxy_not_ar`; negative balances are 0.0063% of the proxy (B14) |
| 3.9, 3.12 | "Backlog" is 95% post-cutoff artifact; backlog_share 50.06% | RESOLVED (made visible) / limitation stays | `backlog_scope` splits 5.51bn vs 103.68bn; `order_status_summary.total_backlog_share` still 50.06% (C1b, C9), which remains an artifact, not a KPI |
| 3.10 | Two different "now" dates; >365 bucket of 70.5bn | RESOLVED | buckets are 0-30 / 31-90 / 91-180 / post_cutoff only (C18); no ">365" bucket remains; independent raw bucket rebuild matches all 4 cells on lines and revenue (C5 vs C5b) |
| 3.11 | Pre-cutoff slice mislabelled as >365 | RESOLVED | pre_cutoff: 0-30 68,065 lines / 2.477bn; 31-90 74,007 / 2.686bn; 91-180 9,543 / 0.349bn; age min 0, max 120 days (C12, C15) |
| 3.13 | Fulfillment cohort is a step function | STILL OPEN (limitation, documented) | now grain order_month x backlog_scope (81 rows), 37 rows at rate 1.0, 39 at 0.0, 5 mixed (C8b); 1995-06 has two rows (pre_cutoff 42,494 lines, 2,755 closed, rate 0.0648; post_cutoff_artifact 33,036 lines, rate 0.0). Still a step function across months (see NEW-3) |
| 3.14 | No supplier / ship mode in backlog | RESOLVED | `marts.order_backlog_by_supplier_shipmode` 132,037 rows; reconciles to raw per scope with 0 diff on lines, units, net, margin (C16); ship_mode x supplier_region 35 cells, max diff 0 (C16b) |
| 4.5 | Summary `value` column untyped | RESOLVED | typed value_ratio / value_amount / value_count, exactly one per row (B15) |
| 4.5 | Contracts lack column types/nullability/staging | STILL OPEN (minor) | not changed |

New observations from this round:
- NEW-1 (info): `backlog_orders_non_additive` summed over the whole table equals the distinct open orders (770,587, C11) because every row key is order-level. The "non_additive" label is conservative; it is only non-additive when the table is re-aggregated to a coarser grain that drops a key, which is correct to warn about.
- NEW-2 (info): `age_days_vs_as_of` is a line-weighted average and reconciles to raw per scope: pre_cutoff 39.952 days (raw 39.952; min 0, max 120), post_cutoff_artifact -571.274 (min -1142, max -1) (C15). The post-cutoff average is negative by construction and should never be shown as an age.
- NEW-3 (minor, contract wording): the contract says the cohort rate is 1.0 pre-cutoff and 0.0 post-cutoff, but pre_cutoff rows for 1995-02 to 1995-06 are mixed (e.g. 1995-05: 76,770 lines, 20,560 closed, rate 0.2678; 1995-06 pre_cutoff 0.0648), because `backlog_scope` classifies by order date while closure depends on ship date. Only the post_cutoff_artifact rows are always 0.0. The numbers are correct; the contract sentence is imprecise (rate is 1.0 only for order months up to 1995-01). Across all pre_cutoff rows 2,996,217 of 3,147,832 lines are closed (95.18%).
- NEW-4 (info): `marts.order_backlog_by_ship_month`, `order_fulfillment_by_cohort` carry as_of_date (no NULLs) and backlog_scope; scope sums are 5.511bn / 103.678bn and 151,615 / 2,853,383 open lines (C17).
- Stale names: 0 columns named age_basis_date, order_after_cutoff_flag, backlog_orders or exposure_proxy remain in any marts object (C18).

## 1. sales_margin_pnl

Grain of all comparisons: whole table or the stated split. Filters: none.

| # | Check | Raw / expected | Product | Verdict |
|---|---|---|---|---|
| 1.1 | Net revenue total (A1, A4) | 218,102,223,885.0001 (sum of ext*(1-disc) over 6,001,215 lines) | 218,102,223,885.0001 | PASS |
| 1.2 | Gross, discount, tax totals (A1, A4) | 229,577,310,901.20 / 11,475,087,016.1999 / 8,727,133,943.867681 | identical | PASS |
| 1.3 | Supply cost and margin, join on BOTH keys (A2, A4) | cost 76,587,390,310.93; margin 141,514,833,574.0701; 6,001,215 joined rows | identical; margin % 64.885% | PASS |
| 1.4 | No fan-out: partsupp key unique (A3) | 800,000 rows = 800,000 distinct (partkey, suppkey) | n/a | PASS |
| 1.5 | Line count / units / negative-margin lines (A4, D2) | 6,001,215 / 153,078,795 / 20,201 | identical | PASS |
| 1.6 | Core line fact vs raw (A19, A20) | PK (order_key, line_number) unique; 0 lines where net_revenue differs from raw ext*(1-disc) | 6,001,215 unique rows, 0 diffs | PASS |
| 1.7 | Split by return flag (A5, A6) | A 1,478,493 / 53.758bn; N 3,043,852 / 110.603bn; R 1,478,870 / 53.741bn | identical | PASS |
| 1.8 | Split by market segment (A10) and supplier region margin (A11) | raw join | diff 0.0000 for all 5 segments and 5 regions | PASS |
| 1.9 | Calendar year: orders, net revenue, units (A7, A8) | raw per year | diff 0 on all 7 years | PASS |
| 1.10 | Quarter totals vs raw (B0b), quarter/year columns consistent with month (B0) | 27 quarters | max diff 0.0000; 0 inconsistent rows | PASS |
| 1.11 | Months sum to year view (A13) | | diff 0.0000 | PASS |
| 1.12 | net = gross - discount on every row; PK unique; no NULL ratios (A12) | | 0 violations in 4,304,239 rows; 4,304,239 distinct keys | PASS |
| 1.13 | order_count in month/year views (A9) | 1,500,000 distinct orders | month view sums to 1,500,000; year view 1,500,000 | PASS |
| 1.14 | Main-mart order count (A9, E2, D9) | n/a | column is now `order_count_non_additive`; summing it still gives 5,986,852 (3.99x of 1,500,000) and for 1992-01 77,305 vs true 19,330 (`sales_margin_pnl_month.order_count`); month and year views sum to 1,500,000 | RESOLVED (renamed; the name now warns; the trap still exists numerically but is labelled) |
| 1.15 | Partial flags (A14, A17) | 1998 orders end 1998-08-02 | is_partial_year true only for 1998; is_partial_month true only for 1998-08 (1,199 orders vs ~19k in full months) | PASS |
| 1.16 | YoY/MoM (A15, A16) | | NULL for 1998-08 and first year; full-month YoY range -3.4% to +3.2%, MoM -12.3% to +13.3% | PASS |
| 1.17 | MoM interpretation | | MoM swings (e.g. Feb vs Jan) are calendar-day effects (28/29 vs 31 days), not business signal; there is no day-normalisation | STILL OPEN (minor; no day normalisation was added, not documented in the contract) |
| 1.18 | Magnitude sanity (D4, D5, A21) | | margin 64.9% is an artifact: average unit cost 500.3 vs average unit price 1,499.7 (cost is about one-third of retail); average discount 5.0%; tax 4.0% of net | RESOLVED as documentation (contract and docs now carry the margin caveat); the 64.9% itself is unchanged and remains synthetic |
| 1.19 | Returns (D7, D8) | | 24.6% of net revenue is flagged R and is kept in revenue by design; the `net_revenue_after_returns` column (164.36bn) is the deduction view | PASS (documented; readers must not read 218.1bn as post-returns) |
| 1.20 | o_totalprice recon (D3) | | max abs diff vs sum(ext*(1-disc)*(1+tax)) = 0.1093; 0 orders above 0.15; 1,330,650 orders above 0.01 (rounding); sum differs by about 51k | PASS (matches the contract; o_totalprice is tax-inclusive, not revenue) |

## 2. customer_revenue_concentration

| # | Check | Raw / expected | Product | Verdict |
|---|---|---|---|---|
| 2.1 | Sum of customer revenue = P&L net revenue (B2) | 218,102,223,885.0001 | total, year mart and P&L all equal it | PASS |
| 2.2 | Customer counts (B1, B3, B3r) | 150,000 customers; 99,996 with orders | 150,000 rows, unique key; 99,996 ordered; 50,004 never ordered, all with net_revenue 0 (0 customers have orders but zero revenue) | PASS |
| 2.3 | Customer-year grain (B1, B8) | 590,631 distinct (customer, year) in raw orders | 590,631 rows; net revenue and order_count match raw on every row (max diff 0) | PASS |
| 2.4 | Shares sum to 1, cumulative monotone, rank unique (B4, B5, B8b) | | sum 0.9999999999999946; max cumulative 1.0; 0 decreases; ranks 1..150,000 unique; year shares 1.0 each | PASS |
| 2.5 | Top-N from raw (B6, B6b) | top10 0.028190%, top100 0.2582%, top1000 2.2586% (own ranking from raw, ties by custkey) | identical | PASS |
| 2.6 | Negative balances (B3r, B9) | 13,692 customers; sum abs 6,837,832.80; 0 customers with c_acctbal = 0 | identical; 0 flag/amount mismatches vs raw | PASS |
| 2.7 | Rollup by nation/region/segment (B7, B7b, B7c) | | each dimension-year shares sum to 1.0; nation-year net revenue, distinct orders, distinct active customers match raw on all 175 rows (diff 0); each dimension sums to the grand total | PASS |
| 2.8 | HHI (B4, B7) | | customer HHI 1.2003e-05; nation 0.04001-0.04002 (1/25 = 0.04); region and segment 0.20001-0.20002 (1/5) | PASS (flat, see caveat) |
| 2.9 | Proxy labelling (B4, B14, C18) | | column is now `open_order_exposure_proxy_not_ar` (DECIMAL(21,4)); `exposure_proxy` no longer exists anywhere in marts (0 stale columns) | PASS |
| 2.10 | Top decile definition (B6, B6b, B16, B15) | top decile of the 99,996 ordering customers, cut at ceil(10%) = 10,000 customers, own ranking from raw: 18.3763% (top 9,999 customers: 18.3747%) | summary has both `top_decile_of_all_150k_customers` 26.169% and `top_decile_of_ordering_customers` 18.376% (0.18376286), each with a description | RESOLVED |
| 2.11 | Exposure proxy composition (B4, B14, B10) | open order value raw 109,189,591,897.472 | proxy 109,196,429,730.27 = open orders + 6,837,832.80 negative balances (0.0063% of proxy); renamed `_not_ar` and documented as ~99.99% open order value, itself ~95% post-cutoff artifact | RESOLVED as labelling; the economic weakness (mixing units, artifact-dominated) is unchanged, STILL OPEN (minor) if finance wants a real exposure measure; do not use for credit decisions |
| 2.12 | Snapshot balances | | 9,128 ordering customers and 4,564 never-ordered customers have negative balances; `c_acctbal` is current-state | PASS (documented), keep the caveat |
| 2.13 | Summary typed columns (B15, B17) | | 11 rows, exactly one of value_ratio / value_amount / value_count populated in every row (0 bad rows); counts are BIGINT (150,000; 99,996; 13,692), amounts DECIMAL (6,837,832.80; 109,189,591,897.472), ratios DOUBLE (HHI 1.2003e-05); each row has a description | PASS (resolves old 4.5 for this table) |

## 3. order_backlog (re-validated)

Grain: as stated per row. Filters: `l_linestatus='O'` in raw. Scope in raw = order_date <= 1995-06-17 (pre_cutoff) vs after (post_cutoff_artifact).

| # | Check | Raw / expected | Product | Verdict |
|---|---|---|---|---|
| 3.1 | Order counts (C1, C1b) | F 729,413 / O 732,044 / P 38,543 = 1,500,000 | identical | PASS |
| 3.2 | Status consistency (C2) | derived from raw lines | 0 violations in all statuses | PASS |
| 3.3 | Open lines, revenue, cost, margin (C3, C4, C4b) | 3,004,998 lines; 76,633,518 units; 109,189,591,897.472 net; cost 38,329,228,028.94; margin 70,860,363,868.532 | identical in marts.order_backlog; as_of_date = 1995-06-17 on all rows; 28,576 rows, PK (incl. backlog_scope) unique | PASS |
| 3.4 | Cutoff consistency (C3b, C6d, C6e) | 0 open lines shipping <= 1995-06-17; 0 closed lines shipping after | holds | PASS |
| 3.5 | Scope totals vs raw (C14) | pre_cutoff 151,615 lines / 57,280 orders / 5,511,383,449.626; post_cutoff_artifact 2,853,383 / 713,307 / 103,678,208,447.846; sum 109,189,591,897.472 | diff 0 on lines, orders, units, net and margin in both scopes | PASS |
| 3.6 | Age buckets (C5, C5b, C13) | pre 0-30: 68,065 / 2,476,627,792.76; 31-90: 74,007 / 2,685,631,578.61; 91-180: 9,543 / 349,124,078.26; post_cutoff 2,853,383 / 103,678,208,447.85 | identical on all 4 cells; no 181-365 or >365 bucket exists | PASS |
| 3.7 | Age measure (C12, C15) | pre-cutoff age 0-120 days, avg 39.95 | `age_days_vs_as_of_min/max` 0 / 120 and line-weighted avg 39.952 match; post-cutoff -1142 / -1 avg -571.27 | PASS |
| 3.8 | Companion supplier x ship mode (C16, C16b) | per scope lines, units, net, margin | diff 0 for both scopes; 70,000 post and 62,037 pre rows (132,037); ship_mode x supplier_region max diff 0.0000 | PASS |
| 3.9 | Ship-month and cohort tables (C7, C17, C8, C8b) | | ship-month sums 3,004,998 lines / 109.19bn; scopes 5.511 / 103.678bn; as_of_date non-null; cohort open lines 151,615 / 2,853,383 | PASS |
| 3.10 | Order-level count (C11) | 770,587 distinct open orders | sum of backlog_orders_non_additive = 770,587 | PASS (see NEW-1) |
| 3.11 | Concept: is "backlog" meaningful? (C6b, C6c, C9) | | 100% of lines on orders from 1996 onward are open; 70.5% in 1995; 0% before. `total_backlog_share` 50.06%. Only the pre_cutoff slice (5.05% of the headline) can be read as real backlog | LIMITATION of the synthetic data (not a defect); correctly disclosed by backlog_scope |

## 4. Contracts vs actual objects

Checked with `DESCRIBE` on each object (D section, `out_misc.txt`), including the new `order_backlog_by_supplier_shipmode` (132,037 rows).

| # | Check | Verdict |
|---|---|---|
| 4.1 | All objects named in the 4 contracts exist (3 marts' tables and 3 views, 7 core tables) with the stated grain and row counts: pnl 4,304,239; customer_revenue_total 150,000; customer_revenue_year 590,631; order_backlog 28,576; fact_order_line 6,001,215; fact_order 1,500,000 | PASS |
| 4.2 | Columns named in contracts exist: pnl (all listed), customer (`revenue_rank`, `cumulative_revenue_share`, `open_order_exposure_proxy_not_ar`, `is_never_ordered` ...), backlog (`as_of_date`, `backlog_scope`, `backlog_orders_non_additive`, `age_days_vs_as_of`, `age_days_vs_as_of_min/_max` ...), `order_count_non_additive` in the P&L | PASS |
| 4.3 | Types: money DECIMAL(38,4) in marts, tax DECIMAL(38,6), ratios DOUBLE, flags BOOLEAN, `units` DECIMAL(38,2). Contracts say "DECIMAL(18,4)+", consistent. | PASS |
| 4.4 | Contract numeric claims re-derived: top-N shares, 26.2% and 18.4% deciles, HHIs, 13,692 / 6,837,832.80, 103.7bn / 5.51bn, 151,615 lines, 133,623 orders in 1998, 0.00002% o_totalprice difference | PASS |
| 4.5 | Contracts still do not list column types, nullability or the staging layer; the summary now has typed value columns | STILL OPEN (minor) for the contracts; RESOLVED for the summary |
| 4.6 | Contract text says HHI by region/segment "0.2000 (= 1/5)"; actual 0.20001-0.20002 | PASS (rounding) |

## 5. Engineer test coverage (read, not relied on)

Four SQL files: `01_raw_to_core.sql` (row counts, PK uniqueness, referential integrity, null checks), `02_reconciliation.sql` (totals vs raw, identities), `03_order_totalprice_reconciliation.sql`, `04_marts.sql` (acceptance criteria per product). Gaps found in coverage that this validation adds: independent re-ranking of top-N from raw; rollup members vs raw per nation-year; customer-year vs raw per row; age buckets from raw; closed lines vs cutoff; per-scope reconciliation of the backlog and its companion (section 3). Round 2 adds C14-C18 and B15-B17.

## 6. Remaining requests

To data-engineer
1. Contracts: add column types and nullability (minor, 4.5).
2. Optional: add a one-line caveat on MoM calendar-day effect to the sales_margin_pnl contract (1.17).
3. Optional: `order_status_summary.total_backlog_share` (50.06%) is still presented without the pre/post split in the same table; add `pre_cutoff_backlog_share` (5.511bn / 218.10bn = 2.53%) or label it.

To financial-analyst
1. Decide whether `order_fulfillment_by_cohort` and `total_backlog_share` should be kept at all, since both are artifacts of the generator.
2. Confirm that returns (24.6% of net) staying in revenue is the intended headline, and whether a real AR/exposure measure is needed (not computable from this data).
