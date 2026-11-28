-- Warehouse: regions (dim_regions).
INSERT INTO dim_regions (
    region_id, region_name, country_code, country_name, currency_code, region_status, created_at, updated_at
)
SELECT region_id, region_name, country_code, country_name, currency_code, region_status, created_at, updated_at
FROM stg_erp__regions
ORDER BY region_id;
