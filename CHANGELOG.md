# Changelog

All notable changes to this project will be documented here.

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
