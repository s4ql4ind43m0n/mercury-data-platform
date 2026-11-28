-- Incremental: append new competitor price observations to fact_competitor_prices.
-- Idempotent: observations already loaded (same competitor, product, region and
-- timestamp) are skipped; the batch re-delivers the last day of the previous one.
INSERT INTO fact_competitor_prices (
    competitor_price_id, observed_date_key, product_id, competitor_id, region_id, competitor_sku,
    competitor_price, currency_code, availability_status, source_url, observed_at, created_at
)
SELECT
    (SELECT COALESCE(MAX(competitor_price_id), 0) FROM fact_competitor_prices)
        + ROW_NUMBER() OVER (ORDER BY c.observed_at, c.competitor_id, c.region_id, c.product_id) AS competitor_price_id,
    CAST(strftime(c.observed_date, '%Y%m%d') AS INTEGER) AS observed_date_key,
    c.product_id,
    c.competitor_id,
    c.region_id,
    c.competitor_sku,
    c.competitor_price,
    c.currency_code,
    c.availability_status,
    c.source_url,
    c.observed_at,
    c.observed_at                                        AS created_at
FROM incoming.stg_pricefeed__competitor_prices AS c
WHERE NOT EXISTS (
    SELECT 1
    FROM fact_competitor_prices AS f
    WHERE f.competitor_id = c.competitor_id
      AND f.product_id = c.product_id
      AND f.region_id = c.region_id
      AND f.observed_at = c.observed_at
)
ORDER BY competitor_price_id;
