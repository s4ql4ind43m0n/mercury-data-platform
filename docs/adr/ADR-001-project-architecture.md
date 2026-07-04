# ADR-001: Project Architecture

## Status

Proposed

## Context

Mercury Analytics needs a professional repository layout that can support local development now and future production-style extensions.

## Decision

Use a layered project structure that separates configuration, documentation, SQL, ETL placeholders, tests, database assets, and dashboard artifacts.

## Consequences

The repository remains easy to navigate while leaving space for DuckDB, MotherDuck, dbt, Airflow, Docker, PostgreSQL, and AI-assisted workflows.

## Future Considerations

- Revisit folder boundaries when dbt models are introduced.
- Revisit orchestration boundaries when Airflow is added.
- Define ownership rules for production deployment assets.
