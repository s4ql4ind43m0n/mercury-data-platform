# ADR-003: ETL Strategy

## Status

Proposed

## Context

Mercury Analytics requires an ingestion and transformation strategy that starts locally but can later support scheduled production workflows.

## Decision

Reserve ETL package boundaries for extract, transform, and load concerns while avoiding executable pipeline logic until requirements are defined.

## Consequences

The repository can grow toward Airflow or another orchestrator without committing to pipeline behavior too early.

## Future Considerations

- Define ingestion contracts.
- Define orchestration entry points.
- Define retry and failure handling standards.
- Define observability requirements.
