-- Analytics: stock positions at or below the reorder point in the latest snapshot.
-- Grain: one row per product and warehouse that needs replenishment.
CREATE OR REPLACE VIEW inventory_reorder_alerts AS
WITH latest AS (
    SELECT MAX(snapshot_date_key) AS snapshot_date_key
    FROM fact_inventory_snapshot
)
SELECT
    d.full_date                                   AS snapshot_date,
    w.warehouse_code,
    p.sku,
    p.product_name,
    i.quantity_on_hand,
    i.quantity_reserved,
    i.quantity_available,
    i.reorder_point,
    i.reorder_point - i.quantity_available        AS units_below_reorder_point,
    i.unit_cost * (i.reorder_point - i.quantity_available) AS cost_to_reach_reorder_point
FROM fact_inventory_snapshot AS i
INNER JOIN latest AS l
    ON i.snapshot_date_key = l.snapshot_date_key
INNER JOIN dim_date AS d
    ON i.snapshot_date_key = d.date_key
INNER JOIN dim_warehouses AS w
    ON i.warehouse_id = w.warehouse_id
INNER JOIN dim_products AS p
    ON i.product_id = p.product_id
WHERE i.quantity_available <= i.reorder_point
ORDER BY units_below_reorder_point DESC, w.warehouse_code, p.sku;
