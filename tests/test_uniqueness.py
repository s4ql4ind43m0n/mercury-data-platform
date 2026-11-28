"""Uniqueness of primary keys and natural keys."""

from __future__ import annotations

import pytest

from tests.conftest import scalar

UNIQUE_KEYS = [
    ("dim_date", "date_key"),
    ("dim_date", "full_date"),
    ("dim_categories", "category_id"),
    ("dim_categories", "category_name"),
    ("dim_suppliers", "supplier_id"),
    ("dim_suppliers", "supplier_code"),
    ("dim_regions", "region_id"),
    ("dim_warehouses", "warehouse_id"),
    ("dim_warehouses", "warehouse_code"),
    ("dim_competitors", "competitor_id"),
    ("dim_competitors", "competitor_code"),
    ("dim_promotions", "promotion_id"),
    ("dim_promotions", "promotion_code"),
    ("dim_customers", "customer_id"),
    ("dim_customers", "customer_code"),
    ("dim_products", "product_id"),
    ("dim_products", "sku"),
    ("dim_product_prices", "price_version_key"),
    ("dim_product_prices", "product_id, valid_from"),
    ("dim_product_prices", "product_id, version_number"),
    ("stg_erp__price_changes", "price_change_id"),
    ("stg_erp__price_changes", "product_id, effective_date"),
    ("etl_load_state", "batch_id, table_name"),
    ("fact_sales", "sales_id"),
    ("fact_sales", "order_line_id"),
    ("fact_returns", "return_id"),
    ("fact_inventory_snapshot", "inventory_snapshot_id"),
    ("fact_inventory_snapshot", "snapshot_date_key, warehouse_id, product_id"),
    ("fact_competitor_prices", "competitor_price_id"),
    ("fact_competitor_prices", "competitor_id, product_id, region_id, observed_at"),
    ("stg_erp__order_lines", "order_line_id"),
    ("stg_erp__orders", "order_id"),
]


@pytest.mark.parametrize(("table", "key"), UNIQUE_KEYS, ids=[f"{t}({k})" for t, k in UNIQUE_KEYS])
def test_key_is_unique(con, table: str, key: str) -> None:
    duplicates = scalar(
        con,
        f"SELECT COUNT(*) FROM (SELECT {key} FROM {table} GROUP BY {key} HAVING COUNT(*) > 1)",
    )
    assert duplicates == 0


def test_one_inventory_row_per_product_warehouse_and_week(con) -> None:
    expected = scalar(
        con,
        """
        SELECT COUNT(DISTINCT snapshot_date_key)
             * (SELECT COUNT(*) FROM dim_products)
             * (SELECT COUNT(*) FROM dim_warehouses)
        FROM fact_inventory_snapshot
        """,
    )
    assert scalar(con, "SELECT COUNT(*) FROM fact_inventory_snapshot") == expected
