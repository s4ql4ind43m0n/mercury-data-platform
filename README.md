# Mercury Analytics

Mercury Analytics is a production-style internal data platform for pricing intelligence.

The project is designed to show how a real data team would structure ingestion, transformation, quality checks, analytical marts, and operational documentation using DuckDB, SQL, and Python where necessary.

## Purpose

Mercury Analytics supports pricing decisions by organizing raw commercial data into trusted analytical datasets.

The platform is expected to evolve toward AI-assisted pricing intelligence, including competitor monitoring, demand signals, pricing recommendations, and natural language analysis workflows.

## Current Scope

- Local analytical data platform using DuckDB
- SQL-first transformation workflow
- Clear separation between raw, processed, warehouse, and analytics layers
- Independently executable SQL scripts
- Python used only for orchestration, file handling, or tasks that SQL cannot handle cleanly
- Documentation that explains assumptions, operating decisions, and future architecture

## Repository Structure

```text
mercury-data-platform/
├── data/
│   ├── raw/
│   ├── processed/
│   └── archive/
├── sql/
│   ├── staging/
│   ├── warehouse/
│   └── analytics/
├── etl/
├── docs/
├── notebooks/
├── dashboard/
├── screenshots/
├── tests/
├── README.md
├── requirements.txt
├── .gitignore
└── LICENSE
```

## Architecture

Mercury Analytics follows a layered data architecture.

| Layer | Path | Responsibility |
| --- | --- | --- |
| Raw | `data/raw/` | Source files stored without business transformations |
| Processed | `data/processed/` | Cleaned files or DuckDB-ready extracts |
| Staging | `sql/staging/` | Source-aligned SQL models with light typing and standardization |
| Warehouse | `sql/warehouse/` | Business entities, facts, dimensions, and reusable core models |
| Analytics | `sql/analytics/` | Decision-ready marts for dashboards, analysis, and pricing workflows |
| ETL | `etl/` | Python entry points for orchestration and file movement |
| Tests | `tests/` | Data quality checks and regression checks |

## Engineering Standards

- SQL is preferred for transformations.
- Python is reserved for orchestration, validation, filesystem operations, and integrations.
- Every SQL script must be independently executable.
- Every Python module must expose a clear entry point.
- Paths must be relative to the project root.
- Configuration must be separated from business logic.
- Environment-specific values must be read from environment variables.
- Scripts should be deterministic and safe to rerun.
- Transformations should be small, readable, and composable.

## Naming Conventions

| Object | Convention | Example |
| --- | --- | --- |
| Staging SQL | `stg_<source>__<entity>.sql` | `stg_shopify__orders.sql` |
| Warehouse SQL | `<entity_type>_<entity_name>.sql` | `fact_order_lines.sql` |
| Analytics SQL | `<domain>_<metric_or_use_case>.sql` | `pricing_margin_opportunities.sql` |
| Python modules | Snake case | `load_raw_files.py` |
| DuckDB database | Snake case | `mercury.duckdb` |

## Assumptions

- The first implementation runs locally with DuckDB.
- MotherDuck support will be added through environment-driven connection configuration.
- Source data will initially arrive as CSV or Parquet files.
- Raw files are immutable once landed.
- Processed files may be regenerated from raw sources.
- Analytical outputs should be reproducible from committed SQL and documented source files.
- Future dbt compatibility requires SQL models to remain modular and model-oriented.
- Future Airflow compatibility requires Python scripts to remain callable from external schedulers.
- Future PostgreSQL compatibility requires SQL to avoid DuckDB-only features unless clearly justified.
- Future LangChain compatibility requires analytics outputs to be documented and semantically meaningful.

## Local Development

Expected local tools:

- DuckDB
- Python 3.11+
- Git
- VS Code

Environment variables should be stored outside version control.

```bash
MERCURY_ENV=local
MERCURY_DUCKDB_PATH=data/processed/mercury.duckdb
MOTHERDUCK_TOKEN=
```

## Execution Principles

SQL scripts should be runnable from the project root.

```bash
duckdb data/processed/mercury.duckdb < sql/staging/example.sql
```

Python scripts should be runnable as modules or direct scripts.

```bash
python etl/example_job.py
```

## Data Quality Expectations

The platform should validate:

- Required columns
- Data types
- Primary key uniqueness
- Referential integrity
- Accepted value ranges
- Duplicate source records
- Null handling for business-critical fields
- Metric reconciliation between warehouse and analytics layers

## Future Roadmap

- Add baseline DuckDB setup scripts
- Add sample raw pricing and competitor datasets
- Build staging models
- Build warehouse facts and dimensions
- Add analytics marts for pricing intelligence
- Add data quality tests
- Add MotherDuck connection support
- Add dbt-compatible model organization
- Add Airflow-ready orchestration entry points
- Add dashboard layer
- Add AI-assisted pricing analysis workflows

## License

This project is intended for portfolio and educational use until a formal license is added.
