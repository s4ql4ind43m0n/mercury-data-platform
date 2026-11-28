"""Build the whole pipeline once per test session in a temporary directory.

Tests then query the resulting DuckDB file read-only. Nothing is written to the
repository's own data/ folder.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import duckdb
import pytest

from etl.run_pipeline import run

SEED = 42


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


def scalar(con: duckdb.DuckDBPyConnection, sql: str) -> object:
    return con.execute(sql).fetchone()[0]
