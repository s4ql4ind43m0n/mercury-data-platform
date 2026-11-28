-- Staging: product category hierarchy from the ERP extract.
-- Grain: one row per category. The source names the parent; resolve it to an id.
CREATE OR REPLACE TABLE stg_erp__categories AS
WITH source AS (
    SELECT *
    FROM read_csv(COALESCE(getvariable('mercury_raw_dir'), 'data/raw') || '/erp__categories.csv', header = true, all_varchar = true)
)
SELECT
    CAST(child.category_id AS BIGINT)    AS category_id,
    TRIM(child.category_name)            AS category_name,
    CAST(parent.category_id AS BIGINT)   AS parent_category_id,
    UPPER(TRIM(child.status))            AS category_status,
    CAST(child.created_at AS TIMESTAMP)  AS created_at,
    CAST(child.updated_at AS TIMESTAMP)  AS updated_at
FROM source AS child
LEFT JOIN source AS parent
    ON TRIM(child.parent_category_name) = TRIM(parent.category_name);
