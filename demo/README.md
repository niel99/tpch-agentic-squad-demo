# Demo frontend

A local web UI over the multi-agent data product system: agents and squads, the versioned registry, lineage, releases and audit, dashboards built from the published products, a SQL explorer, and the docs and contracts the agents wrote.

```
python3 demo/server.py            # then open http://127.0.0.1:8765
python3 demo/server.py --port 9000
python3 demo/server.py --agents   # also register requirements and launch squads, in a demo copy
```

Needs only Python 3 and the `duckdb` package already used by `data_products/dp.py`. No build step and no CDN: the frontend is plain HTML/CSS/JS in `demo/static/`.

## New requirements: launching a squad live
With `--agents`, the **New requirements** page takes a request, locks it to one owning squad, and launches that squad's Claude Code agents on it.

```
python3 demo/server.py --agents --reset     # fresh demo copy, then open http://127.0.0.1:8765/#requirements
```

| Stage | Finance | Ops | Platform | Counts as done when |
|---|---|---|---|---|
| Write spec | `financial-analyst` | `operations-manager` | `platform-engineer` | the spec file was written |
| Build & test | `data-engineer` | `ops-data-engineer` | `platform-engineer` | a new version with passing tests is in the registry |
| Validate | `data-analyst` | `operations-manager` | nobody (one member) | the validator ends with `VERDICT: PASS` |
| **You approve** | you | you | you | you press Approve |
| Promote & release | `data-engineer` | `ops-data-engineer` | `platform-engineer` | the approved version is current |

### Before the demo
1. Build the store (main [README](../README.md), "Getting started"), install [Claude Code](https://claude.com/claude-code) and log in (`claude`, once).
2. Rehearse the example once from start to finish. Two rehearsals (this example, and a change to an ops product) each took just over 5 minutes from launch to the approval point, about 15 seconds to promote and release, and cost $0.88 and $0.95. Yours will vary.
3. Decide how to present it. Either start with `--reset` and launch live, or start **without** `--reset` so the finished rehearsal is still there, and register a second requirement live.

### During the demo
1. **Register.** Open New requirements, press **Load example**, then **Register requirement**. It gets an ID and one owning squad.
2. **Show strict ownership.** Choose `order_backlog` under Product: the owner locks to finance. Then, in a terminal in the project folder, let ops try to build it and show the refusal:
   ```
   python3 data_products/dp.py --as ops build order_backlog 9.9.9
   ```
3. **Launch** the finance squad. The activity log shows each step, and refused actions appear in red.
4. **Keep talking.** Use the script below to tour the other pages. A yellow number in the menu means your approval is needed.
5. **Review.** Open the spec, read what the validator found, and note that Product registry shows the new version as not current. Then **Approve**.
6. **Show the result.** The product is current, has a node in Lineage, and is in a new release. Query it in SQL explorer.

### If something goes wrong
| What you see | What to do |
|---|---|
| Taking too long | **Stop**. **Resume** later continues at the same stage |
| Validation failed | **Send back to engineer**, with a note if you like. This is a good moment to show, not a broken demo |
| Stopped: something outside the requirement changed | Read the list, then restart with `--reset` |
| "cannot find `claude`", or not logged in | Run `claude` once in a terminal, then **Resume** |
| You want a clean start | Stop the server and start it with `--agents --reset` |

### What keeps it safe
- **Your project is not touched.** Everything happens in a copy at `~/.cache/tpch-squad-demo` (`--workspace` to change). `--reset` deletes and recreates that folder, and nothing else. Results stay there; bringing one into the project is a manual step.
- **Ownership is locked at registration.** `dp.py` refuses to build a new product without a requirement, refuses other squads, and refuses to promote anything but the version you approved. See [VERSIONING.md](../data_products/contracts/VERSIONING.md).
- **Each agent can write only its own files.** A hook blocks other edits, the operating-system sandbox keeps commands inside the demo copy, and after each stage the server compares files and registry and stops if anything else changed.
- **Limits per stage:** $5 and 20 minutes by default (`--budget`, `--timeout`). One squad runs at a time. Runs use your Claude account.
- **Only this page can start a squad:** the server listens on 127.0.0.1 and refuses requests from other websites.
- This is accountability on one machine, not access control. Someone with a shell here can still bypass it.

Tests, with a stub instead of Claude: `python3 demo/tests/test_squads.py`.

## Read-only by default
Without `--agents` nothing can be changed. The server reads `store/registry.json`, the product manifests, `.claude/agents/*.md`, `squads.json` and the docs. It opens product files only through `dp.connect` / `dp.connect_release`, which attach them read-only. It can re-run product tests, cross-product release tests and checksum verification, because those only read. It never builds, promotes, deprecates or cuts a release: those state changes belong to the owning squads' agents via `dp.py --as <squad>`. With `--agents` that stays true: the server records requirements and your approvals, and the agents build and promote.

User SQL in the explorer runs on an in-memory connection with `enable_external_access = false` and a locked configuration, so it can't read or write files outside the attached products. Results are capped at 500 rows and queries time out after 30s. The server binds to 127.0.0.1.

## Demo script: tour of the platform (about 5 minutes)
1. **Overview**: the seven-stage flow from requirements to release, and the headline numbers with their caveats.
2. **Agents & squads**: click an agent to see its role, model, tools and rules from its definition file. The hand-off graph shows who passes what to whom.
3. **Product registry**: open `order_backlog` and press **Run tests** (21 tests against the immutable file plus raw), then **Verify checksum**.
4. **Lineage**: raw → staging → core → marts, coloured by owning squad, with pinned upstream versions.
5. **Releases & audit**: re-run the 17 cross-product release tests for r1, and walk through the timeline.
6. **Dashboards**: finance and ops views, each with the agent-flagged caveat (synthetic margin, post-cutoff backlog artifact, no-signal supplier ranks).
7. **SQL explorer**: run the "Cross-product join" example on the release, then switch to `ops_inventory_supply_coverage @ 1.0.0` to show that older versions stay readable.
