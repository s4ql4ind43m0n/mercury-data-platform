"""Accepted values, ranges and cross-table business rules."""

from __future__ import annotations

import pytest

from tests.conftest import scalar

ZERO_ROW_RULES = {
    "quantity_sold is positive": "SELECT COUNT(*) FROM fact_sales WHERE quantity_sold <= 0",
    "unit price and cost are positive": "SELECT COUNT(*) FROM fact_sales WHERE unit_price <= 0 OR unit_cost <= 0",
    "discount between zero and the line value": (
        "SELECT COUNT(*) FROM fact_sales WHERE discount_amount < 0 OR discount_amount > quantity_sold * unit_price"
    ),
    "discounted lines name a promotion": (
        "SELECT COUNT(*) FROM fact_sales WHERE discount_amount > 0 AND promotion_id IS NULL"
    ),
    "sale falls inside its promotion window": """
        SELECT COUNT(*) FROM fact_sales f
        JOIN dim_promotions p ON f.promotion_id = p.promotion_id
        WHERE f.order_date_key NOT BETWEEN p.start_date_key AND p.end_date_key
    """,
    "list price is above standard cost": "SELECT COUNT(*) FROM dim_products WHERE list_price <= standard_cost",
    "return quantity within quantity sold": """
        SELECT COUNT(*) FROM fact_returns r JOIN fact_sales s ON r.sales_id = s.sales_id
        WHERE r.quantity_returned < 1 OR r.quantity_returned > s.quantity_sold
    """,
    "return after the sale": """
        SELECT COUNT(*) FROM fact_returns r JOIN fact_sales s ON r.sales_id = s.sales_id
        WHERE r.return_date_key < s.order_date_key
    """,
    "refund never exceeds the price paid per unit": """
        SELECT COUNT(*) FROM fact_returns r JOIN fact_sales s ON r.sales_id = s.sales_id
        WHERE r.refund_unit_amount > s.unit_price - s.discount_amount / s.quantity_sold + 0.01
    """,
    "return copies product, customer and region from the sale": """
        SELECT COUNT(*) FROM fact_returns r JOIN fact_sales s ON r.sales_id = s.sales_id
        WHERE r.product_id <> s.product_id OR r.customer_id <> s.customer_id OR r.region_id <> s.region_id
    """,
    "available = on hand - reserved, never negative": """
        SELECT COUNT(*) FROM fact_inventory_snapshot
        WHERE quantity_available <> quantity_on_hand - quantity_reserved
           OR quantity_available < 0 OR quantity_reserved < 0
    """,
    "competitor price is positive": "SELECT COUNT(*) FROM fact_competitor_prices WHERE competitor_price <= 0",
    "promotion ends on or after it starts": "SELECT COUNT(*) FROM dim_promotions WHERE end_date_key < start_date_key",
    "fiscal year starts in July": """
        SELECT COUNT(*) FROM dim_date
        WHERE fiscal_quarter <> CASE WHEN month_number >= 7 THEN (month_number - 7) // 3 + 1
                                     ELSE (month_number + 5) // 3 + 1 END
           OR fiscal_year <> year_number + CASE WHEN month_number >= 7 THEN 1 ELSE 0 END
    """,
    "calendar has no gaps": """
        SELECT (MAX(full_date) - MIN(full_date) + 1) - COUNT(*) FROM dim_date
    """,
}


@pytest.mark.parametrize("rule", list(ZERO_ROW_RULES))
def test_rule_has_no_violations(con, rule: str) -> None:
    assert scalar(con, ZERO_ROW_RULES[rule]) == 0, rule


ACCEPTED_VALUES = [
    ("dim_customers", "customer_segment", {"Consumer", "Small Business", "Enterprise", "Education"}),
    ("dim_customers", "customer_status", {"ACTIVE"}),
    ("dim_suppliers", "supplier_status", {"ACTIVE"}),
    ("dim_products", "product_status", {"ACTIVE", "INACTIVE"}),
    ("dim_promotions", "promotion_type", {"PERCENT_OFF", "AMOUNT_OFF"}),
    ("fact_competitor_prices", "availability_status", {"IN_STOCK", "LIMITED", "OUT_OF_STOCK"}),
    ("fact_competitor_prices", "currency_code", {"USD"}),
    ("dim_regions", "currency_code", {"USD"}),
]


@pytest.mark.parametrize(("table", "column", "allowed"), ACCEPTED_VALUES, ids=[f"{t}.{c}" for t, c, _ in ACCEPTED_VALUES])
def test_accepted_values(con, table: str, column: str, allowed: set[str]) -> None:
    found = {row[0] for row in con.execute(f"SELECT DISTINCT {column} FROM {table}").fetchall()}
    assert found <= allowed, found - allowed
