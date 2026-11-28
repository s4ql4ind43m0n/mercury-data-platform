-- Incremental: product price history (dim_product_prices, SCD type 2).
-- For each product with new changes in the batch:
--   1. close the current version (valid_to = day before the first new change,
--      is_current = false);
--   2. append the new versions; the last one becomes current.
-- Changes already in the dimension (same product and valid_from) are skipped, so
-- re-applying a batch changes nothing. A change dated on or before the current
-- version's start (back-dated) stops the load: history is append-only here.

CREATE OR REPLACE TEMP TABLE scd2_new_changes AS
SELECT c.*
FROM incoming.stg_erp__price_changes AS c
WHERE NOT EXISTS (
    SELECT 1
    FROM dim_product_prices AS v
    WHERE v.product_id = c.product_id
      AND v.valid_from = c.effective_date
);

SELECT CASE WHEN COUNT(*) > 0
            THEN error('back-dated price change in batch: ' || string_agg(n.price_change_id, ', '))
       END
FROM scd2_new_changes AS n
INNER JOIN dim_product_prices AS v
    ON v.product_id = n.product_id
   AND v.is_current
   AND n.effective_date <= v.valid_from;

CREATE OR REPLACE TEMP TABLE scd2_new_versions AS
WITH new_products AS (
    -- Products new in this batch start with an INITIAL version, as in the full load.
    SELECT
        p.product_id,
        COALESCE(f.old_list_price, p.list_price)        AS list_price,
        COALESCE(f.old_standard_cost, p.standard_cost)  AS standard_cost,
        CAST(p.created_at AS DATE)                      AS valid_from,
        'INITIAL'                                       AS change_reason,
        CAST(NULL AS VARCHAR)                           AS price_change_id
    FROM dim_products AS p
    LEFT JOIN (
        SELECT product_id,
               arg_min(old_list_price, effective_date)    AS old_list_price,
               arg_min(old_standard_cost, effective_date) AS old_standard_cost
        FROM scd2_new_changes
        GROUP BY product_id
    ) AS f
        ON p.product_id = f.product_id
    WHERE NOT EXISTS (SELECT 1 FROM dim_product_prices AS v WHERE v.product_id = p.product_id)
),
candidates AS (
    SELECT * FROM new_products
    UNION ALL
    SELECT product_id, new_list_price, new_standard_cost, effective_date, change_reason, price_change_id
    FROM scd2_new_changes
),
windowed AS (
    SELECT
        *,
        LEAD(valid_from) OVER (PARTITION BY product_id ORDER BY valid_from) AS next_valid_from
    FROM candidates
)
SELECT
    (SELECT COALESCE(MAX(price_version_key), 0) FROM dim_product_prices)
        + ROW_NUMBER() OVER (ORDER BY w.valid_from, w.product_id)            AS price_version_key,
    w.product_id,
    COALESCE((SELECT MAX(v.version_number) FROM dim_product_prices AS v WHERE v.product_id = w.product_id), 0)
        + ROW_NUMBER() OVER (PARTITION BY w.product_id ORDER BY w.valid_from) AS version_number,
    w.list_price,
    w.standard_cost,
    w.valid_from,
    COALESCE(CAST(w.next_valid_from - INTERVAL 1 DAY AS DATE), DATE '9999-12-31') AS valid_to,
    w.next_valid_from IS NULL                                                  AS is_current,
    w.change_reason,
    w.price_change_id
FROM windowed AS w;

UPDATE dim_product_prices AS v
SET valid_to = CAST(s.first_valid_from - INTERVAL 1 DAY AS DATE),
    is_current = false
FROM (
    SELECT product_id, MIN(valid_from) AS first_valid_from
    FROM scd2_new_versions
    GROUP BY product_id
) AS s
WHERE v.product_id = s.product_id
  AND v.is_current;

INSERT INTO dim_product_prices (
    price_version_key, product_id, version_number, list_price, standard_cost,
    valid_from, valid_to, is_current, change_reason, price_change_id
)
SELECT
    price_version_key, product_id, version_number, list_price, standard_cost,
    valid_from, valid_to, is_current, change_reason, price_change_id
FROM scd2_new_versions
ORDER BY price_version_key;

DROP TABLE scd2_new_changes;
DROP TABLE scd2_new_versions;
