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


def test_price_gap_uses_the_list_price_valid_on_the_latest_observation(con) -> None:
    mismatches = scalar(
        con,
        """
        WITH latest AS (
            SELECT f.product_id, MAX(d.full_date) AS last_day
            FROM fact_competitor_prices f JOIN dim_date d ON f.observed_date_key = d.date_key
            WHERE f.availability_status <> 'OUT_OF_STOCK'
            GROUP BY f.product_id
        )
        SELECT COUNT(*)
        FROM pricing_competitor_price_gap g
        JOIN dim_products p ON g.sku = p.sku
        JOIN latest l ON l.product_id = p.product_id
        JOIN dim_product_prices v ON v.product_id = p.product_id AND l.last_day BETWEEN v.valid_from AND v.valid_to
        WHERE g.list_price <> v.list_price
        """,
    )
    assert mismatches == 0


def test_price_position_matches_the_gap(con) -> None:
    wrong = scalar(
        con,
        """
        SELECT COUNT(*) FROM pricing_competitor_price_gap
        WHERE price_position <> CASE WHEN price_gap_pct > 3 THEN 'ABOVE_MARKET'
                                     WHEN price_gap_pct < -3 THEN 'BELOW_MARKET' ELSE 'IN_LINE' END
        """,
    )
    assert wrong == 0


def test_realized_vs_list_reconciles_with_fact_sales(con) -> None:
    view = con.execute("SELECT SUM(units_sold), SUM(net_revenue), SUM(discounts), SUM(list_value) FROM pricing_realized_vs_list").fetchone()
    fact = con.execute(
        "SELECT SUM(quantity_sold), SUM(quantity_sold * unit_price - discount_amount), SUM(discount_amount), SUM(quantity_sold * unit_price) FROM fact_sales"
    ).fetchone()
    assert view == fact
    assert scalar(con, "SELECT COUNT(*) FROM pricing_realized_vs_list WHERE price_realization_pct > 100 OR price_realization_pct < 75") == 0


def test_price_change_impact_has_one_row_per_change_with_complete_windows(con) -> None:
    expected = scalar(
        con,
        """
        WITH b AS (SELECT MIN(d.full_date) lo, MAX(d.full_date) hi FROM fact_sales f JOIN dim_date d ON f.order_date_key = d.date_key)
        SELECT COUNT(*) FROM dim_product_prices v, b
        WHERE v.version_number > 1 AND v.valid_from - 21 >= b.lo AND v.valid_from + 20 <= b.hi
        """,
    )
    assert expected > 0
    assert scalar(con, "SELECT COUNT(*) FROM pricing_price_change_impact") == expected


def test_price_change_impact_units_reconcile_with_fact_sales(con) -> None:
    """units_per_day x 21 equals the product's units in each window."""
    mismatches = scalar(
        con,
        """
        WITH windows AS (
            SELECT i.sku, i.change_date, i.units_per_day_before, i.units_per_day_after, p.product_id
            FROM pricing_price_change_impact i JOIN dim_products p ON i.sku = p.sku
        ),
        actual AS (
            SELECT w.sku, w.change_date,
                   COALESCE(SUM(f.quantity_sold) FILTER (WHERE d.full_date < w.change_date), 0) AS before_units,
                   COALESCE(SUM(f.quantity_sold) FILTER (WHERE d.full_date >= w.change_date), 0) AS after_units
            FROM windows w
            LEFT JOIN fact_sales f ON f.product_id = w.product_id
            LEFT JOIN dim_date d ON f.order_date_key = d.date_key
            WHERE d.full_date BETWEEN w.change_date - 21 AND w.change_date + 20
            GROUP BY w.sku, w.change_date
        )
        SELECT COUNT(*) FROM windows w LEFT JOIN actual a USING (sku, change_date)
        WHERE ROUND(COALESCE(a.before_units, 0) / 21.0, 2) <> w.units_per_day_before
           OR ROUND(COALESCE(a.after_units, 0) / 21.0, 2) <> w.units_per_day_after
        """,
    )
    assert mismatches == 0


def test_price_change_impact_sign_conventions(con) -> None:
    rows = con.execute(
        "SELECT change_reason, price_change_pct, old_list_price, new_list_price FROM pricing_price_change_impact"
    ).fetchall()
    for reason, pct, old, new in rows:
        assert (pct < 0) == (new < old)
        if reason == "COMPETITOR_MATCH":
            assert pct < 0
        if reason in ("MARKET_ALIGNMENT", "SUPPLIER_COST", "MARGIN_RECOVERY"):
            assert pct > 0


def test_gap_trend_counts_every_observed_product_week(con) -> None:
    from_view = scalar(con, "SELECT SUM(products_observed) FROM pricing_competitor_gap_trend")
    from_fact = scalar(
        con,
        """
        SELECT COUNT(*) FROM (
            SELECT DISTINCT date_trunc('week', d.full_date), f.product_id
            FROM fact_competitor_prices f JOIN dim_date d ON f.observed_date_key = d.date_key
            WHERE f.availability_status <> 'OUT_OF_STOCK'
        )
        """,
    )
    assert from_view == from_fact
    assert scalar(con, "SELECT COUNT(*) FROM pricing_competitor_gap_trend WHERE products_above_market > products_observed") == 0


def test_views_reconcile_after_the_incremental_load(inc_con) -> None:
    assert scalar(inc_con, "SELECT SUM(net_revenue) FROM sales_monthly_performance") == scalar(
        inc_con, "SELECT SUM(quantity_sold * unit_price - discount_amount) FROM fact_sales"
    )
    assert scalar(inc_con, "SELECT SUM(net_revenue) FROM pricing_realized_vs_list") == scalar(
        inc_con, "SELECT SUM(quantity_sold * unit_price - discount_amount) FROM fact_sales"
    )
    assert scalar(inc_con, "SELECT COUNT(*) FROM sales_monthly_performance") == 13
