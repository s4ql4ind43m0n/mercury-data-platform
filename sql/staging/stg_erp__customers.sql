-- Staging: customers from the ERP extract.
-- Grain: one row per customer. Consumer accounts have no name in the source
-- (names of private individuals are not extracted); organisation accounts do.
CREATE OR REPLACE TABLE stg_erp__customers AS
SELECT
    CAST(c.customer_id AS BIGINT)        AS customer_id,
    UPPER(TRIM(c.customer_code))         AS customer_code,
    NULLIF(TRIM(c.customer_name), '')    AS customer_name,
    TRIM(c.segment)                      AS customer_segment,
    r.region_id                          AS region_id,
    UPPER(TRIM(c.status))                AS customer_status,
    CAST(c.created_at AS TIMESTAMP)      AS created_at,
    CAST(c.updated_at AS TIMESTAMP)      AS updated_at
FROM read_csv(COALESCE(getvariable('mercury_raw_dir'), 'data/raw') || '/erp__customers.csv', header = true, all_varchar = true) AS c
LEFT JOIN stg_erp__regions AS r
    ON UPPER(TRIM(c.region_code)) = r.region_code;
