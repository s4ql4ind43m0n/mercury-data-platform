-- Warehouse: customers (dim_customers).
INSERT INTO dim_customers (
    customer_id, customer_code, customer_name, customer_segment, region_id, customer_status, created_at, updated_at
)
SELECT customer_id, customer_code, customer_name, customer_segment, region_id, customer_status, created_at, updated_at
FROM stg_erp__customers
ORDER BY customer_id;
