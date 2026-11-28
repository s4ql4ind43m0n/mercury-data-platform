-- Warehouse: product master (dim_products). Type 1: holds the current cost and list price.
-- The price history is in dim_product_prices (type 2).
INSERT INTO dim_products (
    product_id, sku, product_name, category_id, supplier_id, brand_name, product_status,
    standard_cost, list_price, created_at, updated_at
)
SELECT
    product_id, sku, product_name, category_id, supplier_id, brand_name, product_status,
    standard_cost, list_price, created_at, updated_at
FROM stg_erp__products
ORDER BY product_id;
