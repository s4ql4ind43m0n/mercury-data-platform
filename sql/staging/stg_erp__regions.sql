-- Staging: regions from the ERP extract.
-- Grain: one row per region. Types cast explicitly; status normalised.
CREATE OR REPLACE TABLE stg_erp__regions AS
SELECT
    CAST(region_id AS BIGINT)            AS region_id,
    UPPER(TRIM(region_code))             AS region_code,
    TRIM(region_name)                    AS region_name,
    UPPER(TRIM(country_code))            AS country_code,
    TRIM(country_name)                   AS country_name,
    UPPER(TRIM(currency_code))           AS currency_code,
    UPPER(TRIM(status))                  AS region_status,
    CAST(created_at AS TIMESTAMP)        AS created_at,
    CAST(updated_at AS TIMESTAMP)        AS updated_at
FROM read_csv(COALESCE(getvariable('mercury_raw_dir'), 'data/raw') || '/erp__regions.csv', header = true, all_varchar = true);
