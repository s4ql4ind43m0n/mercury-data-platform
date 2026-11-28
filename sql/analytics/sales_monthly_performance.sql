-- Analytics: monthly sales performance.
-- Grain: one row per calendar month of the order date.
-- Returns are attributed to the month of the original sale, so each row
-- answers "what happened to the sales made in this month".
CREATE OR REPLACE VIEW sales_monthly_performance AS
WITH sales AS (
    SELECT
        d.year_number,
        d.month_number,
        d.month_name,
        COUNT(DISTINCT f.order_id)                               AS orders,
        SUM(f.quantity_sold)                                     AS units_sold,
        SUM(f.quantity_sold * f.unit_price)                      AS gross_revenue,
        SUM(f.discount_amount)                                   AS discounts,
        SUM(f.quantity_sold * f.unit_price - f.discount_amount)  AS net_revenue,
        SUM(f.quantity_sold * f.unit_cost)                       AS cost_of_goods
    FROM fact_sales AS f
    INNER JOIN dim_date AS d
        ON f.order_date_key = d.date_key
    GROUP BY d.year_number, d.month_number, d.month_name
),
returns AS (
    SELECT
        d.year_number,
        d.month_number,
        SUM(r.quantity_returned)                         AS units_returned,
        SUM(r.quantity_returned * r.refund_unit_amount)  AS refunds
    FROM fact_returns AS r
    INNER JOIN fact_sales AS f
        ON r.sales_id = f.sales_id
    INNER JOIN dim_date AS d
        ON f.order_date_key = d.date_key
    GROUP BY d.year_number, d.month_number
)
SELECT
    s.year_number,
    s.month_number,
    s.month_name,
    s.orders,
    s.units_sold,
    s.gross_revenue,
    s.discounts,
    s.net_revenue,
    s.cost_of_goods,
    s.net_revenue - s.cost_of_goods                                       AS gross_margin,
    ROUND(100 * (s.net_revenue - s.cost_of_goods) / s.net_revenue, 2)     AS gross_margin_pct,
    COALESCE(r.units_returned, 0)                                         AS units_returned,
    COALESCE(r.refunds, 0)                                                AS refunds
FROM sales AS s
LEFT JOIN returns AS r
    ON s.year_number = r.year_number
   AND s.month_number = r.month_number
ORDER BY s.year_number, s.month_number;
