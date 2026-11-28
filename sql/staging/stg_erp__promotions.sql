-- Staging: promotions from the ERP extract.
-- Grain: one row per promotion. Exactly one of discount_percent / discount_amount is set.
CREATE OR REPLACE TABLE stg_erp__promotions AS
SELECT
    CAST(promotion_id AS BIGINT)                         AS promotion_id,
    UPPER(TRIM(promotion_code))                          AS promotion_code,
    TRIM(promotion_name)                                 AS promotion_name,
    UPPER(TRIM(promotion_type))                          AS promotion_type,
    CAST(start_date AS DATE)                             AS start_date,
    CAST(end_date AS DATE)                               AS end_date,
    CAST(NULLIF(discount_percent, '') AS DECIMAL(9, 4))  AS discount_percent,
    CAST(NULLIF(discount_amount, '') AS DECIMAL(18, 4))  AS discount_amount,
    UPPER(TRIM(status))                                  AS promotion_status,
    CAST(created_at AS TIMESTAMP)                        AS created_at,
    CAST(updated_at AS TIMESTAMP)                        AS updated_at
FROM read_csv(COALESCE(getvariable('mercury_raw_dir'), 'data/raw') || '/erp__promotions.csv', header = true, all_varchar = true);
