# Development Guide

## Purpose

This guide defines local development expectations for Mercury Analytics.

## Local Setup

Create a local environment file from the template.

```bash
cp .env.example .env
```

Install Python dependencies after a virtual environment is created.

```bash
pip install -r requirements.txt
```

## Development Standards

- Keep SQL scripts independently executable.
- Prefer SQL for transformations.
- Use Python only where orchestration or integration requires it.
- Keep generated data out of version control.
- Store secrets outside committed files.
- Document assumptions in project documentation.

## TODO

- Add DuckDB initialization instructions.
- Add test execution instructions.
- Add linting and formatting guidance.
- Add contribution workflow.
- Add release and deployment notes.
