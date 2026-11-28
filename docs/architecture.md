# Architecture

## Purpose

This document describes the intended technical architecture for Mercury Analytics.

## Current State

As of November 2026 the platform runs end to end locally: synthetic ERP and price-feed extracts land as CSV in `data/raw`, 13 staging models type and clean them, 13 warehouse loads populate the star schema in `sql/ddl/schema.sql`, and 5 analytics views answer pricing questions. `etl/run_pipeline.py` rebuilds `data/processed/mercury.duckdb` from scratch on every run and a pytest suite checks the result (see ADR-004 and the README).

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
- Define refresh cadence.
- Define deployment model.
- Define observability expectations.
