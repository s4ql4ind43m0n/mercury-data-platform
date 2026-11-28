-- Warehouse: sales at order-line grain (fact_sales).
-- unit_cost is the standard cost valid on the order date and price_version_key
-- points at the dim_product_prices version valid on that date; region is the
-- customer's region. created_at carries the source order timestamp so rebuilds
-- are deterministic.
INSERT INTO fact_sales (
    sales_id, order_id, order_line_id, order_date_key, product_id, customer_id, region_id,
    promotion_id, quantity_sold, unit_price, unit_cost, discount_amount, price_version_key, created_at
)
SELECT
    ROW_NUMBER() OVER (ORDER BY l.order_line_id)        AS sales_id,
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
FROM stg_erp__order_lines AS l
INNER JOIN stg_erp__orders AS o
    ON l.order_id = o.order_id
INNER JOIN stg_erp__customers AS c
    ON o.customer_id = c.customer_id
INNER JOIN dim_product_prices AS v
    ON l.product_id = v.product_id
   AND o.order_date BETWEEN v.valid_from AND v.valid_to
ORDER BY sales_id;
