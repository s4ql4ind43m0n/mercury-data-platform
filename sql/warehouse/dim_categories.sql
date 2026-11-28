-- Warehouse: category hierarchy (dim_categories).
-- Parents are inserted before children so the self-referencing foreign key holds.
INSERT INTO dim_categories (
    category_id, category_name, parent_category_id, category_status, created_at, updated_at
)
SELECT category_id, category_name, parent_category_id, category_status, created_at, updated_at
FROM stg_erp__categories
WHERE parent_category_id IS NULL
ORDER BY category_id;

INSERT INTO dim_categories (
    category_id, category_name, parent_category_id, category_status, created_at, updated_at
)
SELECT category_id, category_name, parent_category_id, category_status, created_at, updated_at
FROM stg_erp__categories
WHERE parent_category_id IS NOT NULL
ORDER BY category_id;
