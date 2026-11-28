-- Incremental: product master (dim_products, type 1) from the batch's full product snapshot.
-- Changed attributes are overwritten in place; new products are inserted.
-- category_id and supplier_id are foreign keys: DuckDB executes an update of an
-- indexed column as delete + insert, which a referenced row cannot survive. A
-- product that moves category or supplier therefore stops the load (use a full
-- refresh) instead of being updated.
SELECT CASE WHEN COUNT(*) > 0
            THEN error('product category or supplier changed for product_id ' || string_agg(CAST(s.product_id AS VARCHAR), ', ') || '; run a full refresh')
       END
FROM incoming.stg_erp__products AS s
INNER JOIN dim_products AS t
    ON t.product_id = s.product_id
WHERE t.category_id <> s.category_id OR t.supplier_id <> s.supplier_id;

MERGE INTO dim_products AS t
USING incoming.stg_erp__products AS s
    ON t.product_id = s.product_id
WHEN MATCHED AND (
       t.sku <> s.sku OR t.product_name <> s.product_name
    OR t.brand_name IS DISTINCT FROM s.brand_name OR t.product_status <> s.product_status
    OR t.standard_cost <> s.standard_cost OR t.list_price <> s.list_price
    OR t.updated_at <> s.updated_at
) THEN UPDATE SET
    sku = s.sku,
    product_name = s.product_name,
    brand_name = s.brand_name,
    product_status = s.product_status,
    standard_cost = s.standard_cost,
    list_price = s.list_price,
    updated_at = s.updated_at
WHEN NOT MATCHED THEN INSERT (
    product_id, sku, product_name, category_id, supplier_id, brand_name, product_status,
    standard_cost, list_price, created_at, updated_at
) VALUES (
    s.product_id, s.sku, s.product_name, s.category_id, s.supplier_id, s.brand_name, s.product_status,
    s.standard_cost, s.list_price, s.created_at, s.updated_at
);
