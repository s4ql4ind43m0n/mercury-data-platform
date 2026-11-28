-- Staging: warehouses from the ERP extract.
-- Grain: one row per warehouse. The source refers to regions by code.
CREATE OR REPLACE TABLE stg_erp__warehouses AS
SELECT
    CAST(w.warehouse_id AS BIGINT)       AS warehouse_id,
    UPPER(TRIM(w.warehouse_code))        AS warehouse_code,
    TRIM(w.warehouse_name)               AS warehouse_name,
    r.region_id                          AS region_id,
    UPPER(TRIM(w.status))                AS warehouse_status,
    CAST(w.created_at AS TIMESTAMP)      AS created_at,
    CAST(w.updated_at AS TIMESTAMP)      AS updated_at
FROM read_csv(COALESCE(getvariable('mercury_raw_dir'), 'data/raw') || '/erp__warehouses.csv', header = true, all_varchar = true) AS w
LEFT JOIN stg_erp__regions AS r
    ON UPPER(TRIM(w.region_code)) = r.region_code;
