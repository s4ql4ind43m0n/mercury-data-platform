# ADR-004: Full-refresh SQL pipeline on synthetic data

## Status

Accepted (November 2026). Supersedes the "no executable pipeline logic yet" decision in ADR-003.

## Context

The warehouse schema existed (`sql/ddl/schema.sql`) but nothing populated it, so the design could not be tested. Real source systems are not available for a public portfolio project.

## Decision

- Generate deterministic synthetic extracts (`data_generator/`) that mimic an ERP and a third-party price feed, including realistic defects (re-sent rows, text-formatted prices, inconsistent status values).
- Keep every transformation in SQL files: staging (`sql/staging`), warehouse loads (`sql/warehouse`), analytics views (`sql/analytics`).
- Use Python only to generate data, run the SQL files in a fixed order (`etl/run_pipeline.py`) and test the results (`tests/`).
- Rebuild the DuckDB file from scratch on every run (full refresh) and rely on DuckDB's enforcement of the DDL's primary-key, `NOT NULL` and foreign-key constraints during the load.
- Check data quality with pytest: row counts, reconciliation of measures, nulls, uniqueness, referential integrity, business rules and analytics reconciliation.

## Consequences

- Any clone can reproduce the warehouse and the README figures exactly with `make all`.
- Full refresh does not exercise incremental-load logic (added later, see ADR-006).
- Some SQL uses DuckDB functions (`read_csv`, `generate_series`, date helpers); porting to PostgreSQL would need those replaced.
- Findings from the analytics views describe the synthetic scenario, not a real business.

## Update (November 2026)

Full refresh remains the default. An incremental mode was added later; see [ADR-006](ADR-006-incremental-loading.md). Price history is in [ADR-005](ADR-005-scd2-price-history.md).
