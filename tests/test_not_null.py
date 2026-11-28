"""Null checks on business-critical columns.

Warehouse NOT NULL constraints are enforced by DuckDB on load; these checks
also cover staging, where there are no constraints, and assert the columns a
join could have left empty (unresolved codes become NULL in a LEFT JOIN).
"""

from __future__ import annotations

import pytest

from tests.conftest import scalar

REQUIRED_COLUMNS = {
    "stg_erp__warehouses": ["warehouse_id", "region_id"],
    "stg_erp__customers": ["customer_id", "customer_code", "customer_segment", "region_id", "customer_status"],
    "stg_erp__products": ["product_id", "sku", "category_id", "supplier_id", "standard_cost", "list_price"],
    "stg_erp__orders": ["order_id", "customer_id", "order_ts"],
    "stg_erp__order_lines": ["order_line_id", "order_id", "product_id", "quantity", "unit_price", "discount_amount"],
    "stg_erp__returns": ["return_id", "order_line_id", "return_ts", "quantity_returned", "refund_unit_amount"],
    "stg_erp__inventory_snapshots": ["snapshot_date", "warehouse_id", "product_id", "quantity_on_hand", "reorder_point"],
    "stg_pricefeed__competitor_prices": ["competitor_id", "product_id", "region_id", "competitor_price", "observed_at"],
    "fact_sales": ["sales_id", "order_date_key", "product_id", "customer_id", "region_id", "unit_cost"],
    "fact_returns": ["sales_id", "return_date_key", "product_id", "customer_id", "region_id"],
    "fact_inventory_snapshot": ["supplier_id", "warehouse_id", "unit_cost"],
    "fact_competitor_prices": ["competitor_id", "product_id", "region_id", "currency_code"],
}

CASES = [(table, column) for table, columns in REQUIRED_COLUMNS.items() for column in columns]


@pytest.mark.parametrize(("table", "column"), CASES, ids=[f"{t}.{c}" for t, c in CASES])
def test_required_column_has_no_nulls(con, table: str, column: str) -> None:
    assert scalar(con, f"SELECT COUNT(*) FROM {table} WHERE {column} IS NULL") == 0


def test_consumer_accounts_carry_no_name(con) -> None:
    named_consumers = scalar(
        con,
        "SELECT COUNT(*) FROM dim_customers WHERE customer_segment = 'Consumer' AND customer_name IS NOT NULL",
    )
    assert named_consumers == 0


def test_promotions_set_exactly_one_discount_field(con) -> None:
    bad = scalar(
        con,
        """
        SELECT COUNT(*) FROM dim_promotions
        WHERE (discount_percent IS NULL) = (discount_amount IS NULL)
        """,
    )
    assert bad == 0
