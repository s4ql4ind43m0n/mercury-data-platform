-- Analytics: our list price against the market over the latest four weeks of observations.
-- Grain: one row per product that at least one competitor carries.
-- Out-of-stock observations are excluded because they are not a price a buyer can pay.
-- List prices change over time, so every observation is compared with our list
-- price valid on its observation date (dim_product_prices, SCD2):
--   list_price    = our list price valid on the latest observation date;
--   price_gap_pct = median over the observations of (our price - competitor price) / competitor price.
-- price_position: ABOVE_MARKET if the gap is more than +3%, BELOW_MARKET if it is
-- below -3%, otherwise IN_LINE.
CREATE OR REPLACE VIEW pricing_competitor_price_gap AS
WITH window_start AS (
    SELECT MAX(d.full_date) - INTERVAL 28 DAY AS start_date
    FROM fact_competitor_prices AS f
    INNER JOIN dim_date AS d
        ON f.observed_date_key = d.date_key
),
recent AS (
    SELECT
        f.product_id,
        f.competitor_id,
        f.observed_at,
        f.competitor_price,
        v.list_price                                                     AS our_price
    FROM fact_competitor_prices AS f
    INNER JOIN dim_date AS d
        ON f.observed_date_key = d.date_key
    INNER JOIN dim_product_prices AS v
        ON f.product_id = v.product_id
       AND d.full_date BETWEEN v.valid_from AND v.valid_to
    CROSS JOIN window_start AS w
    WHERE d.full_date > w.start_date
      AND f.availability_status <> 'OUT_OF_STOCK'
),
market AS (
    SELECT
        product_id,
        arg_max(our_price, observed_at)                                      AS list_price,
        COUNT(DISTINCT competitor_id)                                        AS competitors,
        COUNT(*)                                                             AS observations,
        MIN(competitor_price)                                                AS min_competitor_price,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY competitor_price)        AS median_competitor_price,
        MEDIAN((our_price - competitor_price) / competitor_price)            AS median_gap
    FROM recent
    GROUP BY product_id
)
SELECT
    p.sku,
    p.product_name,
    c.category_name                                                              AS category,
    m.list_price,
    ROUND(m.median_competitor_price, 2)                                          AS median_competitor_price,
    m.min_competitor_price,
    m.competitors,
    m.observations,
    ROUND(100 * m.median_gap, 2)                                                 AS price_gap_pct,
    CASE
        WHEN m.median_gap > 0.03 THEN 'ABOVE_MARKET'
        WHEN m.median_gap < -0.03 THEN 'BELOW_MARKET'
        ELSE 'IN_LINE'
    END                                                                          AS price_position
FROM market AS m
INNER JOIN dim_products AS p
    ON m.product_id = p.product_id
INNER JOIN dim_categories AS c
    ON p.category_id = c.category_id
ORDER BY price_gap_pct DESC, p.sku;
