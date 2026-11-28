# Database

The local warehouse is a single DuckDB file, `data/processed/mercury.duckdb`, built by:

```bash
make pipeline        # or: python -m etl.run_pipeline
```

- `make pipeline` rebuilds the file from scratch (full refresh); `make incremental` loads new batches from `data/raw/batches/` into it (see ADR-006). The file is git-ignored.
- `etl_load_state` records every load: batch id, mode, rows inserted and updated per table, high watermark.
- Override the location with `MERCURY_DUCKDB_PATH` (see `.env.example`).
- Open it read-only for analysis, for example `duckdb -readonly data/processed/mercury.duckdb`.
- Schema: `sql/ddl/schema.sql`. Relations by layer: README "Tables" section.

Not done yet: a MotherDuck target (the `MOTHERDUCK_*` variables are reserved but unused).
