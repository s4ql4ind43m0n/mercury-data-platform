-- Warehouse: fulfilment locations (dim_warehouses).
INSERT INTO dim_warehouses (
    warehouse_id, warehouse_code, warehouse_name, region_id, warehouse_status, created_at, updated_at
)
SELECT warehouse_id, warehouse_code, warehouse_name, region_id, warehouse_status, created_at, updated_at
FROM stg_erp__warehouses
ORDER BY warehouse_id;
