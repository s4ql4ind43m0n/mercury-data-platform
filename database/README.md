# Database

The local warehouse is a single DuckDB file, `data/processed/mercury.duckdb`, built by:

```bash
make pipeline        # or: python -m etl.run_pipeline
```

- The file is rebuilt from scratch on every run (full refresh) and is git-ignored.
- Override the location with `MERCURY_DUCKDB_PATH` (see `.env.example`).
- Open it read-only for analysis, for example `duckdb -readonly data/processed/mercury.duckdb`.
- Schema: `sql/ddl/schema.sql`. Relations by layer: README "Tables" section.

Not done yet: a MotherDuck target (the `MOTHERDUCK_*` variables are reserved but unused).
