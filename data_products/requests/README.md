# Cross-squad requests

Squads change only what they own (see `data_products/squads.json` and each `data_products/products/<product>.json`). When a squad needs something from another squad's product, it writes a request here instead of working around it.

- File name: `<from>-to-<to>-<slug>.md`, for example `ops-to-platform-ship-week-column.md`, or `platform-to-all-core-1.2.0.md` for a migration note.
- Contents: what is needed, why, the columns or definitions involved, the acceptance test (SQL that returns `name, ok, detail`), and whether a breaking change is acceptable to the requester.
- The owning squad answers in the same file: accepted or declined, the version that delivers it, and the date.
- A migration note from platform lists each consumer product and its owner (`dp.py consumers core_fact_order_line`) and is closed when `dp.py release plan` shows no product waiting on the new core.

One file per request, so squads never edit the same file at the same time.
