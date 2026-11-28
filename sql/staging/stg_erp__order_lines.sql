-- Staging: order lines from the ERP extract.
-- Grain: one row per order line.
-- Source quirk: overlapping extract windows re-send some lines a day later.
-- Keep only the most recently extracted copy of each order_line_id.
CREATE OR REPLACE TABLE stg_erp__order_lines AS
WITH source AS (
    SELECT
        UPPER(TRIM(order_line_id))                          AS order_line_id,
        UPPER(TRIM(order_id))                               AS order_id,
        CAST(line_number AS INTEGER)                        AS line_number,
        UPPER(TRIM(product_sku))                            AS product_sku,
        CAST(quantity AS INTEGER)                           AS quantity,
        CAST(unit_price AS DECIMAL(18, 4))                  AS unit_price,
        NULLIF(UPPER(TRIM(promotion_code)), '')             AS promotion_code,
        CAST(discount_amount AS DECIMAL(18, 4))             AS discount_amount,
        CAST(extracted_at AS TIMESTAMP)                     AS extracted_at
    FROM read_csv(COALESCE(getvariable('mercury_raw_dir'), 'data/raw') || '/erp__order_lines.csv', header = true, all_varchar = true)
),
deduplicated AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY order_line_id ORDER BY extracted_at DESC) AS copy_rank
    FROM source
)
SELECT
    d.order_line_id,
    d.order_id,
    d.line_number,
    p.product_id,
    d.quantity,
    d.unit_price,
    pr.promotion_id,
    d.discount_amount,
    d.extracted_at
FROM deduplicated AS d
LEFT JOIN stg_erp__products AS p
    ON d.product_sku = p.sku
LEFT JOIN stg_erp__promotions AS pr
    ON d.promotion_code = pr.promotion_code
WHERE d.copy_rank = 1;
