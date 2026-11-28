"""Run the Mercury pipeline on DuckDB, as a full refresh or an incremental load.

Full refresh (default):
  1. generate synthetic source extracts into <workdir>/data/raw (optional)
  2. build staging tables from the raw CSVs           (sql/staging)
  3. create the warehouse star schema                  (sql/ddl/schema.sql)
  4. load dimensions, then facts                       (sql/warehouse)
  5. create analytics views                            (sql/analytics)
  6. record the load in etl_load_state

  The database file is rebuilt from scratch, so a run is deterministic for a
  given seed and safe to repeat.

Incremental (--mode incremental), on an existing database:
  1. write the batch folders <workdir>/data/raw/batches/<YYYY-MM> (optional)
  2. skip batches at or below the watermark (the latest batch in etl_load_state)
  3. per batch, in one transaction: stage the batch files into the `incoming`
     schema with the same staging SQL, merge them into the warehouse
     (sql/incremental), refresh the views and record the batch in etl_load_state

  Every incremental statement skips rows that are already loaded, so re-running
  a batch (even with --force) inserts nothing.

Usage (from the project root):
    python -m etl.run_pipeline                        # generate data and rebuild
    python -m etl.run_pipeline --skip-generate        # rebuild from existing CSVs
    python -m etl.run_pipeline --mode incremental     # write and load new batches
"""

from __future__ import annotations

import argparse
import logging
import time
from datetime import datetime
from pathlib import Path

import duckdb

from config.constants import (
    ANALYTICS_MODELS,
    HIGH_WATERMARKS,
    INCREMENTAL_MODELS,
    INCREMENTAL_STAGING_MODELS,
    RAW_DIR,
    STAGING_MODELS,
    WAREHOUSE_MODELS,
)
from config.logging_config import configure_logging
from config.settings import PROJECT_ROOT, get_settings
from data_generator.generate import BATCH_DIR, BATCHES, write_batch, write_extracts

logger = logging.getLogger("mercury.pipeline")

SQL_ROOT = PROJECT_ROOT / "sql"
INCOMING_SCHEMA = "incoming"


def _run_sql_file(con: duckdb.DuckDBPyConnection, path: Path) -> None:
    con.execute(path.read_text(encoding="utf-8"))


def _row_count(con: duckdb.DuckDBPyConnection, relation: str) -> int:
    return int(con.execute(f"SELECT COUNT(*) FROM {relation}").fetchone()[0])


def _set_raw_dir(con: duckdb.DuckDBPyConnection, raw_dir: Path) -> None:
    # Staging SQL reads COALESCE(getvariable('mercury_raw_dir'), 'data/raw') || '/<file>.csv'.
    con.execute("SET VARIABLE mercury_raw_dir = ?", [str(raw_dir)])


def _record_state(
    con: duckdb.DuckDBPyConnection,
    batch_id: str,
    mode: str,
    tables: tuple[str, ...],
    before: dict[str, int],
    updated: dict[str, int],
) -> None:
    """Upsert one etl_load_state row per table. Re-applying a batch (--force) adds
    its (normally zero) row deltas to the existing record instead of replacing it."""
    loaded_at = datetime.now().replace(microsecond=0)
    for table in tables:
        after = _row_count(con, table)
        watermark = None
        if table in HIGH_WATERMARKS:
            watermark = con.execute(f"SELECT CAST({HIGH_WATERMARKS[table]} AS TIMESTAMP) FROM {table}").fetchone()[0]
        con.execute(
            """
            INSERT INTO etl_load_state VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (batch_id, table_name) DO UPDATE SET
                rows_inserted = etl_load_state.rows_inserted + excluded.rows_inserted,
                rows_updated = etl_load_state.rows_updated + excluded.rows_updated,
                row_count_after = excluded.row_count_after,
                high_watermark = excluded.high_watermark,
                loaded_at = excluded.loaded_at
            """,
            [batch_id, table, mode, after - before.get(table, 0), updated.get(table, 0), after, watermark, loaded_at],
        )


def build_database(db_path: Path, workdir: Path) -> dict[str, int]:
    """Full refresh: build the DuckDB database from CSVs in <workdir>/data/raw.

    Returns {relation name: row count} for every staging table, warehouse
    table and analytics view.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    for stale in (db_path, db_path.with_name(db_path.name + ".wal")):
        stale.unlink(missing_ok=True)

    counts: dict[str, int] = {}
    con = duckdb.connect(str(db_path))
    try:
        # SQL files default to the relative 'data/raw/<file>.csv'; point them at workdir.
        con.execute("SET file_search_path = ?", [str(workdir)])
        _set_raw_dir(con, workdir / RAW_DIR)

        for name in STAGING_MODELS:
            _run_sql_file(con, SQL_ROOT / "staging" / f"{name}.sql")
            counts[name] = _row_count(con, name)
            logger.info("staging   %-36s %8d rows", name, counts[name])

        _run_sql_file(con, SQL_ROOT / "ddl" / "schema.sql")
        for name in WAREHOUSE_MODELS:
            _run_sql_file(con, SQL_ROOT / "warehouse" / f"{name}.sql")
            counts[name] = _row_count(con, name)
            logger.info("warehouse %-36s %8d rows", name, counts[name])

        for name in ANALYTICS_MODELS:
            _run_sql_file(con, SQL_ROOT / "analytics" / f"{name}.sql")
            counts[name] = _row_count(con, name)
            logger.info("analytics %-36s %8d rows", name, counts[name])

        # The extract's batch id is the month of its latest order.
        batch_id = con.execute("SELECT strftime(MAX(order_date), '%Y-%m') FROM stg_erp__orders").fetchone()[0]
        _record_state(con, batch_id, "full", WAREHOUSE_MODELS, {}, {})
        logger.info("recorded full load as batch %s in etl_load_state", batch_id)
    finally:
        con.close()
    return counts


def _changed_rows(con: duckdb.DuckDBPyConnection, table: str) -> int:
    """Rows of the pre-load copy that no longer exist unchanged (updated in place)."""
    return int(con.execute(f"SELECT COUNT(*) FROM (SELECT * FROM before_{table} EXCEPT ALL SELECT * FROM {table})").fetchone()[0])


def load_batch(con: duckdb.DuckDBPyConnection, batch_dir: Path, batch_id: str) -> dict[str, int]:
    """Stage one batch into `incoming` and merge it into the warehouse, atomically."""
    con.execute("BEGIN TRANSACTION")
    try:
        _set_raw_dir(con, batch_dir)
        con.execute(f"CREATE SCHEMA IF NOT EXISTS {INCOMING_SCHEMA}")
        con.execute(f"SET schema = '{INCOMING_SCHEMA}'")
        con.execute(f"SET search_path = '{INCOMING_SCHEMA},main'")
        try:
            for name in INCREMENTAL_STAGING_MODELS:
                _run_sql_file(con, SQL_ROOT / "staging" / f"{name}.sql")
                logger.info("batch %s staging %-30s %8d rows", batch_id, name, _row_count(con, f"{INCOMING_SCHEMA}.{name}"))
        finally:
            con.execute("SET schema = 'main'")
            con.execute("RESET search_path")

        before: dict[str, int] = {}
        for name in INCREMENTAL_MODELS:
            before[name] = _row_count(con, name)
            con.execute(f"CREATE OR REPLACE TEMP TABLE before_{name} AS SELECT * FROM {name}")

        inserted: dict[str, int] = {}
        updated: dict[str, int] = {}
        for name in INCREMENTAL_MODELS:
            _run_sql_file(con, SQL_ROOT / "incremental" / f"{name}.sql")
            inserted[name] = _row_count(con, name) - before[name]
            updated[name] = _changed_rows(con, name)
            logger.info("batch %s merge   %-30s %+8d rows, %d updated", batch_id, name, inserted[name], updated[name])

        for name in ANALYTICS_MODELS:
            _run_sql_file(con, SQL_ROOT / "analytics" / f"{name}.sql")

        _record_state(con, batch_id, "incremental", INCREMENTAL_MODELS, before, updated)
        for name in INCREMENTAL_MODELS:
            con.execute(f"DROP TABLE before_{name}")
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    # The batch's staging copies are only needed during the load.
    con.execute(f"DROP SCHEMA {INCOMING_SCHEMA} CASCADE")
    return inserted


def load_increments(db_path: Path, workdir: Path, force: bool = False) -> dict[str, dict[str, int]]:
    """Load every batch folder above the watermark. Returns {batch id: {table: rows inserted}}."""
    if not db_path.exists():
        raise FileNotFoundError(f"{db_path} does not exist; run a full refresh first")
    batch_root = workdir / RAW_DIR / BATCH_DIR
    batches = sorted(p for p in batch_root.glob("*") if p.is_dir()) if batch_root.exists() else []
    results: dict[str, dict[str, int]] = {}
    con = duckdb.connect(str(db_path))
    try:
        con.execute("SET file_search_path = ?", [str(workdir)])
        watermark = con.execute("SELECT MAX(batch_id) FROM etl_load_state").fetchone()[0]
        logger.info("watermark (latest batch loaded): %s; batches found: %s", watermark, [b.name for b in batches] or "none")
        for batch_dir in batches:
            if watermark is not None and batch_dir.name <= watermark and not force:
                logger.info("batch %s skipped: at or below the watermark", batch_dir.name)
                continue
            results[batch_dir.name] = load_batch(con, batch_dir, batch_dir.name)
            watermark = max(watermark or "", batch_dir.name)
    finally:
        con.close()
    return results


def run(db_path: Path, workdir: Path, seed: int, generate: bool = True) -> dict[str, int]:
    """Full refresh (kept as the default entry point used by the tests)."""
    started = time.perf_counter()
    if generate:
        files = write_extracts(workdir / RAW_DIR, seed)
        logger.info("generated %d raw extracts in %s (seed %d)", len(files), workdir / RAW_DIR, seed)
    counts = build_database(db_path, workdir)
    logger.info("built %s in %.1fs", db_path, time.perf_counter() - started)
    return counts


def run_incremental(db_path: Path, workdir: Path, seed: int, generate: bool = True, force: bool = False) -> dict[str, dict[str, int]]:
    started = time.perf_counter()
    if generate:
        for batch in BATCHES:
            files = write_batch(workdir / RAW_DIR, batch, seed)
            logger.info("generated batch %s: %d extracts (seed %d)", batch, len(files), seed)
    results = load_increments(db_path, workdir, force=force)
    logger.info("incremental load of %s finished in %.1fs (%d batch(es) loaded)", db_path, time.perf_counter() - started, len(results))
    return results


def main(argv: list[str] | None = None) -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Build or incrementally update the Mercury DuckDB warehouse.")
    parser.add_argument("--db", type=Path, default=settings.duckdb_path, help="DuckDB file to build or update.")
    parser.add_argument("--workdir", type=Path, default=PROJECT_ROOT, help="Directory that contains data/raw.")
    parser.add_argument("--seed", type=int, default=settings.seed, help="Seed for the data generator.")
    parser.add_argument("--mode", choices=("full", "incremental"), default="full", help="Full refresh (default) or incremental load.")
    parser.add_argument("--skip-generate", action="store_true", help="Reuse the existing raw CSVs / batch folders.")
    parser.add_argument("--force", action="store_true", help="Incremental only: re-apply batches at or below the watermark.")
    args = parser.parse_args(argv)

    configure_logging()
    if args.mode == "full":
        run(args.db.resolve(), args.workdir.resolve(), args.seed, generate=not args.skip_generate)
    else:
        run_incremental(args.db.resolve(), args.workdir.resolve(), args.seed, generate=not args.skip_generate, force=args.force)


if __name__ == "__main__":
    main()
