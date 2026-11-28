-- Analytics: what each promotion sold and what it cost in discount.
-- Grain: one row per promotion. Only order lines that used the promotion count.
CREATE OR REPLACE VIEW promotion_effectiveness AS
SELECT
    pr.promotion_code,
    pr.promotion_name,
    pr.promotion_type,
    sd.full_date                                                             AS start_date,
    ed.full_date                                                             AS end_date,
    COUNT(f.sales_id)                                                        AS order_lines,
    SUM(f.quantity_sold)                                                     AS units_sold,
    SUM(f.quantity_sold * f.unit_price - f.discount_amount)                  AS net_revenue,
    SUM(f.discount_amount)                                                   AS discount_given,
    ROUND(100 * SUM(f.discount_amount) / SUM(f.quantity_sold * f.unit_price), 2) AS effective_discount_pct,
    ROUND(
        100 * SUM(f.quantity_sold * f.unit_price - f.discount_amount - f.quantity_sold * f.unit_cost)
        / SUM(f.quantity_sold * f.unit_price - f.discount_amount),
        2
    )                                                                        AS gross_margin_pct
FROM dim_promotions AS pr
INNER JOIN dim_date AS sd
    ON pr.start_date_key = sd.date_key
INNER JOIN dim_date AS ed
    ON pr.end_date_key = ed.date_key
LEFT JOIN fact_sales AS f
    ON f.promotion_id = pr.promotion_id
GROUP BY pr.promotion_id, pr.promotion_code, pr.promotion_name, pr.promotion_type, sd.full_date, ed.full_date
ORDER BY sd.full_date;
