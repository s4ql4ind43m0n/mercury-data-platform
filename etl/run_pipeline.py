"""Run the Mercury pipeline end to end on DuckDB.

Steps:
  1. generate synthetic source extracts into <workdir>/data/raw (optional)
  2. build staging tables from the raw CSVs           (sql/staging)
  3. create the warehouse star schema                  (sql/ddl/schema.sql)
  4. load dimensions, then facts                       (sql/warehouse)
  5. create analytics views                            (sql/analytics)

The database file is rebuilt from scratch on every run (full refresh), so a
run is deterministic for a given seed and safe to repeat.

Usage (from the project root):
    python -m etl.run_pipeline                 # generate data and build
    python -m etl.run_pipeline --skip-generate # rebuild from existing CSVs
"""

from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path

import duckdb

from config.constants import ANALYTICS_MODELS, RAW_DIR, STAGING_MODELS, WAREHOUSE_MODELS
from config.logging_config import configure_logging
from config.settings import PROJECT_ROOT, get_settings
from data_generator.generate import write_extracts

logger = logging.getLogger("mercury.pipeline")

SQL_ROOT = PROJECT_ROOT / "sql"


def _run_sql_file(con: duckdb.DuckDBPyConnection, path: Path) -> None:
    con.execute(path.read_text(encoding="utf-8"))


def _row_count(con: duckdb.DuckDBPyConnection, relation: str) -> int:
    return int(con.execute(f"SELECT COUNT(*) FROM {relation}").fetchone()[0])


def build_database(db_path: Path, workdir: Path) -> dict[str, int]:
    """Build the DuckDB database from CSVs in <workdir>/data/raw.

    Returns {relation name: row count} for every staging table, warehouse
    table and analytics view.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    for stale in (db_path, db_path.with_name(db_path.name + ".wal")):
        stale.unlink(missing_ok=True)

    counts: dict[str, int] = {}
    con = duckdb.connect(str(db_path))
    try:
        # SQL files read 'data/raw/<file>.csv'; resolve those paths against workdir.
        con.execute("SET file_search_path = ?", [str(workdir)])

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
    finally:
        con.close()
    return counts


def run(db_path: Path, workdir: Path, seed: int, generate: bool = True) -> dict[str, int]:
    started = time.perf_counter()
    if generate:
        files = write_extracts(workdir / RAW_DIR, seed)
        logger.info("generated %d raw extracts in %s (seed %d)", len(files), workdir / RAW_DIR, seed)
    counts = build_database(db_path, workdir)
    logger.info("built %s in %.1fs", db_path, time.perf_counter() - started)
    return counts


def main(argv: list[str] | None = None) -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Build the Mercury DuckDB warehouse.")
    parser.add_argument("--db", type=Path, default=settings.duckdb_path, help="DuckDB file to (re)build.")
    parser.add_argument("--workdir", type=Path, default=PROJECT_ROOT, help="Directory that contains data/raw.")
    parser.add_argument("--seed", type=int, default=settings.seed, help="Seed for the data generator.")
    parser.add_argument("--skip-generate", action="store_true", help="Reuse the existing raw CSVs.")
    args = parser.parse_args(argv)

    configure_logging()
    run(args.db.resolve(), args.workdir.resolve(), args.seed, generate=not args.skip_generate)


if __name__ == "__main__":
    main()
