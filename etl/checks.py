"""Data-quality checks that run against a built warehouse at publish time.

The pytest suite (tests/) is the full contract and runs on a throwaway build.
These checks re-run the most important rules on the exact database the
dashboard is generated from, so the published "Data quality" page describes
the data it shows. Every check is a query that returns the number of failing
rows; zero means pass.
"""

from __future__ import annotations

from dataclasses import dataclass

import duckdb


@dataclass(frozen=True)
class Check:
    category: str
    name: str
    sql: str


@dataclass(frozen=True)
class CheckResult:
    check: Check
    failing_rows: int

    @property
    def passed(self) -> bool:
        return self.failing_rows == 0


CHECKS: tuple[Check, ...] = (
    Check("Uniqueness", "one fact_sales row per order line",
          "SELECT COUNT(*) FROM (SELECT order_line_id FROM fact_sales GROUP BY 1 HAVING COUNT(*) > 1)"),
    Check("Uniqueness", "one competitor observation per competitor, product, region and time",
          "SELECT COUNT(*) FROM (SELECT competitor_id, product_id, region_id, observed_at FROM fact_competitor_prices GROUP BY ALL HAVING COUNT(*) > 1)"),
    Check("Uniqueness", "one inventory row per week, warehouse and product",
          "SELECT COUNT(*) FROM (SELECT snapshot_date_key, warehouse_id, product_id FROM fact_inventory_snapshot GROUP BY ALL HAVING COUNT(*) > 1)"),
    Check("Referential integrity", "every sale points at an existing price version",
          "SELECT COUNT(*) FROM fact_sales f LEFT JOIN dim_product_prices v USING (price_version_key) WHERE v.product_id IS NULL"),
    Check("Referential integrity", "every return points at an existing sale",
          "SELECT COUNT(*) FROM fact_returns r LEFT JOIN fact_sales s USING (sales_id) WHERE s.order_id IS NULL"),
    Check("Price history (SCD2)", "exactly one current version per product",
          "SELECT COUNT(*) FROM (SELECT product_id FROM dim_product_prices GROUP BY 1 HAVING COUNT(*) FILTER (WHERE is_current) <> 1)"),
    Check("Price history (SCD2)", "no overlapping validity windows",
          """SELECT COUNT(*) FROM dim_product_prices a JOIN dim_product_prices b
             ON a.product_id = b.product_id AND a.price_version_key < b.price_version_key
            AND a.valid_from <= b.valid_to AND b.valid_from <= a.valid_to"""),
    Check("Price history (SCD2)", "validity windows are contiguous",
          """SELECT COUNT(*) FROM (SELECT valid_to, LEAD(valid_from) OVER (PARTITION BY product_id ORDER BY valid_from) AS nxt
             FROM dim_product_prices) WHERE nxt IS NOT NULL AND nxt <> valid_to + 1"""),
    Check("Price history (SCD2)", "current version matches the product master",
          """SELECT COUNT(*) FROM dim_product_prices v JOIN dim_products p USING (product_id)
             WHERE v.is_current AND (v.list_price <> p.list_price OR v.standard_cost <> p.standard_cost)"""),
    Check("Price history (SCD2)", "sale price equals the list price valid on the order date",
          """SELECT COUNT(*) FROM fact_sales f JOIN dim_date d ON f.order_date_key = d.date_key
             JOIN dim_product_prices v ON v.price_version_key = f.price_version_key
             WHERE f.unit_price <> v.list_price OR d.full_date NOT BETWEEN v.valid_from AND v.valid_to"""),
    Check("Business rules", "discount within the line value",
          "SELECT COUNT(*) FROM fact_sales WHERE discount_amount < 0 OR discount_amount > quantity_sold * unit_price"),
    Check("Business rules", "returned quantity within quantity sold",
          "SELECT COUNT(*) FROM fact_returns r JOIN fact_sales s USING (sales_id) WHERE r.quantity_returned > s.quantity_sold"),
    Check("Business rules", "list price above standard cost in every price version",
          "SELECT COUNT(*) FROM dim_product_prices WHERE list_price <= standard_cost"),
    Check("Reconciliation", "monthly view revenue equals fact_sales revenue",
          """SELECT CASE WHEN (SELECT SUM(net_revenue) FROM sales_monthly_performance)
                            = (SELECT SUM(quantity_sold * unit_price - discount_amount) FROM fact_sales) THEN 0 ELSE 1 END"""),
    Check("Reconciliation", "realised-vs-list view revenue equals fact_sales revenue",
          """SELECT CASE WHEN (SELECT SUM(net_revenue) FROM pricing_realized_vs_list)
                            = (SELECT SUM(quantity_sold * unit_price - discount_amount) FROM fact_sales) THEN 0 ELSE 1 END"""),
    Check("Reconciliation", "load state row counts match the tables",
          """SELECT COUNT(*) FROM (
                SELECT table_name, row_count_after FROM etl_load_state
                QUALIFY ROW_NUMBER() OVER (PARTITION BY table_name ORDER BY batch_id DESC) = 1
             ) s
             WHERE s.row_count_after <> CASE s.table_name
                 WHEN 'fact_sales' THEN (SELECT COUNT(*) FROM fact_sales)
                 WHEN 'fact_returns' THEN (SELECT COUNT(*) FROM fact_returns)
                 WHEN 'fact_inventory_snapshot' THEN (SELECT COUNT(*) FROM fact_inventory_snapshot)
                 WHEN 'fact_competitor_prices' THEN (SELECT COUNT(*) FROM fact_competitor_prices)
                 WHEN 'dim_product_prices' THEN (SELECT COUNT(*) FROM dim_product_prices)
                 ELSE s.row_count_after END"""),
)


def run_checks(con: duckdb.DuckDBPyConnection) -> list[CheckResult]:
    return [CheckResult(check, int(con.execute(check.sql).fetchone()[0])) for check in CHECKS]
