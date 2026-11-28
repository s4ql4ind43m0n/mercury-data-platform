-- Warehouse: returns (fact_returns), linked to the original sale.
-- Product, customer and region come from the sale, not from the return record.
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
FROM stg_erp__returns AS r
INNER JOIN fact_sales AS s
    ON r.order_line_id = s.order_line_id
ORDER BY r.return_id;
