# Architecture

## Purpose

This document describes the intended technical architecture for Mercury Analytics.

## Current State

As of November 2026 the platform runs end to end locally and in CI: synthetic ERP and price-feed extracts land as CSV in `data/raw`, 14 staging models type and clean them, 14 warehouse loads populate the star schema in `sql/ddl/schema.sql` (including the type 2 price history `dim_product_prices`, ADR-005), and 8 analytics views answer pricing questions. `etl/run_pipeline.py` rebuilds `data/processed/mercury.duckdb` from scratch (full refresh) or loads new monthly batches incrementally with a watermark table and idempotent merges (ADR-006). A pytest suite checks the result, and `etl/dashboard.py` publishes a static dashboard that CI deploys to GitHub Pages (see the README).

## Target State

The platform is expected to support:

- Local DuckDB development
- MotherDuck-backed cloud execution
- dbt-compatible SQL model organization
- Airflow-ready orchestration entry points
- Dashboard-ready analytical marts
- Future AI-assisted pricing intelligence workflows

## Layering

| Layer | Responsibility |
| --- | --- |
| Raw | Preserve source files without business transformations |
| Processed | Store cleaned and normalized local data assets |
| Staging | Standardize source-aligned structures |
| Warehouse | Build trusted business entities and facts |
| Analytics | Publish decision-ready pricing intelligence outputs |

## TODO

- Define real source systems and data contracts (the current sources are synthetic).
- Define refresh cadence (the incremental path loads monthly batches; nothing schedules it).
- Define deployment model.
- Define observability expectations.
