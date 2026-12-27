# Demo frontend

A local web UI over the multi-agent data product system: agents and squads, the versioned registry, lineage, releases and audit, dashboards built from the published products, a SQL explorer, and the docs and contracts the agents wrote.

```
python3 demo/server.py            # then open http://127.0.0.1:8765
python3 demo/server.py --port 9000
```

Needs only Python 3 and the `duckdb` package already used by `data_products/dp.py`. No build step and no CDN: the frontend is plain HTML/CSS/JS in `demo/static/`.

## Read-only by design
The server reads `store/registry.json`, the product manifests, `.claude/agents/*.md`, `squads.json` and the docs. It opens product files only through `dp.connect` / `dp.connect_release`, which attach them read-only. It can re-run product tests, cross-product release tests and checksum verification, because those only read. It never builds, promotes, deprecates or cuts a release: those state changes belong to the owning squads' agents via `dp.py --as <squad>`.

User SQL in the explorer runs on an in-memory connection with `enable_external_access = false` and a locked configuration, so it can't read or write files outside the attached products. Results are capped at 500 rows and queries time out after 30s. The server binds to 127.0.0.1.

## Demo script (about 5 minutes)
1. **Overview**: the seven-stage flow from requirements to release, and the headline numbers with their caveats.
2. **Agents & squads**: click an agent to see its role, model, tools and rules from its definition file. The hand-off graph shows who passes what to whom.
3. **Product registry**: open `order_backlog` and press **Run tests** (21 tests against the immutable file plus raw), then **Verify checksum**.
4. **Lineage**: raw → staging → core → marts, coloured by owning squad, with pinned upstream versions.
5. **Releases & audit**: re-run the 17 cross-product release tests for r1, and walk through the timeline.
6. **Dashboards**: finance and ops views, each with the agent-flagged caveat (synthetic margin, post-cutoff backlog artifact, no-signal supplier ranks).
7. **SQL explorer**: run the "Cross-product join" example on the release, then switch to `ops_inventory_supply_coverage @ 1.0.0` to show that older versions stay readable.
