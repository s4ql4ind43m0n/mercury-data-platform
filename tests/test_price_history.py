"""Price history (dim_product_prices, SCD type 2) and the facts priced from it.

Every rule runs on the full refresh and on the incrementally loaded database,
because the incremental load closes and appends versions with different SQL.
"""

from __future__ import annotations

import pytest

from tests.conftest import scalar

OPEN_END = "DATE '9999-12-31'"

SCD2_RULES = {
    "every product has a price history": """
        SELECT COUNT(*) FROM dim_products p
        WHERE NOT EXISTS (SELECT 1 FROM dim_product_prices v WHERE v.product_id = p.product_id)
    """,
    "exactly one current version per product": """
        SELECT COUNT(*) FROM (
            SELECT product_id FROM dim_product_prices
            GROUP BY product_id HAVING COUNT(*) FILTER (WHERE is_current) <> 1
        )
    """,
    "current version is the open-ended one": f"""
        SELECT COUNT(*) FROM dim_product_prices WHERE is_current <> (valid_to = {OPEN_END})
    """,
    "validity windows are well formed": "SELECT COUNT(*) FROM dim_product_prices WHERE valid_from > valid_to",
    "no overlapping validity windows": """
        SELECT COUNT(*)
        FROM dim_product_prices a
        JOIN dim_product_prices b
          ON a.product_id = b.product_id
         AND a.price_version_key < b.price_version_key
         AND a.valid_from <= b.valid_to
         AND b.valid_from <= a.valid_to
    """,
    "windows are contiguous (next version starts the day after)": """
        SELECT COUNT(*) FROM (
            SELECT valid_to, LEAD(valid_from) OVER (PARTITION BY product_id ORDER BY valid_from) AS next_from
            FROM dim_product_prices
        )
        WHERE next_from IS NOT NULL AND next_from <> valid_to + 1
    """,
    "version numbers run 1..n in date order": """
        SELECT COUNT(*) FROM (
            SELECT version_number, ROW_NUMBER() OVER (PARTITION BY product_id ORDER BY valid_from) AS expected
            FROM dim_product_prices
        )
        WHERE version_number <> expected
    """,
    "consecutive versions differ in price or cost": """
        SELECT COUNT(*) FROM (
            SELECT list_price, standard_cost,
                   LAG(list_price) OVER w AS prev_price, LAG(standard_cost) OVER w AS prev_cost
            FROM dim_product_prices
            WINDOW w AS (PARTITION BY product_id ORDER BY valid_from)
        )
        WHERE list_price = prev_price AND standard_cost = prev_cost
    """,
    "only version 1 is INITIAL and it carries no change id": """
        SELECT COUNT(*) FROM dim_product_prices
        WHERE (version_number = 1) <> (change_reason = 'INITIAL')
           OR (version_number = 1) <> (price_change_id IS NULL)
    """,
    "current version agrees with the type 1 product row": """
        SELECT COUNT(*)
        FROM dim_product_prices v JOIN dim_products p ON v.product_id = p.product_id
        WHERE v.is_current AND (v.list_price <> p.list_price OR v.standard_cost <> p.standard_cost)
    """,
    "list price above standard cost in every version": "SELECT COUNT(*) FROM dim_product_prices WHERE list_price <= standard_cost",
    "every order date is covered by exactly one version": """
        SELECT COUNT(*) FROM (
            SELECT f.sales_id
            FROM fact_sales f
            JOIN dim_date d ON f.order_date_key = d.date_key
            LEFT JOIN dim_product_prices v
              ON v.product_id = f.product_id AND d.full_date BETWEEN v.valid_from AND v.valid_to
            GROUP BY f.sales_id
            HAVING COUNT(v.price_version_key) <> 1
        )
    """,
    "fact_sales points at the version valid on the order date": """
        SELECT COUNT(*)
        FROM fact_sales f
        JOIN dim_date d ON f.order_date_key = d.date_key
        JOIN dim_product_prices v ON f.price_version_key = v.price_version_key
        WHERE v.product_id <> f.product_id OR d.full_date NOT BETWEEN v.valid_from AND v.valid_to
    """,
    "fact unit_price equals the list price valid on the order date": """
        SELECT COUNT(*)
        FROM fact_sales f
        JOIN dim_date d ON f.order_date_key = d.date_key
        JOIN dim_product_prices v
          ON v.product_id = f.product_id AND d.full_date BETWEEN v.valid_from AND v.valid_to
        WHERE f.unit_price <> v.list_price
    """,
}

ACCEPTED_REASONS = {"INITIAL", "COMPETITOR_MATCH", "MARKET_ALIGNMENT", "SUPPLIER_COST", "MARGIN_RECOVERY", "CLEARANCE"}


@pytest.mark.parametrize("rule", list(SCD2_RULES))
def test_scd2_rule_full_refresh(con, rule: str) -> None:
    assert scalar(con, SCD2_RULES[rule]) == 0, rule


@pytest.mark.parametrize("rule", list(SCD2_RULES))
def test_scd2_rule_after_incremental_load(inc_con, rule: str) -> None:
    assert scalar(inc_con, SCD2_RULES[rule]) == 0, rule


def test_change_reasons_are_normalised(con) -> None:
    found = {r[0] for r in con.execute("SELECT DISTINCT change_reason FROM dim_product_prices").fetchall()}
    assert found <= ACCEPTED_REASONS, found - ACCEPTED_REASONS


def test_each_change_starts_from_the_previous_version(con) -> None:
    """The ERP's old price on each change equals the price of the version it replaces."""
    broken = scalar(
        con,
        """
        SELECT COUNT(*)
        FROM stg_erp__price_changes c
        JOIN dim_product_prices cur ON cur.price_change_id = c.price_change_id
        JOIN dim_product_prices prev
          ON prev.product_id = cur.product_id AND prev.version_number = cur.version_number - 1
        WHERE c.old_list_price <> prev.list_price OR c.old_standard_cost <> prev.standard_cost
        """,
    )
    assert broken == 0


def test_price_history_covers_20_to_30_changed_products(con) -> None:
    changed = scalar(con, "SELECT COUNT(DISTINCT product_id) FROM dim_product_prices WHERE version_number > 1")
    assert 20 <= changed <= 30
    assert scalar(con, "SELECT MAX(version_number) FROM dim_product_prices") <= 4


def test_incremental_load_closes_and_opens_versions(con, inc_con) -> None:
    """The January batch adds versions; their predecessors were current before and are closed now."""
    new_keys = [
        r[0]
        for r in inc_con.execute("SELECT price_version_key FROM dim_product_prices WHERE valid_from >= DATE '2026-01-01'").fetchall()
    ]
    assert new_keys, "the January batch should carry price changes"
    closed = inc_con.execute(
        f"""
        SELECT prev.price_version_key, prev.valid_to, cur.valid_from
        FROM dim_product_prices cur
        JOIN dim_product_prices prev
          ON prev.product_id = cur.product_id AND prev.version_number = cur.version_number - 1
        WHERE cur.price_version_key IN ({", ".join(map(str, new_keys))})
        """
    ).fetchall()
    for key, valid_to, next_from in closed:
        assert scalar(con, f"SELECT is_current FROM dim_product_prices WHERE price_version_key = {key}") is True
        assert (next_from - valid_to).days == 1
