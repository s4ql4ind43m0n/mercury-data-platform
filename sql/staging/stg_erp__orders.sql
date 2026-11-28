-- Staging: order headers from the ERP extract.
-- Grain: one row per order. Customer arrives as a code and is resolved to an id.
CREATE OR REPLACE TABLE stg_erp__orders AS
SELECT
    UPPER(TRIM(o.order_id))              AS order_id,
    c.customer_id                        AS customer_id,
    CAST(o.order_ts AS TIMESTAMP)        AS order_ts,
    CAST(o.order_ts AS DATE)             AS order_date,
    UPPER(TRIM(o.order_status))          AS order_status
FROM read_csv(COALESCE(getvariable('mercury_raw_dir'), 'data/raw') || '/erp__orders.csv', header = true, all_varchar = true) AS o
LEFT JOIN stg_erp__customers AS c
    ON UPPER(TRIM(o.customer_code)) = c.customer_code;
