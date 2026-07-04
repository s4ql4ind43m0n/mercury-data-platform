# Architecture

## Purpose

This document describes the intended technical architecture for Mercury Analytics.

## Current State

Mercury Analytics starts as a local DuckDB-based analytical platform with a SQL-first transformation workflow.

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

- Define source systems.
- Define data contracts.
- Define refresh cadence.
- Define deployment model.
- Define observability expectations.
