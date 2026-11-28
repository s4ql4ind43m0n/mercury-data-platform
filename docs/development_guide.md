# Development Guide

## Purpose

This guide defines local development expectations for Mercury Analytics.

## Local Setup

Create a local environment file from the template.

```bash
cp .env.example .env
```

Create the virtual environment, install the pinned dependencies, then run everything:

```bash
make setup   # .venv + pip install -r requirements.txt
make all     # generate data, build data/processed/mercury.duckdb, run the tests
make report  # print the analytics views
make incremental  # write the January 2026 batch and load it into the same database
make dashboard    # generate site/ from the database; open site/index.html
```

To add a model: write the SQL file in the right layer, add its name to the ordered list in `config/constants.py`, and add tests for its grain, keys and totals.

### Working with price history and incremental loads

- A table that the incremental path must update needs a file in `sql/incremental/` (listed in `INCREMENTAL_MODELS`) that only inserts rows that are not loaded yet, and a high-watermark expression in `HIGH_WATERMARKS`. `tests/test_incremental.py` then fails unless initial load + batch equals a full refresh for it.
- New raw files that a batch delivers go in `BATCH_FILES` (`data_generator/generate.py`) and `INCREMENTAL_STAGING_MODELS`. Staging SQL must read through `COALESCE(getvariable('mercury_raw_dir'), 'data/raw')`.
- Join facts to `dim_product_prices` with `event_date BETWEEN valid_from AND valid_to`; never to `dim_products` for a historical price or cost.
- Do not declare a `FOREIGN KEY` to `dim_product_prices` or update foreign-key columns of a referenced dimension in place: DuckDB rejects in-place updates of referenced rows (ADR-005). Test such references in `tests/test_referential_integrity.py` instead.
- Inspect a batch without loading it: `python -m data_generator --out /tmp/x --batch 2026-01`.

### Testing the tests

Before relying on a new rule, break the code it protects in a throwaway copy of the repository (never in your working tree) and confirm the suite fails, for example:

```bash
rsync -a --exclude .git --exclude data --exclude site ./ /tmp/mercury-mutant/
# edit a SQL file in /tmp/mercury-mutant, then:
(cd /tmp/mercury-mutant && python -m pytest -q)
rm -rf /tmp/mercury-mutant
```

### Dashboard

`etl/dashboard.py` writes plain HTML with inline SVG. Keep every number a query result, keep charts single-axis, and keep pages free of scripts and external assets (`tests/test_dashboard.py` checks this). Colour tokens are defined once in the `CSS` constant for light and dark.

## Development Standards

- Keep SQL scripts independently executable.
- Prefer SQL for transformations.
- Use Python only where orchestration or integration requires it.
- Keep generated data out of version control.
- Store secrets outside committed files.
- Document assumptions in project documentation.

## Deployment

CI (`.github/workflows/ci.yml`) runs `make all`, `make incremental` (twice), `make dashboard` and `make report` on every push and pull request and uploads the database, `site/` and the JUnit report. On pushes to `main`, the `deploy` job publishes `site/` to GitHub Pages; Pages must be enabled once in the repository settings with **Source: GitHub Actions**.

## TODO

- Add linting and formatting guidance.
- Add contribution workflow.
