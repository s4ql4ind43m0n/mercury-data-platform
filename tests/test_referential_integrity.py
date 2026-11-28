"""Referential integrity: every foreign key value has a parent row.

The list below mirrors the FOREIGN KEY clauses in sql/ddl/schema.sql, and
test_fk_list_matches_schema keeps the two in step.
"""

from __future__ import annotations

import pytest

from tests.conftest import scalar

FOREIGN_KEYS = [
    ("dim_categories", "parent_category_id", "dim_categories", "category_id"),
    ("dim_warehouses", "region_id", "dim_regions", "region_id"),
    ("dim_promotions", "start_date_key", "dim_date", "date_key"),
    ("dim_promotions", "end_date_key", "dim_date", "date_key"),
    ("dim_customers", "region_id", "dim_regions", "region_id"),
    ("dim_products", "category_id", "dim_categories", "category_id"),
    ("dim_products", "supplier_id", "dim_suppliers", "supplier_id"),
    ("dim_product_prices", "product_id", "dim_products", "product_id"),
    ("fact_sales", "order_date_key", "dim_date", "date_key"),
    ("fact_sales", "product_id", "dim_products", "product_id"),
    ("fact_sales", "customer_id", "dim_customers", "customer_id"),
    ("fact_sales", "region_id", "dim_regions", "region_id"),
    ("fact_sales", "promotion_id", "dim_promotions", "promotion_id"),
    ("fact_returns", "sales_id", "fact_sales", "sales_id"),
    ("fact_returns", "return_date_key", "dim_date", "date_key"),
    ("fact_returns", "product_id", "dim_products", "product_id"),
    ("fact_returns", "customer_id", "dim_customers", "customer_id"),
    ("fact_returns", "region_id", "dim_regions", "region_id"),
    ("fact_inventory_snapshot", "snapshot_date_key", "dim_date", "date_key"),
    ("fact_inventory_snapshot", "product_id", "dim_products", "product_id"),
    ("fact_inventory_snapshot", "supplier_id", "dim_suppliers", "supplier_id"),
    ("fact_inventory_snapshot", "warehouse_id", "dim_warehouses", "warehouse_id"),
    ("fact_competitor_prices", "observed_date_key", "dim_date", "date_key"),
    ("fact_competitor_prices", "product_id", "dim_products", "product_id"),
    ("fact_competitor_prices", "competitor_id", "dim_competitors", "competitor_id"),
    ("fact_competitor_prices", "region_id", "dim_regions", "region_id"),
]


# References that the DDL documents but cannot declare (see the comment on
# fact_sales.price_version_key in sql/ddl/schema.sql and ADR-005).
UNDECLARED_KEYS = [
    ("fact_sales", "price_version_key", "dim_product_prices", "price_version_key"),
]


@pytest.mark.parametrize(
    ("child", "column", "parent", "parent_column"),
    FOREIGN_KEYS + UNDECLARED_KEYS,
    ids=[f"{c}.{col}->{p}" for c, col, p, _ in FOREIGN_KEYS + UNDECLARED_KEYS],
)
def test_foreign_key_has_parent(con, child: str, column: str, parent: str, parent_column: str) -> None:
    orphans = scalar(
        con,
        f"""
        SELECT COUNT(*)
        FROM {child} AS c
        LEFT JOIN {parent} AS p ON c.{column} = p.{parent_column}
        WHERE c.{column} IS NOT NULL AND p.{parent_column} IS NULL
        """,
    )
    assert orphans == 0


def test_fk_list_matches_schema(con) -> None:
    declared = {
        (table, columns[0], referenced_table, referenced_columns[0])
        for table, columns, referenced_table, referenced_columns in con.execute(
            """
            SELECT table_name, constraint_column_names, referenced_table, referenced_column_names
            FROM duckdb_constraints()
            WHERE constraint_type = 'FOREIGN KEY'
            """
        ).fetchall()
    }
    assert declared == set(FOREIGN_KEYS)


def test_every_staging_code_resolved(con) -> None:
    """Codes in the source that match no reference row would surface as NULL ids."""
    unresolved = scalar(
        con,
        """
        SELECT
            (SELECT COUNT(*) FROM stg_erp__order_lines WHERE product_id IS NULL)
          + (SELECT COUNT(*) FROM stg_erp__orders WHERE customer_id IS NULL)
          + (SELECT COUNT(*) FROM stg_erp__price_changes WHERE product_id IS NULL)
          + (SELECT COUNT(*) FROM stg_pricefeed__competitor_prices
             WHERE competitor_id IS NULL OR product_id IS NULL OR region_id IS NULL)
        """,
    )
    assert unresolved == 0
