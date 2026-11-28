-- Staging: competitor price observations from the price-feed vendor.
-- Grain: one row per competitor, product, region and observation timestamp.
-- Source quirks handled here:
--   * prices arrive as display text ("$1,099.99") and are parsed to DECIMAL;
--   * availability uses free-text variants ("In Stock", "in_stock", "OOS", ...)
--     and is mapped to IN_STOCK / LIMITED / OUT_OF_STOCK;
--   * scraper retries re-deliver identical observations, which are removed.
CREATE OR REPLACE TABLE stg_pricefeed__competitor_prices AS
WITH source AS (
    SELECT
        UPPER(TRIM(competitor_code))                                         AS competitor_code,
        UPPER(TRIM(region_code))                                             AS region_code,
        UPPER(TRIM(our_sku))                                                 AS product_sku,
        UPPER(TRIM(competitor_sku))                                          AS competitor_sku,
        CAST(REPLACE(REPLACE(TRIM(price_text), '$', ''), ',', '') AS DECIMAL(18, 4)) AS competitor_price,
        UPPER(TRIM(currency))                                                AS currency_code,
        CASE
            WHEN LOWER(TRIM(availability)) IN ('in stock', 'in_stock', 'available') THEN 'IN_STOCK'
            WHEN LOWER(TRIM(availability)) IN ('limited', 'low stock') THEN 'LIMITED'
            WHEN LOWER(TRIM(availability)) IN ('out of stock', 'oos') THEN 'OUT_OF_STOCK'
            ELSE 'UNKNOWN'
        END                                                                  AS availability_status,
        TRIM(source_url)                                                     AS source_url,
        CAST(observed_at AS TIMESTAMP)                                       AS observed_at
    FROM read_csv(COALESCE(getvariable('mercury_raw_dir'), 'data/raw') || '/pricefeed__competitor_prices.csv', header = true, all_varchar = true)
),
deduplicated AS (
    SELECT DISTINCT * FROM source
)
SELECT
    c.competitor_id,
    p.product_id,
    r.region_id,
    d.competitor_sku,
    d.competitor_price,
    d.currency_code,
    d.availability_status,
    d.source_url,
    d.observed_at,
    CAST(d.observed_at AS DATE) AS observed_date
FROM deduplicated AS d
LEFT JOIN stg_pricefeed__competitors AS c
    ON d.competitor_code = c.competitor_code
LEFT JOIN stg_erp__products AS p
    ON d.product_sku = p.sku
LEFT JOIN stg_erp__regions AS r
    ON d.region_code = r.region_code;
