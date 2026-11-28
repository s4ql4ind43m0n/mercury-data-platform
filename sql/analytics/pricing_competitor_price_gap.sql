-- Analytics: our list price against the market over the latest four weeks of observations.
-- Grain: one row per product that at least one competitor carries.
-- Out-of-stock observations are excluded because they are not a price a buyer can pay.
-- price_position: ABOVE_MARKET if our price is more than 3% over the competitor
-- median, BELOW_MARKET if more than 3% under it, otherwise IN_LINE.
CREATE OR REPLACE VIEW pricing_competitor_price_gap AS
WITH window_start AS (
    SELECT MAX(d.full_date) - INTERVAL 28 DAY AS start_date
    FROM fact_competitor_prices AS f
    INNER JOIN dim_date AS d
        ON f.observed_date_key = d.date_key
),
recent AS (
    SELECT f.product_id, f.competitor_id, f.competitor_price
    FROM fact_competitor_prices AS f
    INNER JOIN dim_date AS d
        ON f.observed_date_key = d.date_key
    CROSS JOIN window_start AS w
    WHERE d.full_date > w.start_date
      AND f.availability_status <> 'OUT_OF_STOCK'
),
market AS (
    SELECT
        product_id,
        COUNT(DISTINCT competitor_id)                                        AS competitors,
        COUNT(*)                                                             AS observations,
        MIN(competitor_price)                                                AS min_competitor_price,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY competitor_price)        AS median_competitor_price
    FROM recent
    GROUP BY product_id
)
SELECT
    p.sku,
    p.product_name,
    c.category_name                                                              AS category,
    p.list_price,
    ROUND(m.median_competitor_price, 2)                                          AS median_competitor_price,
    m.min_competitor_price,
    m.competitors,
    m.observations,
    ROUND(100 * (p.list_price - m.median_competitor_price) / m.median_competitor_price, 2) AS price_gap_pct,
    CASE
        WHEN p.list_price > m.median_competitor_price * 1.03 THEN 'ABOVE_MARKET'
        WHEN p.list_price < m.median_competitor_price * 0.97 THEN 'BELOW_MARKET'
        ELSE 'IN_LINE'
    END                                                                          AS price_position
FROM market AS m
INNER JOIN dim_products AS p
    ON m.product_id = p.product_id
INNER JOIN dim_categories AS c
    ON p.category_id = c.category_id
ORDER BY price_gap_pct DESC;
