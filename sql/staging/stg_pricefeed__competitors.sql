-- Staging: competitor reference list from the price-feed vendor.
-- Grain: one row per competitor.
CREATE OR REPLACE TABLE stg_pricefeed__competitors AS
SELECT
    CAST(competitor_id AS BIGINT)        AS competitor_id,
    TRIM(competitor_name)                AS competitor_name,
    UPPER(TRIM(competitor_code))         AS competitor_code,
    LOWER(TRIM(website_url))             AS website_url,
    UPPER(TRIM(status))                  AS competitor_status,
    CAST(created_at AS TIMESTAMP)        AS created_at,
    CAST(updated_at AS TIMESTAMP)        AS updated_at
FROM read_csv(COALESCE(getvariable('mercury_raw_dir'), 'data/raw') || '/pricefeed__competitors.csv', header = true, all_varchar = true);
