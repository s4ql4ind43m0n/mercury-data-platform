# ADR-002: Data Model

## Status

Proposed. The star schema in `sql/ddl/schema.sql` (9 dimensions, 4 facts) implements it; see the data dictionary.

## Context

Mercury Analytics will eventually model pricing, product, competitor, and commercial performance data.

## Decision

Keep data model documentation separate from SQL implementation until source systems, business entities, and metric definitions are confirmed.

## Consequences

The project avoids premature schema design while still reserving a clear place for future modeling decisions.

## Future Considerations

- Define source-aligned staging models.
- Define warehouse facts and dimensions.
- Define analytics marts for pricing decisions.
- Document metric definitions before dashboard implementation.
