-- Incremental: extend the calendar (dim_date) to the latest date in the batch.
-- The batch's staging tables are in the `incoming` schema. Uses the dim_date_rows
-- macro created by sql/warehouse/dim_date.sql, so the columns match a full build.
INSERT INTO dim_date
SELECT *
FROM dim_date_rows(
    (SELECT MAX(full_date) + 1 FROM dim_date),
    (SELECT MAX(d) FROM (
        SELECT order_date AS d FROM incoming.stg_erp__orders
        UNION ALL SELECT return_date FROM incoming.stg_erp__returns
        UNION ALL SELECT snapshot_date FROM incoming.stg_erp__inventory_snapshots
        UNION ALL SELECT observed_date FROM incoming.stg_pricefeed__competitor_prices
    ))
);
