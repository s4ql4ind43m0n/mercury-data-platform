-- Staging: list-price and standard-cost change log from the ERP extract.
-- Grain: one row per real change (product x effective date).
-- Source quirks handled here:
--   * overlapping extract windows re-send some change records a day later:
--     keep the most recently extracted copy of each price_change_id;
--   * the ERP logs "no-op" re-saves (PRICE_REVIEW) where neither price nor
--     cost changed: dropped, otherwise they would create empty history versions;
--   * change reasons arrive in mixed case with spaces ("competitor match "):
--     trimmed, upper-cased, spaces replaced by underscores.
CREATE OR REPLACE TABLE stg_erp__price_changes AS
WITH source AS (
    SELECT
        UPPER(TRIM(price_change_id))                                AS price_change_id,
        UPPER(TRIM(product_sku))                                    AS product_sku,
        CAST(effective_date AS DATE)                                AS effective_date,
        CAST(old_list_price AS DECIMAL(18, 4))                      AS old_list_price,
        CAST(new_list_price AS DECIMAL(18, 4))                      AS new_list_price,
        CAST(old_standard_cost AS DECIMAL(18, 4))                   AS old_standard_cost,
        CAST(new_standard_cost AS DECIMAL(18, 4))                   AS new_standard_cost,
        REPLACE(UPPER(TRIM(change_reason)), ' ', '_')               AS change_reason,
        CAST(changed_at AS TIMESTAMP)                               AS changed_at,
        CAST(extracted_at AS TIMESTAMP)                             AS extracted_at
    FROM read_csv(COALESCE(getvariable('mercury_raw_dir'), 'data/raw') || '/erp__price_changes.csv', header = true, all_varchar = true)
),
deduplicated AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY price_change_id ORDER BY extracted_at DESC) AS copy_rank
    FROM source
)
SELECT
    d.price_change_id,
    p.product_id,
    d.effective_date,
    d.old_list_price,
    d.new_list_price,
    d.old_standard_cost,
    d.new_standard_cost,
    d.change_reason,
    d.changed_at
FROM deduplicated AS d
LEFT JOIN stg_erp__products AS p
    ON d.product_sku = p.sku
WHERE d.copy_rank = 1
  AND (d.new_list_price <> d.old_list_price OR d.new_standard_cost <> d.old_standard_cost);
