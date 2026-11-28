-- Incremental: append new returns to fact_returns.
-- A return can refer to a sale from an earlier delivery (a December sale returned
-- in January); the sale is looked up in the whole fact_sales table.
-- Idempotent: return_id values already loaded are skipped.
INSERT INTO fact_returns (
    return_id, sales_id, return_date_key, product_id, customer_id, region_id,
    quantity_returned, refund_unit_amount, return_reason, created_at
)
SELECT
    r.return_id,
    s.sales_id,
    CAST(strftime(r.return_date, '%Y%m%d') AS INTEGER) AS return_date_key,
    s.product_id,
    s.customer_id,
    s.region_id,
    r.quantity_returned,
    r.refund_unit_amount,
    r.return_reason,
    r.return_ts                                        AS created_at
FROM incoming.stg_erp__returns AS r
INNER JOIN fact_sales AS s
    ON r.order_line_id = s.order_line_id
WHERE NOT EXISTS (
    SELECT 1 FROM fact_returns AS f WHERE f.return_id = r.return_id
)
ORDER BY r.return_id;
