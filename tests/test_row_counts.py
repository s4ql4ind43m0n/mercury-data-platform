"""Row-count checks: every layer is populated and nothing is lost between layers."""

from __future__ import annotations

import pytest

from config.constants import ANALYTICS_MODELS, STAGING_MODELS, WAREHOUSE_MODELS
from tests.conftest import scalar


@pytest.mark.parametrize("relation", STAGING_MODELS + WAREHOUSE_MODELS + ANALYTICS_MODELS)
def test_relation_is_not_empty(con, relation: str) -> None:
    assert scalar(con, f"SELECT COUNT(*) FROM {relation}") > 0


@pytest.mark.parametrize(
    ("staging", "warehouse"),
    [
        ("stg_erp__categories", "dim_categories"),
        ("stg_erp__suppliers", "dim_suppliers"),
        ("stg_erp__regions", "dim_regions"),
        ("stg_erp__warehouses", "dim_warehouses"),
        ("stg_pricefeed__competitors", "dim_competitors"),
        ("stg_erp__promotions", "dim_promotions"),
        ("stg_erp__customers", "dim_customers"),
        ("stg_erp__products", "dim_products"),
        ("stg_erp__order_lines", "fact_sales"),
        ("stg_erp__returns", "fact_returns"),
        ("stg_erp__inventory_snapshots", "fact_inventory_snapshot"),
        ("stg_pricefeed__competitor_prices", "fact_competitor_prices"),
    ],
)
def test_warehouse_keeps_every_staging_row(con, staging: str, warehouse: str) -> None:
    assert scalar(con, f"SELECT COUNT(*) FROM {warehouse}") == scalar(con, f"SELECT COUNT(*) FROM {staging}")


@pytest.mark.parametrize(
    ("raw_file", "staging"),
    [
        ("erp__regions.csv", "stg_erp__regions"),
        ("erp__categories.csv", "stg_erp__categories"),
        ("erp__suppliers.csv", "stg_erp__suppliers"),
        ("erp__warehouses.csv", "stg_erp__warehouses"),
        ("erp__customers.csv", "stg_erp__customers"),
        ("erp__products.csv", "stg_erp__products"),
        ("erp__promotions.csv", "stg_erp__promotions"),
        ("erp__orders.csv", "stg_erp__orders"),
        ("erp__returns.csv", "stg_erp__returns"),
        ("erp__inventory_snapshots.csv", "stg_erp__inventory_snapshots"),
        ("pricefeed__competitors.csv", "stg_pricefeed__competitors"),
    ],
)
def test_staging_keeps_every_raw_row(con, build, raw_file: str, staging: str) -> None:
    raw_rows = scalar(con, f"SELECT COUNT(*) FROM read_csv('{build.raw(raw_file)}', header = true, all_varchar = true)")
    assert scalar(con, f"SELECT COUNT(*) FROM {staging}") == raw_rows


def test_order_line_duplicates_are_removed_not_lost(con, build) -> None:
    raw = f"read_csv('{build.raw('erp__order_lines.csv')}', header = true, all_varchar = true)"
    raw_rows = scalar(con, f"SELECT COUNT(*) FROM {raw}")
    raw_distinct_lines = scalar(con, f"SELECT COUNT(DISTINCT order_line_id) FROM {raw}")
    staged = scalar(con, "SELECT COUNT(*) FROM stg_erp__order_lines")
    assert raw_rows > raw_distinct_lines, "generator should inject re-sent lines"
    assert staged == raw_distinct_lines


def test_competitor_feed_duplicates_are_removed_not_lost(con, build) -> None:
    raw = f"read_csv('{build.raw('pricefeed__competitor_prices.csv')}', header = true, all_varchar = true)"
    raw_rows = scalar(con, f"SELECT COUNT(*) FROM {raw}")
    raw_distinct = scalar(con, f"SELECT COUNT(*) FROM (SELECT DISTINCT * FROM {raw})")
    staged = scalar(con, "SELECT COUNT(*) FROM stg_pricefeed__competitor_prices")
    assert raw_rows > raw_distinct, "generator should inject re-delivered observations"
    assert staged == raw_distinct


def test_runner_reports_the_same_counts_as_the_database(con, build) -> None:
    for relation, rows in build.counts.items():
        assert scalar(con, f"SELECT COUNT(*) FROM {relation}") == rows, relation


def test_price_change_resends_and_no_ops_are_removed_not_lost(con, build) -> None:
    raw = f"read_csv('{build.raw('erp__price_changes.csv')}', header = true, all_varchar = true)"
    raw_rows = scalar(con, f"SELECT COUNT(*) FROM {raw}")
    raw_ids = scalar(con, f"SELECT COUNT(DISTINCT price_change_id) FROM {raw}")
    raw_no_ops = scalar(
        con,
        f"""
        SELECT COUNT(DISTINCT price_change_id) FROM {raw}
        WHERE CAST(old_list_price AS DECIMAL(18, 4)) = CAST(new_list_price AS DECIMAL(18, 4))
          AND CAST(old_standard_cost AS DECIMAL(18, 4)) = CAST(new_standard_cost AS DECIMAL(18, 4))
        """,
    )
    staged = scalar(con, "SELECT COUNT(*) FROM stg_erp__price_changes")
    assert raw_rows > raw_ids, "generator should inject re-sent change records"
    assert raw_no_ops > 0, "generator should inject no-op re-saves"
    assert staged == raw_ids - raw_no_ops


def test_price_history_has_one_version_per_product_plus_one_per_change(con) -> None:
    assert scalar(con, "SELECT COUNT(*) FROM dim_product_prices") == scalar(
        con, "SELECT (SELECT COUNT(*) FROM stg_erp__products) + (SELECT COUNT(*) FROM stg_erp__price_changes)"
    )


def test_full_refresh_records_its_load_in_the_state_table(con) -> None:
    rows = con.execute("SELECT batch_id, load_mode, table_name, rows_inserted, row_count_after FROM etl_load_state").fetchall()
    assert {r[0] for r in rows} == {"2025-12"}
    assert {r[1] for r in rows} == {"full"}
    assert {r[2] for r in rows} == set(WAREHOUSE_MODELS)
    for _, _, table, inserted, after in rows:
        assert inserted == after == scalar(con, f"SELECT COUNT(*) FROM {table}"), table
