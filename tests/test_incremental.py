"""Incremental loading: initial load + January batch == one full refresh, and idempotent.

The batch re-sends the last day of the previous delivery (orders, order lines,
competitor observations), so a load that does not skip existing rows fails here.
"""

from __future__ import annotations

import shutil

import duckdb
import pytest

from config.constants import ANALYTICS_MODELS, INCREMENTAL_MODELS, RAW_DIR, WAREHOUSE_MODELS
from etl.run_pipeline import load_increments
from tests.conftest import BATCH, scalar


def _rows(con: duckdb.DuckDBPyConnection, relation: str) -> list[tuple]:
    return sorted(con.execute(f"SELECT * FROM {relation}").fetchall(), key=repr)


@pytest.fixture(scope="module")
def cum_con(cumulative_build):
    connection = duckdb.connect(str(cumulative_build.db_path), read_only=True)
    yield connection
    connection.close()


@pytest.mark.parametrize("relation", WAREHOUSE_MODELS + ANALYTICS_MODELS)
def test_initial_plus_incremental_equals_full_refresh(inc_con, cum_con, relation: str) -> None:
    assert _rows(inc_con, relation) == _rows(cum_con, relation), relation


def test_batch_added_rows_to_every_fact(incremental_build) -> None:
    for table in ("fact_sales", "fact_returns", "fact_inventory_snapshot", "fact_competitor_prices", "dim_product_prices", "dim_date"):
        assert incremental_build.inserted[table] > 0, table


def test_overlapping_rows_were_skipped_not_duplicated(inc_con, incremental_build) -> None:
    """Order lines and observations of 31 Dec 2025 are in the batch and already loaded."""
    raw = f"read_csv('{incremental_build.batch_raw('erp__order_lines.csv')}', header = true, all_varchar = true)"
    batch_lines = scalar(inc_con, f"SELECT COUNT(DISTINCT order_line_id) FROM {raw}")
    overlap = scalar(inc_con, f"SELECT COUNT(DISTINCT order_line_id) FROM {raw} WHERE order_line_id IN (SELECT order_line_id FROM fact_sales WHERE created_at < TIMESTAMP '2026-01-01')")
    assert overlap > 0
    assert incremental_build.inserted["fact_sales"] == batch_lines - overlap


def test_returns_can_refer_to_sales_from_the_earlier_delivery(inc_con) -> None:
    late = scalar(
        inc_con,
        """
        SELECT COUNT(*) FROM fact_returns r JOIN fact_sales s ON r.sales_id = s.sales_id
        WHERE r.return_date_key >= 20260101 AND s.order_date_key < 20260101
        """,
    )
    assert late > 0


def test_state_table_records_the_batch(inc_con, incremental_build) -> None:
    rows = inc_con.execute(
        "SELECT table_name, load_mode, rows_inserted, row_count_after, high_watermark FROM etl_load_state WHERE batch_id = ?",
        [BATCH],
    ).fetchall()
    assert {r[0] for r in rows} == set(INCREMENTAL_MODELS)
    for table, mode, inserted, after, watermark in rows:
        assert mode == "incremental"
        assert inserted == incremental_build.inserted[table], table
        assert after == scalar(inc_con, f"SELECT COUNT(*) FROM {table}"), table
        assert watermark is not None and watermark.year == 2026, table
    updated = dict(inc_con.execute("SELECT table_name, rows_updated FROM etl_load_state WHERE batch_id = ?", [BATCH]).fetchall())
    changed_products = scalar(inc_con, "SELECT COUNT(DISTINCT product_id) FROM dim_product_prices WHERE valid_from >= DATE '2026-01-01'")
    assert updated["dim_product_prices"] == changed_products  # one closed version per changed product
    assert updated["fact_sales"] == 0  # facts are insert-only


def _copy(incremental_build, tmp_path):
    workdir = tmp_path / "w"
    shutil.copytree(incremental_build.workdir / RAW_DIR, workdir / RAW_DIR)
    db_path = workdir / "mercury.duckdb"
    shutil.copy(incremental_build.db_path, db_path)
    return workdir, db_path


def _snapshot(db_path) -> dict[str, list[tuple]]:
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        return {t: _rows(con, t) for t in WAREHOUSE_MODELS}
    finally:
        con.close()


def test_rerun_skips_batches_at_or_below_the_watermark(incremental_build, tmp_path) -> None:
    workdir, db_path = _copy(incremental_build, tmp_path)
    before = _snapshot(db_path)
    assert load_increments(db_path, workdir) == {}
    assert _snapshot(db_path) == before


def test_forced_reload_of_the_same_batch_inserts_nothing(incremental_build, tmp_path) -> None:
    """Row-level idempotency: with the watermark bypassed, every statement still skips existing rows."""
    workdir, db_path = _copy(incremental_build, tmp_path)
    before = _snapshot(db_path)
    results = load_increments(db_path, workdir, force=True)
    assert set(results[BATCH].values()) == {0}
    assert _snapshot(db_path) == before


def test_batch_already_in_a_full_refresh_is_skipped(cumulative_build, incremental_build, tmp_path) -> None:
    """A full refresh through January records watermark 2026-01, so the batch is not loaded again."""
    workdir = tmp_path / "w"
    shutil.copytree(cumulative_build.workdir / RAW_DIR, workdir / RAW_DIR)
    shutil.copytree(incremental_build.workdir / RAW_DIR / "batches", workdir / RAW_DIR / "batches")
    db_path = workdir / "mercury.duckdb"
    shutil.copy(cumulative_build.db_path, db_path)
    assert load_increments(db_path, workdir) == {}


def test_back_dated_price_change_rolls_back_the_whole_batch(incremental_build, tmp_path) -> None:
    """A change dated before the current version cannot be appended; nothing of the batch is kept."""
    workdir = tmp_path / "w"
    shutil.copytree(incremental_build.workdir / RAW_DIR, workdir / RAW_DIR)
    db_path = workdir / "mercury.duckdb"
    shutil.copy(incremental_build.initial_db_path, db_path)
    changes = workdir / RAW_DIR / "batches" / BATCH / "erp__price_changes.csv"
    lines = changes.read_text().splitlines()
    header, first = lines[0].split(","), lines[1].split(",")
    first[header.index("effective_date")] = "2024-01-01"
    changes.write_text("\n".join([lines[0], ",".join(first), *lines[2:]]) + "\n")
    before = _snapshot(db_path)
    with pytest.raises(duckdb.Error, match="back-dated price change"):
        load_increments(db_path, workdir)
    assert _snapshot(db_path) == before
