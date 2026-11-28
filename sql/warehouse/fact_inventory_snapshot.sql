-- Warehouse: weekly inventory positions (fact_inventory_snapshot).
-- Grain: snapshot date x warehouse x product. Supplier comes from the product; unit
-- cost is the standard cost valid on the snapshot date (dim_product_prices).
INSERT INTO fact_inventory_snapshot (
    inventory_snapshot_id, snapshot_date_key, product_id, supplier_id, warehouse_id,
    quantity_on_hand, quantity_reserved, quantity_available, reorder_point, unit_cost, created_at
)
SELECT
    ROW_NUMBER() OVER (ORDER BY i.snapshot_date, i.warehouse_id, i.product_id) AS inventory_snapshot_id,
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
FROM stg_erp__inventory_snapshots AS i
INNER JOIN stg_erp__products AS p
    ON i.product_id = p.product_id
INNER JOIN dim_product_prices AS v
    ON i.product_id = v.product_id
   AND i.snapshot_date BETWEEN v.valid_from AND v.valid_to
ORDER BY inventory_snapshot_id;
