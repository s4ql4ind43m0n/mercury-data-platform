"""Build the pipeline once per test session in temporary directories.

* ``build``: full refresh of the initial extract (2025); most tests use it.
* ``incremental_build``: the same initial load followed by an incremental load
  of the January 2026 batch.
* ``cumulative_build``: one full refresh of a single extract covering 2025 and
  January 2026; it must equal ``incremental_build``.

Tests query the DuckDB files read-only. Nothing is written to the repository's
own data/ folder.
"""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import duckdb
import pytest

from config.constants import RAW_DIR
from data_generator.generate import write_batch, write_extracts
from etl.run_pipeline import build_database, load_increments, run

SEED = 42
BATCH = "2026-01"


@dataclass(frozen=True)
class Build:
    workdir: Path
    db_path: Path
    counts: dict[str, int]

    def raw(self, file_name: str) -> str:
        return str(self.workdir / "data" / "raw" / file_name)


@pytest.fixture(scope="session")
def build(tmp_path_factory: pytest.TempPathFactory) -> Build:
    workdir = tmp_path_factory.mktemp("mercury")
    db_path = workdir / "mercury.duckdb"
    counts = run(db_path, workdir, SEED, generate=True)
    return Build(workdir=workdir, db_path=db_path, counts=counts)


@pytest.fixture(scope="session")
def con(build: Build) -> Iterator[duckdb.DuckDBPyConnection]:
    connection = duckdb.connect(str(build.db_path), read_only=True)
    yield connection
    connection.close()


@dataclass(frozen=True)
class IncrementalBuild:
    workdir: Path
    db_path: Path
    initial_db_path: Path
    inserted: dict[str, int]

    def batch_raw(self, file_name: str) -> str:
        return str(self.workdir / RAW_DIR / "batches" / BATCH / file_name)


@pytest.fixture(scope="session")
def incremental_build(build: Build, tmp_path_factory: pytest.TempPathFactory) -> IncrementalBuild:
    """Copy of the initial build plus the January 2026 batch loaded incrementally."""
    workdir = tmp_path_factory.mktemp("mercury_incremental")
    shutil.copytree(build.workdir / RAW_DIR, workdir / RAW_DIR)
    write_batch(workdir / RAW_DIR, BATCH, SEED)
    db_path = workdir / "mercury.duckdb"
    shutil.copy(build.db_path, db_path)
    results = load_increments(db_path, workdir)
    return IncrementalBuild(workdir=workdir, db_path=db_path, initial_db_path=build.db_path, inserted=results[BATCH])


@pytest.fixture(scope="session")
def cumulative_build(tmp_path_factory: pytest.TempPathFactory) -> Build:
    """One full refresh over a single extract that already includes January 2026."""
    workdir = tmp_path_factory.mktemp("mercury_cumulative")
    write_extracts(workdir / RAW_DIR, SEED, through=BATCH)
    db_path = workdir / "mercury.duckdb"
    counts = build_database(db_path, workdir)
    return Build(workdir=workdir, db_path=db_path, counts=counts)


@pytest.fixture(scope="session")
def inc_con(incremental_build: IncrementalBuild) -> Iterator[duckdb.DuckDBPyConnection]:
    connection = duckdb.connect(str(incremental_build.db_path), read_only=True)
    yield connection
    connection.close()


def scalar(con: duckdb.DuckDBPyConnection, sql: str) -> object:
    return con.execute(sql).fetchone()[0]
