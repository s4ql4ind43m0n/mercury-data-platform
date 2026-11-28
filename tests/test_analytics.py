"""Analytics views reconcile with the warehouse facts they summarise."""

from __future__ import annotations

from decimal import Decimal

from tests.conftest import scalar


def test_monthly_net_revenue_reconciles_with_fact_sales(con) -> None:
    from_view = scalar(con, "SELECT SUM(net_revenue) FROM sales_monthly_performance")
    from_fact = scalar(con, "SELECT SUM(quantity_sold * unit_price - discount_amount) FROM fact_sales")
    assert from_view == from_fact


def test_monthly_orders_and_returns_reconcile(con) -> None:
    assert scalar(con, "SELECT SUM(orders) FROM sales_monthly_performance") == scalar(
        con, "SELECT COUNT(DISTINCT order_id) FROM fact_sales"
    )
    assert scalar(con, "SELECT SUM(units_returned) FROM sales_monthly_performance") == scalar(
        con, "SELECT SUM(quantity_returned) FROM fact_returns"
    )


def test_category_view_covers_all_revenue(con) -> None:
    by_category = scalar(con, "SELECT SUM(net_revenue) FROM pricing_margin_by_category")
    total = scalar(con, "SELECT SUM(quantity_sold * unit_price - discount_amount) FROM fact_sales")
    assert by_category == total


def test_promotion_view_matches_discounts_in_facts(con) -> None:
    from_view = scalar(con, "SELECT SUM(discount_given) FROM promotion_effectiveness")
    from_fact = scalar(con, "SELECT SUM(discount_amount) FROM fact_sales WHERE promotion_id IS NOT NULL")
    assert from_view == from_fact


def test_price_gap_has_one_row_per_carried_product(con) -> None:
    assert scalar(con, "SELECT COUNT(*) FROM pricing_competitor_price_gap") == scalar(
        con, "SELECT COUNT(DISTINCT sku) FROM pricing_competitor_price_gap"
    )
    positions = {r[0] for r in con.execute("SELECT DISTINCT price_position FROM pricing_competitor_price_gap").fetchall()}
    assert positions <= {"ABOVE_MARKET", "BELOW_MARKET", "IN_LINE"}


def test_reorder_alerts_only_list_items_at_or_below_reorder_point(con) -> None:
    assert scalar(con, "SELECT COUNT(*) FROM inventory_reorder_alerts WHERE units_below_reorder_point < 0") == 0
    assert scalar(con, "SELECT COUNT(DISTINCT snapshot_date) FROM inventory_reorder_alerts") == 1


def test_margin_percentages_are_plausible(con) -> None:
    low, high = con.execute(
        "SELECT MIN(gross_margin_pct), MAX(gross_margin_pct) FROM sales_monthly_performance"
    ).fetchone()
    assert Decimal("0") < low <= high < Decimal("60")
