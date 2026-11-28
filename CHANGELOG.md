# Changelog

All notable changes to this project will be documented here.

## [0.3.0] - 2026-11-28

### Added

- List-price change events in the generator (`data_generator/pricing.py`, raw `erp__price_changes.csv`): 32 changes on 25 products in 2025 and 4 in January 2026; order lines priced at the list price valid on the order date; demand responds to price
- `stg_erp__price_changes` (de-duplication, no-op removal, reason normalisation) and `dim_product_prices`, a type 2 price history with surrogate key, validity window and `is_current` (ADR-005)
- `fact_sales.price_version_key`; fact unit costs taken from the version valid on the event date
- Incremental mode: `python -m etl.run_pipeline --mode incremental` / `make incremental`, batch folders `data/raw/batches/<YYYY-MM>`, the `etl_load_state` watermark table, `sql/incremental/` merges (MERGE, SCD2 close and append, `INSERT ... WHERE NOT EXISTS`), one transaction per batch (ADR-006)
- Generator `--batch 2026-01` and `--through 2026-01`; one simulation cut into deliveries by event date, with a one-day overlap
- Analytics views `pricing_price_change_impact`, `pricing_competitor_gap_trend`, `pricing_realized_vs_list`
- Static dashboard (`make dashboard`, `etl/dashboard.py`) with overview, pricing, inventory and data-quality pages; publish-time checks (`etl/checks.py`)
- CI builds the incremental load and the dashboard and uploads the database and site as an artifact; a `deploy` job publishes `site/` to GitHub Pages from `main`
- Tests: SCD2 invariants, incremental equivalence and idempotency, view reconciliation, dashboard (208 to 307 tests)
- ADR-005, ADR-006; README sections for price history, incremental loading and the dashboard; screenshots in `docs/screenshots/`

### Changed

- `pricing_competitor_price_gap` compares each observation with the list price valid on its observation date
- `dim_date` rows come from the `dim_date_rows` table macro, shared with the incremental load
- Staging reads `COALESCE(getvariable('mercury_raw_dir'), 'data/raw')`, so the runner can point it at a batch folder
- Returns are delivered with the extract covering their return date; the 2025 extract no longer contains January 2026 returns
- The generator uses an independent random stream per extract; all generated figures differ from 0.2.0
- `make test` writes a JUnit report to `reports/`

## [0.2.0] - 2026-11-28

### Added

- Synthetic data generator for ERP and price-feed extracts, deterministic by seed (`data_generator/`)
- 13 DuckDB staging models, 13 warehouse loads and 5 analytics views (`sql/`)
- Pipeline runner and report CLI (`etl/run_pipeline.py`, `etl/report.py`); settings from environment variables
- Data-quality suite: 208 pytest checks (`tests/`)
- Makefile targets that run end to end (`make all`), GitHub Actions CI
- ADR-004, data dictionary contents, README rewrite with lineage diagram and sample output

### Changed

- Requirements pinned; `faker` and `rich` removed (not used)
- ADR-003 marked as superseded by ADR-004

### Removed

- Empty placeholder folders (`assets/`, `dashboard/`, `notebooks/`, `screenshots/`, `scripts/`, `data/archive/`, `sql/dml/`, `sql/views/`, `etl/extract|load|transform/`)

## [0.1.0] - Initial Project Setup

### Added

- Repository scaffold
- Documentation
- Project architecture
- Folder structure
- Environment configuration
