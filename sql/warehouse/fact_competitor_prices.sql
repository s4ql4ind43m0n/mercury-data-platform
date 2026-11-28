-- Warehouse: competitor price observations (fact_competitor_prices).
INSERT INTO fact_competitor_prices (
    competitor_price_id, observed_date_key, product_id, competitor_id, region_id, competitor_sku,
    competitor_price, currency_code, availability_status, source_url, observed_at, created_at
)
SELECT
    ROW_NUMBER() OVER (ORDER BY observed_at, competitor_id, region_id, product_id) AS competitor_price_id,
    CAST(strftime(observed_date, '%Y%m%d') AS INTEGER) AS observed_date_key,
    product_id,
    competitor_id,
    region_id,
    competitor_sku,
    competitor_price,
    currency_code,
    availability_status,
    source_url,
    observed_at,
    observed_at                                        AS created_at
FROM stg_pricefeed__competitor_prices
ORDER BY competitor_price_id;
