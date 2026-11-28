-- Incremental: append new weekly stock positions to fact_inventory_snapshot.
-- Idempotent: rows whose grain (snapshot date, warehouse, product) is already loaded are skipped.
INSERT INTO fact_inventory_snapshot (
    inventory_snapshot_id, snapshot_date_key, product_id, supplier_id, warehouse_id,
    quantity_on_hand, quantity_reserved, quantity_available, reorder_point, unit_cost, created_at
)
SELECT
    (SELECT COALESCE(MAX(inventory_snapshot_id), 0) FROM fact_inventory_snapshot)
        + ROW_NUMBER() OVER (ORDER BY i.snapshot_date, i.warehouse_id, i.product_id) AS inventory_snapshot_id,
    CAST(strftime(i.snapshot_date, '%Y%m%d') AS INTEGER) AS snapshot_date_key,
    i.product_id,
    p.supplier_id,
    i.warehouse_id,
    i.quantity_on_hand,
    i.quantity_reserved,
    i.quantity_available,
    i.reorder_point,
    v.standard_cost                                      AS unit_cost,
    CAST(i.snapshot_date AS TIMESTAMP)                   AS created_at
FROM incoming.stg_erp__inventory_snapshots AS i
INNER JOIN dim_products AS p
    ON i.product_id = p.product_id
INNER JOIN dim_product_prices AS v
    ON i.product_id = v.product_id
   AND i.snapshot_date BETWEEN v.valid_from AND v.valid_to
WHERE NOT EXISTS (
    SELECT 1
    FROM fact_inventory_snapshot AS f
    WHERE f.snapshot_date_key = CAST(strftime(i.snapshot_date, '%Y%m%d') AS INTEGER)
      AND f.warehouse_id = i.warehouse_id
      AND f.product_id = i.product_id
)
ORDER BY inventory_snapshot_id;
