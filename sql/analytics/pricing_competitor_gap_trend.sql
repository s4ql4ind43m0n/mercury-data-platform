-- Analytics: weekly price position by category.
-- Grain: one row per week (Monday start) and leaf category.
-- For each product and week: our list price valid on the observation date
-- (dim_product_prices) and the median of in-stock or limited-stock competitor
-- observations that week. The category row averages the product gaps.
CREATE OR REPLACE VIEW pricing_competitor_gap_trend AS
WITH observations AS (
    SELECT
        CAST(date_trunc('week', d.full_date) AS DATE)   AS week_start,
        f.product_id,
        f.competitor_price,
        v.list_price                                    AS our_price
    FROM fact_competitor_prices AS f
    INNER JOIN dim_date AS d
        ON f.observed_date_key = d.date_key
    INNER JOIN dim_product_prices AS v
        ON f.product_id = v.product_id
       AND d.full_date BETWEEN v.valid_from AND v.valid_to
    WHERE f.availability_status <> 'OUT_OF_STOCK'
),
product_week AS (
    SELECT
        week_start,
        product_id,
        AVG(our_price)                                                   AS our_price,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY competitor_price)    AS competitor_median
    FROM observations
    GROUP BY week_start, product_id
)
SELECT
    pw.week_start,
    c.category_name                                                                  AS category,
    COUNT(*)                                                                         AS products_observed,
    ROUND(AVG(pw.our_price), 2)                                                      AS avg_our_price,
    ROUND(AVG(pw.competitor_median), 2)                                              AS avg_competitor_median,
    ROUND(100 * AVG((pw.our_price - pw.competitor_median) / pw.competitor_median), 2) AS avg_price_gap_pct,
    COUNT(*) FILTER (WHERE pw.our_price > pw.competitor_median * 1.03)               AS products_above_market
FROM product_week AS pw
INNER JOIN dim_products AS p
    ON pw.product_id = p.product_id
INNER JOIN dim_categories AS c
    ON p.category_id = c.category_id
GROUP BY pw.week_start, c.category_name
ORDER BY pw.week_start, category;
