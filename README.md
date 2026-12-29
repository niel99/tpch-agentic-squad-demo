# TPC-H agentic squad demo

A demo of a multi-agent data platform built with **Claude Code subagents**. Six agents, organised in three squads (platform, finance, ops), turn the raw TPC-H database into **versioned, tested, squad-owned data products** on DuckDB. A local web frontend shows the agents, registry, lineage, releases, dashboards and a SQL explorer over the live store.

The demo runs entirely on one machine against the public TPC-H SF1 benchmark data, so it can be cloned, rebuilt and explored in a few minutes.

## The agents

Each agent is defined in [`.claude/agents/`](.claude/agents/) with its own role, model, tool set and rules. Squads are declared in [`data_products/squads.json`](data_products/squads.json). Product ownership is enforced by `dp.py`: only the owning squad can build, promote, deprecate or withdraw its products.

| Agent | Squad | Role | Produces |
|---|---|---|---|
| `financial-analyst` | finance | Defines which finance products and KPIs are needed, with exact formulas | Requirements in `data_products/requirements/` |
| `data-analyst` | finance | Profiles raw data, validates every product against raw, writes analyses | `data_products/analysis/` |
| `data-engineer` | finance | Builds the finance marts, their tests and contracts | SQL, tests, contracts |
| `operations-manager` | ops | Defines the operations team's requirements (fulfilment, delivery, inventory) | Requirements in `data_products/requirements/ops_*.md` |
| `ops-data-engineer` | ops | Builds, versions and promotes the ops products | Ops marts |
| `platform-engineer` | platform | Owns shared staging and core, handles change requests, cuts releases | Core models, releases |

```mermaid
flowchart LR
  FA[financial-analyst] -- requirements --> DE[data-engineer]
  DE -- product to validate --> DA[data-analyst]
  DA -. feedback .-> DE
  DA -. findings .-> FA
  OM[operations-manager] -- ops requirements --> ODE[ops-data-engineer]
  DE -- change requests --> PE[platform-engineer]
  DE & ODE & PE -- "dp.py build / promote" --> REG[(versioned store + registry)]
  PE -- release cut --> REG
```

## How the platform works

- **Layers:** raw `tpch_sf1.duckdb` → `stg_tpch` (typed 1:1 staging) → `core_fact_order_line` (conformed dims and line/order facts) → marts.
- **Immutable versions:** each product version is its own read-only DuckDB file under `data_products/store/<layer>/<product>/v<semver>/`. A rebuild is always a new version, so readers and builders never collide.
- **Registry:** `data_products/store/registry.json` records every version's status, SHA-256, row counts, test results and **pinned upstream versions**, plus a `current` pointer per product.
- **Test gate:** `dp.py build` runs the product's SQL tests inside the build. If any test fails, nothing is published.
- **Releases:** a release is one consistent version per product, with every pin matching the core it contains. It is gated by cross-product tests (`tests/release/`). `dp.connect_release()` serves it as a single read-only snapshot.
- **Audit:** every state change is appended to `data_products/store/audit.log`.

Full rules are in [data_products/contracts/VERSIONING.md](data_products/contracts/VERSIONING.md), the consumer guide is [docs/versioning_guide.md](docs/versioning_guide.md), and the architecture is described in [docs/lineage_and_architecture.md](docs/lineage_and_architecture.md).

### Data products

| Product | Owner | Answers |
|---|---|---|
| `stg_tpch` | platform | Typed, renamed copies of the 8 raw tables |
| `core_fact_order_line` | platform | Conformed dimensions, line-grain and order-grain facts, reference parameters |
| `sales_margin_pnl` | finance | Revenue, estimated cost and gross margin by month, nation, segment and brand |
| `customer_revenue_concentration` | finance | How concentrated revenue is; customer balance flags |
| `order_backlog` | finance | Open-order backlog by scope, age, supplier and ship mode |
| `ops_delivery_performance` | ops | On-time receipt and lead times; supplier scorecard |
| `ops_inventory_supply_coverage` | ops | Inventory value, days of cover, stock-risk and overstock flags |

Grain, columns and example queries are in [docs/data_products_catalog.md](docs/data_products_catalog.md). Measure definitions are in [docs/kpi_definitions.md](docs/kpi_definitions.md).

## Repository layout

```
.claude/
  agents/                 six subagent definitions
  settings.json           shared Claude Code settings (agent teams enabled)
data_products/
  dp.py                   versioned store library + CLI (build, promote, release, verify, ...)
  run_all.py              bootstrap / rebuild / test everything
  squads.json             squads and members
  products/*.json         one manifest per product: owner, layer, SQL, tests, dependencies
  sql/                    layered build SQL (10 staging, 20-30 core, 40-92 marts); sql/legacy = pre-versioning
  tests/                  per-product SQL tests, release/ cross-product tests, concurrency/ suite, legacy/
  contracts/              one contract per product + VERSIONING.md
  intake/                 one record per new requirement, locked to its owning squad (REQ-0001.json, ...)
  requirements/           finance and ops requirement specs
  analysis/               profile, validation record, validation query scripts and outputs
  store/                  registry.json, audit.log, backups/ (the .duckdb version files are not tracked)
demo/
  server.py               JSON API over dp.py + static file server (read-only unless --agents)
  squad_runner.py         launches the owning squad on a requirement, in a demo copy
  ownership_guard.py      hook that blocks edits outside the requirement's files
  tests/                  launcher tests with a stub instead of Claude
  static/                 frontend (plain HTML/CSS/JS, no build step, no CDN)
docs/                     user documentation (start at docs/README.md)
```

## Getting started

### Prerequisites
- Python 3.10+ (developed on 3.13)
- `pip install duckdb`. The store files were written with DuckDB 2.0.0; use the same major version.
- Optional: [Claude Code](https://claude.com/claude-code), to run the agents themselves.

### 1. Generate the raw TPC-H database (~270 MB, about a minute)
```bash
python3 -c "import duckdb; duckdb.connect('tpch_sf1.duckdb').execute('INSTALL tpch; LOAD tpch; CALL dbgen(sf = 1)')"
```

### 2. Build the data product store (~1 GB, about 10 seconds)
The `.duckdb` version files are not in git (about 2.3 GB). `store/registry.json` and `store/audit.log` are committed as the record of the reference build, but they point at files a fresh clone doesn't have. Set them aside and bootstrap a new baseline:
```bash
mv data_products/store/registry.json data_products/store/registry.reference.json
mv data_products/store/audit.log     data_products/store/audit.reference.log
python3 data_products/run_all.py
```
This builds every product as v1.0.0 in dependency order, each as its owning squad, runs its tests, promotes it, and cuts release `r1`. Expected output ends with every product's tests passing, `cross-product tests 17/17 passed` and `FAILED TESTS: 0`. Checksums differ from the reference registry because DuckDB files aren't byte-reproducible. The reference build also holds `ops_inventory_supply_coverage` 1.1.0; a fresh build produces the current SQL as 1.0.0.

### 3. Run the demo frontend
```bash
python3 demo/server.py        # http://127.0.0.1:8765
```
See [demo/README.md](demo/README.md) for a five-minute demo script. By default the frontend is read-only: it can re-run tests and checksum verification but never changes the store.

To take a new requirement live, start it with `python3 demo/server.py --agents`. The **New requirements** page then registers a request, locks it to one owning squad, and launches that squad's agents in a separate demo copy. You approve before anything is promoted. Instructions are in [demo/README.md](demo/README.md#new-requirements-launching-a-squad-live).

## Working with the store

```bash
python3 data_products/dp.py list                     # versions, status, tests, pins
python3 data_products/dp.py verify                   # recompute checksums against the registry
python3 data_products/dp.py squads                   # squads, members, owned products
python3 data_products/dp.py test order_backlog       # re-run a product's tests
python3 data_products/dp.py requirement add returns_impact --owner finance --title "..." --question "..."
python3 data_products/dp.py requirement list         # who owns which requirement, and its state
python3 data_products/dp.py --as finance build sales_margin_pnl 1.1.0 --notes "what and why"
python3 data_products/dp.py --as finance promote sales_margin_pnl 1.1.0
python3 data_products/dp.py --as platform release plan
python3 data_products/run_all.py --test-only         # all product + release tests
```

Reading from Python:
```python
import sys; sys.path.insert(0, 'data_products'); import dp
con = dp.connect_release()                       # one consistent snapshot of every product
con.sql("SELECT * FROM marts.sales_margin_pnl_year").show()
con = dp.connect('order_backlog', '1.0.0')       # one product, pinned version
```

## Running the agents

Open the repository in Claude Code and address an agent by name, for example:
- "Use the financial-analyst to propose a returns-impact data product." (register it first with `dp.py requirement add`; a new product can't be built without a requirement)
- "Have the data-engineer build it as a new version, then the data-analyst validate it against raw."
- "Ask the platform-engineer to cut a new release."

Every agent is told to read `docs/raw_schema.md` first and to keep within its role. Only engineers write SQL, and analysts work read-only.

## Documentation

| Document | Read it to... |
|---|---|
| [design_note.md](design_note.md) | understand the design in plain language: why it looks this way and the trade-offs behind it |
| [docs/README.md](docs/README.md) | find your way around the docs |
| [docs/raw_schema.md](docs/raw_schema.md) | understand the raw TPC-H tables |
| [docs/data_products_catalog.md](docs/data_products_catalog.md) | find a product, its grain, columns and example queries |
| [docs/kpi_definitions.md](docs/kpi_definitions.md) | see exactly how each measure is computed |
| [docs/lineage_and_architecture.md](docs/lineage_and_architecture.md) | see the layers, store and lineage |
| [docs/versioning_guide.md](docs/versioning_guide.md) | read or rebuild a product version safely |
| [docs/data_quality_and_limitations.md](docs/data_quality_and_limitations.md) | know what is tested and what not to conclude |

## Notes
- `data_products/finance.duckdb` is the deprecated pre-versioning single-file build. It isn't tracked; `run_all.py --legacy` recreates it.
