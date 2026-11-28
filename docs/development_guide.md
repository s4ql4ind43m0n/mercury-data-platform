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
```

To add a model: write the SQL file in the right layer, add its name to the ordered list in `config/constants.py`, and add tests for its grain, keys and totals.

## Development Standards

- Keep SQL scripts independently executable.
- Prefer SQL for transformations.
- Use Python only where orchestration or integration requires it.
- Keep generated data out of version control.
- Store secrets outside committed files.
- Document assumptions in project documentation.

## TODO

- Add linting and formatting guidance.
- Add contribution workflow.
- Add release and deployment notes.
