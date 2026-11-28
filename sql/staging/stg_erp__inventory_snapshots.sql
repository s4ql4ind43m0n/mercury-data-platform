-- Staging: weekly inventory positions from the ERP extract.
-- Grain: one row per snapshot date, warehouse and product.
-- The source does not send available quantity; derive it here.
CREATE OR REPLACE TABLE stg_erp__inventory_snapshots AS
SELECT
    CAST(i.snapshot_date AS DATE)                AS snapshot_date,
    w.warehouse_id                               AS warehouse_id,
    p.product_id                                 AS product_id,
    CAST(i.qty_on_hand AS INTEGER)               AS quantity_on_hand,
    CAST(i.qty_reserved AS INTEGER)              AS quantity_reserved,
    CAST(i.qty_on_hand AS INTEGER) - CAST(i.qty_reserved AS INTEGER) AS quantity_available,
    CAST(i.reorder_point AS INTEGER)             AS reorder_point
FROM read_csv(COALESCE(getvariable('mercury_raw_dir'), 'data/raw') || '/erp__inventory_snapshots.csv', header = true, all_varchar = true) AS i
LEFT JOIN stg_erp__warehouses AS w
    ON UPPER(TRIM(i.warehouse_code)) = w.warehouse_code
LEFT JOIN stg_erp__products AS p
    ON UPPER(TRIM(i.product_sku)) = p.sku;
