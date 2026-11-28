-- Staging: returns from the ERP extract.
-- Grain: one row per return. Blank reasons become NULL.
CREATE OR REPLACE TABLE stg_erp__returns AS
SELECT
    CAST(return_id AS BIGINT)                    AS return_id,
    UPPER(TRIM(order_line_id))                   AS order_line_id,
    CAST(return_ts AS TIMESTAMP)                 AS return_ts,
    CAST(return_ts AS DATE)                      AS return_date,
    CAST(quantity_returned AS INTEGER)           AS quantity_returned,
    CAST(refund_unit_amount AS DECIMAL(18, 4))   AS refund_unit_amount,
    NULLIF(TRIM(reason), '')                     AS return_reason
FROM read_csv(COALESCE(getvariable('mercury_raw_dir'), 'data/raw') || '/erp__returns.csv', header = true, all_varchar = true);
