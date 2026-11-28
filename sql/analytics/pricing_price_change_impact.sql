-- Analytics: what happened to demand around each list-price change.
-- Grain: one row per price change (dim_product_prices version 2 onwards) that has
-- a complete 21-day window of sales on both sides:
--   before = the 21 days before the change, after = the change day and the 20 days after.
-- Measures are per day: units and net revenue of the product, and units of the
-- other products in the same category (a baseline for seasonality).
--
-- elasticity_naive = % change in units per day / % change in list price.
-- elasticity_vs_category = the same after dividing out the category baseline.
-- CAVEAT: both are naive before/after estimates, not causal. They ignore
-- competitor moves, stock-outs, other products' price changes and random noise
-- (a product sells a few units a day, so one large order moves the figure), and
-- promotions inside the window (counted in promo_days_in_window). Treat them as a
-- screening signal for which changes deserve a proper analysis.
CREATE OR REPLACE VIEW pricing_price_change_impact AS
WITH bounds AS (
    SELECT MIN(d.full_date) AS first_day, MAX(d.full_date) AS last_day
    FROM fact_sales AS f
    INNER JOIN dim_date AS d
        ON f.order_date_key = d.date_key
),
changes AS (
    SELECT
        cur.price_version_key,
        cur.product_id,
        cur.valid_from         AS change_date,
        cur.change_reason,
        prev.list_price        AS old_list_price,
        cur.list_price         AS new_list_price
    FROM dim_product_prices AS cur
    INNER JOIN dim_product_prices AS prev
        ON prev.product_id = cur.product_id
       AND prev.version_number = cur.version_number - 1
    CROSS JOIN bounds AS b
    WHERE cur.list_price <> prev.list_price
      AND cur.valid_from - 21 >= b.first_day
      AND cur.valid_from + 20 <= b.last_day
),
daily_sales AS (
    SELECT
        f.product_id,
        p.category_id,
        d.full_date,
        f.quantity_sold,
        f.quantity_sold * f.unit_price - f.discount_amount AS net_revenue
    FROM fact_sales AS f
    INNER JOIN dim_date AS d
        ON f.order_date_key = d.date_key
    INNER JOIN dim_products AS p
        ON f.product_id = p.product_id
),
measured AS (
    SELECT
        c.price_version_key,
        SUM(CASE WHEN s.product_id = c.product_id AND s.full_date < c.change_date THEN s.quantity_sold ELSE 0 END)   AS units_before,
        SUM(CASE WHEN s.product_id = c.product_id AND s.full_date >= c.change_date THEN s.quantity_sold ELSE 0 END)  AS units_after,
        SUM(CASE WHEN s.product_id = c.product_id AND s.full_date < c.change_date THEN s.net_revenue ELSE 0 END)     AS revenue_before,
        SUM(CASE WHEN s.product_id = c.product_id AND s.full_date >= c.change_date THEN s.net_revenue ELSE 0 END)    AS revenue_after,
        SUM(CASE WHEN s.product_id <> c.product_id AND s.full_date < c.change_date THEN s.quantity_sold ELSE 0 END)  AS category_units_before,
        SUM(CASE WHEN s.product_id <> c.product_id AND s.full_date >= c.change_date THEN s.quantity_sold ELSE 0 END) AS category_units_after
    FROM changes AS c
    INNER JOIN dim_products AS cp
        ON c.product_id = cp.product_id
    LEFT JOIN daily_sales AS s
        ON s.category_id = cp.category_id
       AND s.full_date BETWEEN c.change_date - 21 AND c.change_date + 20
    GROUP BY c.price_version_key
),
promo_days AS (
    SELECT c.price_version_key, COUNT(DISTINCT d.full_date) AS promo_days_in_window
    FROM changes AS c
    INNER JOIN dim_date AS d
        ON d.full_date BETWEEN c.change_date - 21 AND c.change_date + 20
    INNER JOIN dim_promotions AS pr
        ON d.date_key BETWEEN pr.start_date_key AND pr.end_date_key
    GROUP BY c.price_version_key
),
rates AS (
    SELECT
        c.*,
        (c.new_list_price - c.old_list_price) / c.old_list_price         AS price_change,
        m.units_before / 21.0                                              AS units_per_day_before,
        m.units_after / 21.0                                               AS units_per_day_after,
        m.revenue_before / 21.0                                            AS revenue_per_day_before,
        m.revenue_after / 21.0                                             AS revenue_per_day_after,
        m.units_after / NULLIF(m.units_before, 0) - 1                      AS units_change,
        m.revenue_after / NULLIF(m.revenue_before, 0) - 1                  AS revenue_change,
        m.category_units_after / NULLIF(m.category_units_before, 0) - 1    AS category_units_change,
        COALESCE(pd.promo_days_in_window, 0)                               AS promo_days_in_window
    FROM changes AS c
    INNER JOIN measured AS m
        ON c.price_version_key = m.price_version_key
    LEFT JOIN promo_days AS pd
        ON c.price_version_key = pd.price_version_key
)
SELECT
    p.sku,
    p.product_name,
    cat.category_name                                                         AS category,
    r.change_date,
    r.change_reason,
    r.old_list_price,
    r.new_list_price,
    ROUND(100 * r.price_change, 2)                                            AS price_change_pct,
    ROUND(r.units_per_day_before, 2)                                          AS units_per_day_before,
    ROUND(r.units_per_day_after, 2)                                           AS units_per_day_after,
    ROUND(100 * r.units_change, 2)                                            AS units_change_pct,
    ROUND(r.revenue_per_day_before, 2)                                        AS revenue_per_day_before,
    ROUND(r.revenue_per_day_after, 2)                                         AS revenue_per_day_after,
    ROUND(100 * r.revenue_change, 2)                                          AS revenue_change_pct,
    ROUND(100 * r.category_units_change, 2)                                   AS category_units_change_pct,
    ROUND(r.units_change / r.price_change, 2)                                 AS elasticity_naive,
    ROUND(((1 + r.units_change) / (1 + r.category_units_change) - 1) / r.price_change, 2) AS elasticity_vs_category,
    r.promo_days_in_window
FROM rates AS r
INNER JOIN dim_products AS p
    ON r.product_id = p.product_id
INNER JOIN dim_categories AS cat
    ON p.category_id = cat.category_id
ORDER BY r.change_date, p.sku;
