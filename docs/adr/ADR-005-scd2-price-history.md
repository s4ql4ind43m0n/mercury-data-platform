# ADR-005: Type 2 price history alongside a type 1 product dimension

## Status

Accepted (November 2026).

## Context

List prices change during the year (competitor matching, cost increases, clearance). With a single type 1 `dim_products`, every report would value past sales at today's price, the competitor-gap view would compare old observations with a price that did not exist then, and nothing could measure what a price change did to demand. The ERP sends a change log (`erp__price_changes.csv`) with the old and new list price and standard cost per change, plus the current product master.

## Decision

- Add `dim_product_prices`, a slowly changing dimension type 2: one row per product and price version with a surrogate key (`price_version_key`), `version_number`, `list_price`, `standard_cost`, `valid_from` and `valid_to` (both inclusive; the open version ends on `9999-12-31`), `is_current`, `change_reason` and the source `price_change_id`.
- Version 1 of each product starts on its creation date at the price before its first logged change. Each real change opens a version on its effective date and closes the previous one the day before. No-op re-saves are dropped in staging, so consecutive versions always differ.
- Keep `dim_products` as type 1 (current price and cost) for "now" questions and as the parent of the facts. A test asserts the current version equals the type 1 row.
- Price facts at the version valid on the event date: `fact_sales.unit_cost` and `price_version_key`, `fact_inventory_snapshot.unit_cost`. Analytics views that need a historical price join on `date BETWEEN valid_from AND valid_to`.
- Number surrogate keys by `(valid_from, product_id)`, so versions appended by an incremental load (ADR-006) receive the keys a full rebuild would give.
- Enforce what the DDL can (primary key, `UNIQUE (product_id, valid_from)`, `UNIQUE (product_id, version_number)`, `CHECK`s on windows and `is_current`) and test the rest: no overlapping windows, contiguous windows, one current row per product, prices valid on each order date.

## Consequences

- Sales, margin and competitor comparisons use the price that applied at the time; `pricing_price_change_impact` can compare demand before and after each change.
- `fact_sales.price_version_key` is **not declared as a `FOREIGN KEY`**. DuckDB 2.0.1 executes an update of a row referenced by a foreign key as delete plus insert and rejects it, and closing a version is such an update. The reference is checked by `tests/test_referential_integrity.py` and by the publish-time checks in `etl/checks.py` instead. For the same reason the incremental load does not update `dim_products.category_id` or `supplier_id` (it stops the batch instead).
- Inclusive `valid_to` dates make "price on day D" a simple `BETWEEN`; intra-day changes are not representable (the ERP log is daily).
- Back-dated changes (effective before the current version started) would require rewriting history; the incremental load rejects them and a full refresh rebuilds history correctly.
