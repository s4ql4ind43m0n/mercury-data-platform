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
