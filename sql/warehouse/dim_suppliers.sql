-- Warehouse: suppliers (dim_suppliers).
INSERT INTO dim_suppliers (
    supplier_id, supplier_name, supplier_code, supplier_status, contact_email, created_at, updated_at
)
SELECT supplier_id, supplier_name, supplier_code, supplier_status, contact_email, created_at, updated_at
FROM stg_erp__suppliers
ORDER BY supplier_id;
