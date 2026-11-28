# ADR-006: Incremental loading with a batch watermark and idempotent merges

## Status

Accepted (November 2026). Extends ADR-004: full refresh stays the default.

## Context

A full refresh rebuilds every table from the complete extract. Real sources deliver new data in batches, re-send overlapping rows and deliver late events (a return in January for a December sale). The pipeline should load a new batch without rebuilding, and loading must be safe to repeat.

## Decision

- **Deliveries.** The generator runs one deterministic simulation (1 January 2025 to 31 January 2026) and cuts it by event date into the initial extract (`data/raw/*.csv`, 2025) and monthly batches (`data/raw/batches/2026-01/`). A batch holds the transactional extracts (orders, order lines, returns, inventory snapshots, competitor prices, price changes) plus a full product-master snapshot. Its extract window overlaps the previous delivery by one day.
- **State.** `etl_load_state` has one row per load and warehouse table: batch id, mode, rows inserted, rows updated in place, row count after, high watermark (latest event time) and load time. A full refresh records the month of its latest order as its batch id.
- **Watermark.** `--mode incremental` loads every batch folder whose id is above the latest recorded batch, in order, and skips the rest. `--force` re-applies them (used to prove row-level idempotency).
- **Staging.** The same staging SQL files build the batch's tables in an `incoming` schema (`SET schema` and `search_path`), reading the batch folder through the `mercury_raw_dir` variable; reference tables that are not in the batch resolve from `main`.
- **Merges** (`sql/incremental`), in one transaction per batch:
  - `dim_date` extended through the same `dim_date_rows` macro as the full load;
  - `dim_products` `MERGE` (type 1 overwrite, inserts new products);
  - `dim_product_prices` SCD2 close-and-append (ADR-005), with a guard that fails on back-dated changes;
  - facts appended with `INSERT ... WHERE NOT EXISTS` on their natural keys (order line, return id, snapshot grain, observation grain); surrogate keys continue from the current maximum in the same order a full rebuild uses.
- **Proof.** Tests build an initial load plus the January batch and a single full refresh over a cumulative extract and require every warehouse table and view to be identical; a second run must skip the batch and a forced run must insert nothing; a back-dated change must roll the whole batch back.

## Consequences

- Loading January adds 981 sales, 45 returns, 1,008 inventory rows, 1,984 competitor observations and 4 price versions (4 closed) in about 2 seconds, and the result equals a full rebuild row for row.
- Facts are insert-only: a re-sent order line with *changed* values would keep the first version, whereas a full refresh keeps the latest extract. The generator's re-sends are identical, so the two paths agree; a source with corrections would need `MERGE ... WHEN MATCHED THEN UPDATE` on facts.
- Reference data other than products (customers, promotions, regions, ...) is only read from the initial extract; a batch that introduced new customers would need those snapshots too.
- Category or supplier changes on a product stop the incremental load (DuckDB foreign-key limitation, see ADR-005); a full refresh handles them.
