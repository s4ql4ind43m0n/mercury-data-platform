-- Staging: product master from the ERP extract.
-- Grain: one row per product. Category arrives as a name and is resolved to an id.
CREATE OR REPLACE TABLE stg_erp__products AS
SELECT
    CAST(p.product_id AS BIGINT)                 AS product_id,
    UPPER(TRIM(p.sku))                           AS sku,
    TRIM(p.product_name)                         AS product_name,
    c.category_id                                AS category_id,
    CAST(p.supplier_id AS BIGINT)                AS supplier_id,
    TRIM(p.brand)                                AS brand_name,
    CASE WHEN LOWER(TRIM(p.is_active)) = 'true' THEN 'ACTIVE' ELSE 'INACTIVE' END AS product_status,
    CAST(p.standard_cost AS DECIMAL(18, 4))      AS standard_cost,
    CAST(p.list_price AS DECIMAL(18, 4))         AS list_price,
    CAST(p.demand_score AS INTEGER)              AS demand_score,
    CAST(p.created_at AS TIMESTAMP)              AS created_at,
    CAST(p.updated_at AS TIMESTAMP)              AS updated_at
FROM read_csv(COALESCE(getvariable('mercury_raw_dir'), 'data/raw') || '/erp__products.csv', header = true, all_varchar = true) AS p
LEFT JOIN stg_erp__categories AS c
    ON TRIM(p.category) = c.category_name;
