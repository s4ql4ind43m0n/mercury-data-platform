-- Incremental: append new order lines to fact_sales.
-- Idempotent: lines whose order_line_id is already loaded are skipped (the batch
-- re-sends the last day of the previous delivery). New sales_id values continue
-- from the current maximum in order_line_id order, which is the numbering a full
-- rebuild gives because order numbers only grow.
INSERT INTO fact_sales (
    sales_id, order_id, order_line_id, order_date_key, product_id, customer_id, region_id,
    promotion_id, quantity_sold, unit_price, unit_cost, discount_amount, price_version_key, created_at
)
SELECT
    (SELECT COALESCE(MAX(sales_id), 0) FROM fact_sales)
        + ROW_NUMBER() OVER (ORDER BY l.order_line_id)  AS sales_id,
    l.order_id,
    l.order_line_id,
    CAST(strftime(o.order_date, '%Y%m%d') AS INTEGER)   AS order_date_key,
    l.product_id,
    o.customer_id,
    c.region_id,
    l.promotion_id,
    l.quantity                                          AS quantity_sold,
    l.unit_price,
    v.standard_cost                                     AS unit_cost,
    l.discount_amount,
    v.price_version_key,
    o.order_ts                                          AS created_at
FROM incoming.stg_erp__order_lines AS l
INNER JOIN incoming.stg_erp__orders AS o
    ON l.order_id = o.order_id
INNER JOIN dim_customers AS c
    ON o.customer_id = c.customer_id
INNER JOIN dim_product_prices AS v
    ON l.product_id = v.product_id
   AND o.order_date BETWEEN v.valid_from AND v.valid_to
WHERE NOT EXISTS (
    SELECT 1 FROM fact_sales AS f WHERE f.order_line_id = l.order_line_id
)
ORDER BY sales_id;
