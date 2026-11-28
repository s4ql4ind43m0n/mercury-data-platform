-- Warehouse: promotions (dim_promotions). Dates become dim_date keys.
INSERT INTO dim_promotions (
    promotion_id, promotion_code, promotion_name, promotion_type, start_date_key, end_date_key,
    discount_percent, discount_amount, promotion_status, created_at, updated_at
)
SELECT
    promotion_id,
    promotion_code,
    promotion_name,
    promotion_type,
    CAST(strftime(start_date, '%Y%m%d') AS INTEGER) AS start_date_key,
    CAST(strftime(end_date, '%Y%m%d') AS INTEGER)   AS end_date_key,
    discount_percent,
    discount_amount,
    promotion_status,
    created_at,
    updated_at
FROM stg_erp__promotions
ORDER BY promotion_id;
