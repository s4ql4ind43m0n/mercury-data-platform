-- Warehouse: calendar dimension (dim_date).
-- The row logic is a table macro so the incremental load (sql/incremental/dim_date.sql)
-- extends the calendar with exactly the same columns.
-- Covers every date referenced in staging: orders, returns, inventory
-- snapshots, competitor observations and promotion windows.
-- Assumption: the fiscal year starts on 1 July and is named after the calendar
-- year in which it ends (July 2025 is FY2026 Q1). Change it here if needed.
CREATE OR REPLACE MACRO dim_date_rows(first_date, last_date) AS TABLE
SELECT
    CAST(strftime(full_date, '%Y%m%d') AS INTEGER)                  AS date_key,
    full_date,
    CAST(isodow(full_date) AS SMALLINT)                             AS day_of_week,
    dayname(full_date)                                              AS day_name,
    CAST(day(full_date) AS SMALLINT)                                AS day_of_month,
    CAST(weekofyear(full_date) AS SMALLINT)                         AS week_of_year,
    CAST(month(full_date) AS SMALLINT)                              AS month_number,
    monthname(full_date)                                            AS month_name,
    CAST(quarter(full_date) AS SMALLINT)                            AS quarter_number,
    year(full_date)                                                 AS year_number,
    CASE WHEN month(full_date) >= 7 THEN year(full_date) + 1 ELSE year(full_date) END AS fiscal_year,
    CAST(((month(full_date) + 5) % 12) // 3 + 1 AS SMALLINT)        AS fiscal_quarter,
    isodow(full_date) IN (6, 7)                                     AS is_weekend
FROM (
    SELECT CAST(unnest(generate_series(first_date, last_date, INTERVAL 1 DAY)) AS DATE) AS full_date
) AS calendar
ORDER BY full_date;

INSERT INTO dim_date (
    date_key, full_date, day_of_week, day_name, day_of_month, week_of_year,
    month_number, month_name, quarter_number, year_number, fiscal_year,
    fiscal_quarter, is_weekend
)
SELECT *
FROM dim_date_rows(
    (SELECT MIN(d) FROM (
        SELECT order_date AS d FROM stg_erp__orders
        UNION ALL SELECT return_date FROM stg_erp__returns
        UNION ALL SELECT snapshot_date FROM stg_erp__inventory_snapshots
        UNION ALL SELECT observed_date FROM stg_pricefeed__competitor_prices
        UNION ALL SELECT start_date FROM stg_erp__promotions
        UNION ALL SELECT end_date FROM stg_erp__promotions
    )),
    (SELECT MAX(d) FROM (
        SELECT order_date AS d FROM stg_erp__orders
        UNION ALL SELECT return_date FROM stg_erp__returns
        UNION ALL SELECT snapshot_date FROM stg_erp__inventory_snapshots
        UNION ALL SELECT observed_date FROM stg_pricefeed__competitor_prices
        UNION ALL SELECT start_date FROM stg_erp__promotions
        UNION ALL SELECT end_date FROM stg_erp__promotions
    ))
);
