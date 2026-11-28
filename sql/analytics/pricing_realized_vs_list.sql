-- Analytics: realised price against list price by month and category.
-- Grain: one row per calendar month and leaf category.
-- list_value prices every unit at the list price valid on its order date (the
-- fact's dim_product_prices version); net_revenue is what was actually charged
-- after line discounts. price_realization_pct = net revenue / list value x 100.
CREATE OR REPLACE VIEW pricing_realized_vs_list AS
SELECT
    d.year_number,
    d.month_number,
    c.category_name                                                         AS category,
    SUM(f.quantity_sold)                                                    AS units_sold,
    SUM(f.quantity_sold * v.list_price)                                     AS list_value,
    SUM(f.discount_amount)                                                  AS discounts,
    SUM(f.quantity_sold * f.unit_price - f.discount_amount)                 AS net_revenue,
    ROUND(100 * SUM(f.quantity_sold * f.unit_price - f.discount_amount)
              / SUM(f.quantity_sold * v.list_price), 2)                     AS price_realization_pct,
    ROUND(SUM(f.quantity_sold * v.list_price) / SUM(f.quantity_sold), 2)    AS avg_list_price,
    ROUND(SUM(f.quantity_sold * f.unit_price - f.discount_amount) / SUM(f.quantity_sold), 2) AS avg_realized_price
FROM fact_sales AS f
INNER JOIN dim_product_prices AS v
    ON f.price_version_key = v.price_version_key
INNER JOIN dim_date AS d
    ON f.order_date_key = d.date_key
INNER JOIN dim_products AS p
    ON f.product_id = p.product_id
INNER JOIN dim_categories AS c
    ON p.category_id = c.category_id
GROUP BY d.year_number, d.month_number, c.category_name
ORDER BY d.year_number, d.month_number, category;
