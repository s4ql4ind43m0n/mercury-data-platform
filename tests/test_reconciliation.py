"""Measure reconciliation: totals survive every hop from raw files to facts.

Row counts alone would not notice a transform that changes amounts (for
example a discount applied twice), so these tests compare sums.
"""

from __future__ import annotations

import pytest

from tests.conftest import scalar

FACT_VS_STAGING = [
    (
        "sales quantity, gross value and discount",
        "SELECT SUM(quantity_sold), SUM(quantity_sold * unit_price), SUM(discount_amount) FROM fact_sales",
        "SELECT SUM(quantity), SUM(quantity * unit_price), SUM(discount_amount) FROM stg_erp__order_lines",
    ),
    (
        "returned quantity and refunds",
        "SELECT SUM(quantity_returned), SUM(quantity_returned * refund_unit_amount) FROM fact_returns",
        "SELECT SUM(quantity_returned), SUM(quantity_returned * refund_unit_amount) FROM stg_erp__returns",
    ),
    (
        "inventory quantities",
        "SELECT SUM(quantity_on_hand), SUM(quantity_reserved), SUM(reorder_point) FROM fact_inventory_snapshot",
        "SELECT SUM(quantity_on_hand), SUM(quantity_reserved), SUM(reorder_point) FROM stg_erp__inventory_snapshots",
    ),
    (
        "competitor prices",
        "SELECT SUM(competitor_price), COUNT(DISTINCT competitor_sku) FROM fact_competitor_prices",
        "SELECT SUM(competitor_price), COUNT(DISTINCT competitor_sku) FROM stg_pricefeed__competitor_prices",
    ),
]


@pytest.mark.parametrize(("name", "fact_sql", "staging_sql"), FACT_VS_STAGING, ids=[c[0] for c in FACT_VS_STAGING])
def test_fact_totals_match_staging(con, name: str, fact_sql: str, staging_sql: str) -> None:
    assert con.execute(fact_sql).fetchone() == con.execute(staging_sql).fetchone(), name


def test_staged_order_lines_match_latest_raw_copy(con, build) -> None:
    raw = f"read_csv('{build.raw('erp__order_lines.csv')}', header = true, all_varchar = true)"
    raw_totals = con.execute(
        f"""
        SELECT SUM(CAST(quantity AS INTEGER)),
               SUM(CAST(quantity AS INTEGER) * CAST(unit_price AS DECIMAL(18, 4))),
               SUM(CAST(discount_amount AS DECIMAL(18, 4)))
        FROM (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY order_line_id ORDER BY extracted_at DESC) AS copy_rank
            FROM {raw}
        )
        WHERE copy_rank = 1
        """
    ).fetchone()
    staged = con.execute(
        "SELECT SUM(quantity), SUM(quantity * unit_price), SUM(discount_amount) FROM stg_erp__order_lines"
    ).fetchone()
    assert staged == raw_totals


def test_unit_cost_is_the_product_standard_cost(con) -> None:
    mismatches = scalar(
        con,
        """
        SELECT COUNT(*) FROM fact_sales f JOIN dim_products p ON f.product_id = p.product_id
        WHERE f.unit_cost <> p.standard_cost
        """,
    )
    assert mismatches == 0
