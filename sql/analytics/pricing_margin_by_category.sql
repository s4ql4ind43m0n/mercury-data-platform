-- Analytics: margin, discount depth and return rate by product category.
-- Grain: one row per leaf category, with its parent group.
CREATE OR REPLACE VIEW pricing_margin_by_category AS
WITH sales AS (
    SELECT
        p.category_id,
        COUNT(DISTINCT p.product_id)                             AS products_sold,
        SUM(f.quantity_sold)                                     AS units_sold,
        SUM(f.quantity_sold * f.unit_price)                      AS gross_revenue,
        SUM(f.discount_amount)                                   AS discounts,
        SUM(f.quantity_sold * f.unit_price - f.discount_amount)  AS net_revenue,
        SUM(f.quantity_sold * f.unit_cost)                       AS cost_of_goods
    FROM fact_sales AS f
    INNER JOIN dim_products AS p
        ON f.product_id = p.product_id
    GROUP BY p.category_id
),
returns AS (
    SELECT p.category_id, SUM(r.quantity_returned) AS units_returned
    FROM fact_returns AS r
    INNER JOIN dim_products AS p
        ON r.product_id = p.product_id
    GROUP BY p.category_id
)
SELECT
    parent.category_name                                                  AS category_group,
    c.category_name                                                       AS category,
    s.products_sold,
    s.units_sold,
    s.net_revenue,
    ROUND(100 * (s.net_revenue - s.cost_of_goods) / s.net_revenue, 2)     AS gross_margin_pct,
    ROUND(100 * s.discounts / s.gross_revenue, 2)                         AS discount_pct,
    ROUND(100 * COALESCE(r.units_returned, 0) / s.units_sold, 2)          AS return_rate_pct
FROM sales AS s
INNER JOIN dim_categories AS c
    ON s.category_id = c.category_id
LEFT JOIN dim_categories AS parent
    ON c.parent_category_id = parent.category_id
LEFT JOIN returns AS r
    ON s.category_id = r.category_id
ORDER BY s.net_revenue DESC;
