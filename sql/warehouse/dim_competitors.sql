-- Warehouse: competitors (dim_competitors).
INSERT INTO dim_competitors (
    competitor_id, competitor_name, competitor_code, website_url, competitor_status, created_at, updated_at
)
SELECT competitor_id, competitor_name, competitor_code, website_url, competitor_status, created_at, updated_at
FROM stg_pricefeed__competitors
ORDER BY competitor_id;
