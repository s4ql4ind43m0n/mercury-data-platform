-- Warehouse: product price history (dim_product_prices), slowly changing dimension type 2.
-- Grain: one row per product and price version. A version is valid from valid_from
-- to valid_to inclusive; the current version has valid_to = 9999-12-31.
-- Version 1 starts on the date the product was created, at the price before the
-- first logged change (or the current price if the product never changed).
-- Surrogate keys are numbered by (valid_from, product_id), so versions that an
-- incremental load appends later get the same keys a full rebuild would give.
INSERT INTO dim_product_prices (
    price_version_key, product_id, version_number, list_price, standard_cost,
    valid_from, valid_to, is_current, change_reason, price_change_id
)
WITH first_change AS (
    SELECT
        product_id,
        arg_min(old_list_price, effective_date)    AS list_price,
        arg_min(old_standard_cost, effective_date) AS standard_cost
    FROM stg_erp__price_changes
    GROUP BY product_id
),
versions AS (
    SELECT
        p.product_id,
        COALESCE(f.list_price, p.list_price)        AS list_price,
        COALESCE(f.standard_cost, p.standard_cost)  AS standard_cost,
        CAST(p.created_at AS DATE)                  AS valid_from,
        'INITIAL'                                   AS change_reason,
        CAST(NULL AS VARCHAR)                       AS price_change_id
    FROM stg_erp__products AS p
    LEFT JOIN first_change AS f
        ON p.product_id = f.product_id
    UNION ALL
    SELECT
        product_id,
        new_list_price,
        new_standard_cost,
        effective_date,
        change_reason,
        price_change_id
    FROM stg_erp__price_changes
),
windowed AS (
    SELECT
        *,
        LEAD(valid_from) OVER (PARTITION BY product_id ORDER BY valid_from) AS next_valid_from
    FROM versions
)
SELECT
    ROW_NUMBER() OVER (ORDER BY valid_from, product_id)                      AS price_version_key,
    product_id,
    ROW_NUMBER() OVER (PARTITION BY product_id ORDER BY valid_from)          AS version_number,
    list_price,
    standard_cost,
    valid_from,
    COALESCE(CAST(next_valid_from - INTERVAL 1 DAY AS DATE), DATE '9999-12-31') AS valid_to,
    next_valid_from IS NULL                                                   AS is_current,
    change_reason,
    price_change_id
FROM windowed
ORDER BY price_version_key;
