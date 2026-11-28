# Data Dictionary

All data is synthetic (see `data_generator/`). Amounts are USD. Row counts are for the default seed (42): "2025" after `make pipeline` (full refresh of the initial extract), "+ Jan 2026" after `make incremental`.

## Dataset inventory

| Dataset | Layer | Grain | Source | Rows (2025) | Rows (+ Jan 2026) |
| --- | --- | --- | --- | ---: | ---: |
| `data/raw/erp__*.csv` (12 files) | Raw | as extracted | synthetic ERP | – | – |
| `data/raw/pricefeed__*.csv` (2 files) | Raw | as delivered | synthetic price feed | – | – |
| `data/raw/batches/2026-01/*.csv` (7 files) | Raw | as delivered, overlaps 31 Dec 2025 | incremental batch | – | – |
| `stg_erp__regions` | Staging | region | `erp__regions.csv` | 4 | |
| `stg_erp__categories` | Staging | category | `erp__categories.csv` | 11 | |
| `stg_erp__suppliers` | Staging | supplier | `erp__suppliers.csv` | 7 | |
| `stg_erp__warehouses` | Staging | warehouse | `erp__warehouses.csv` | 4 | |
| `stg_erp__customers` | Staging | customer | `erp__customers.csv` | 600 | |
| `stg_erp__products` | Staging | product | `erp__products.csv` | 63 | |
| `stg_erp__price_changes` | Staging | real list-price or cost change | `erp__price_changes.csv` | 32 | |
| `stg_erp__promotions` | Staging | promotion | `erp__promotions.csv` | 7 | |
| `stg_erp__orders` | Staging | order | `erp__orders.csv` | 8,478 | |
| `stg_erp__order_lines` | Staging | order line (latest extract) | `erp__order_lines.csv` | 13,474 | |
| `stg_erp__returns` | Staging | return | `erp__returns.csv` | 427 | |
| `stg_erp__inventory_snapshots` | Staging | week × warehouse × product | `erp__inventory_snapshots.csv` | 13,104 | |
| `stg_pricefeed__competitors` | Staging | competitor | `pricefeed__competitors.csv` | 4 | |
| `stg_pricefeed__competitor_prices` | Staging | distinct observation | `pricefeed__competitor_prices.csv` | 26,288 | |
| `dim_*` (9 tables) | Warehouse | one row per member | staging | see README | see README |
| `dim_product_prices` | Warehouse | product × price version (SCD type 2) | products + price changes | 95 | 99 |
| `fact_sales` | Warehouse | order line | staging | 13,474 | 14,455 |
| `fact_returns` | Warehouse | return | staging + `fact_sales` | 427 | 472 |
| `fact_inventory_snapshot` | Warehouse | week × warehouse × product | staging | 13,104 | 14,112 |
| `fact_competitor_prices` | Warehouse | observation | staging | 26,288 | 28,272 |
| `etl_load_state` | Metadata | load (batch) × warehouse table | runner | 14 | 21 |
| `sales_monthly_performance` | Analytics (view) | month | facts | 12 | 13 |
| `pricing_margin_by_category` | Analytics (view) | leaf category | facts | 7 | 7 |
| `pricing_competitor_price_gap` | Analytics (view) | product carried by a competitor | facts + price history | 63 | 63 |
| `inventory_reorder_alerts` | Analytics (view) | product × warehouse below reorder point | facts | 30 | 31 |
| `promotion_effectiveness` | Analytics (view) | promotion | facts | 7 | 7 |
| `pricing_price_change_impact` | Analytics (view) | list-price change with complete 21-day windows | facts + price history | 32 | 32 |
| `pricing_competitor_gap_trend` | Analytics (view) | week × leaf category | facts + price history | 371 | 399 |
| `pricing_realized_vs_list` | Analytics (view) | month × leaf category | facts + price history | 84 | 91 |

Staging tables are rebuilt by a full refresh only; an incremental load stages its batch in the temporary `incoming` schema and drops it after the load. Column types and constraints for the warehouse are in `sql/ddl/schema.sql`; each table carries a `COMMENT`.

## New tables in 0.3.0

### `erp__price_changes.csv` (raw)

| Column | Meaning |
| --- | --- |
| `price_change_id` | change record id (`PC-00001`); re-sent records repeat it with a later `extracted_at` |
| `product_sku` | product code |
| `effective_date` | first day the new price applies |
| `old_list_price`, `new_list_price` | list price before and from the effective date |
| `old_standard_cost`, `new_standard_cost` | standard cost before and from the effective date |
| `change_reason` | free text in mixed case (`competitor match `, `SUPPLIER_COST`, `price review`, ...) |
| `changed_at` | when the change was entered (2 to 6 days before it takes effect) |
| `extracted_at` | extract timestamp |

### `dim_product_prices` (warehouse, SCD type 2)

| Column | Meaning |
| --- | --- |
| `price_version_key` | surrogate key, numbered by `(valid_from, product_id)` |
| `product_id` | product (FK to `dim_products`) |
| `version_number` | 1, 2, ... per product in date order |
| `list_price`, `standard_cost` | values valid in the window |
| `valid_from`, `valid_to` | validity window, both inclusive; `valid_to = 9999-12-31` for the current version |
| `is_current` | true for exactly one version per product (`CHECK is_current = (valid_to = 9999-12-31)`) |
| `change_reason` | `INITIAL`, `COMPETITOR_MATCH`, `MARKET_ALIGNMENT`, `SUPPLIER_COST`, `MARGIN_RECOVERY`, `CLEARANCE` |
| `price_change_id` | source change record; NULL for version 1 |

Version 1 starts on the product's creation date (1 June 2024) at the price before its first change.

### `fact_sales.price_version_key`

The `dim_product_prices` version valid on the order date. Not declared as a `FOREIGN KEY` (DuckDB cannot update a referenced row in place, which closing a version needs; see ADR-005); tests check it like one.

### `etl_load_state` (metadata)

| Column | Meaning |
| --- | --- |
| `batch_id` | `YYYY-MM`; for a full refresh, the month of the latest order in the extract |
| `table_name` | warehouse table |
| `load_mode` | `full` or `incremental` |
| `rows_inserted` | rows added by this load (a forced re-run adds its own, normally zero, delta) |
| `rows_updated` | existing rows changed in place (type 1 overwrites, closed SCD2 versions) |
| `row_count_after` | table rows after the load |
| `high_watermark` | latest event time in the table after the load (order, return, snapshot or observation time; `valid_from`; `updated_at`; calendar date) |
| `loaded_at` | wall-clock time of the load (the only non-deterministic column) |

## Metric definitions

| Metric | Definition | Used in |
| --- | --- | --- |
| Gross revenue | `SUM(quantity_sold * unit_price)` | sales, category, promotion views |
| Discounts | `SUM(discount_amount)` (line-level, already multiplied by quantity) | sales, category, promotion, realisation views |
| Net revenue | gross revenue − discounts | all sales views |
| Cost of goods | `SUM(quantity_sold * unit_cost)`; `unit_cost` = standard cost valid on the order date | sales, category views |
| Gross margin % | (net revenue − cost of goods) ÷ net revenue × 100 | sales, category, promotion views |
| Discount % | discounts ÷ gross revenue × 100 | category, promotion views |
| Return rate % | units returned ÷ units sold × 100 | category view |
| Units returned (monthly) | returned units attributed to the month of the original sale | sales view |
| List value | `SUM(quantity_sold * list_price)` with the list price of the version valid on the order date | realisation view |
| Price realisation % | net revenue ÷ list value × 100 | realisation view, dashboard |
| Median competitor price | median of in-stock and limited-stock observations in the latest 28 days | price-gap view |
| Price gap % | median over those observations of (our list price valid on the observation date − competitor price) ÷ competitor price × 100 | price-gap view |
| List price (gap view) | our list price valid on the product's latest observation date | price-gap view |
| Price position | `ABOVE_MARKET` if gap > 3%, `BELOW_MARKET` if gap < −3%, else `IN_LINE` | price-gap view |
| Weekly average gap % | per product and week (Monday start): (our list price − median competitor price) ÷ median competitor price; averaged over the category's products | gap-trend view |
| Before / after window | before = the 21 days before the change; after = the change day and the 20 days after; only changes with both windows inside the sales data are listed | impact view |
| Units (revenue) per day | units (net revenue) of the product in the window ÷ 21 | impact view |
| Units change % | units after ÷ units before − 1, × 100 | impact view |
| Category units change % | the same for the other products of the same category (seasonality baseline) | impact view |
| Naive elasticity | units change ÷ price change (both as fractions) | impact view |
| Elasticity vs category | ((1 + units change) ÷ (1 + category units change) − 1) ÷ price change | impact view |
| Promotion days in window | days of the 42-day window inside any promotion | impact view |
| Units below reorder point | reorder point − available quantity, latest weekly snapshot | reorder view |
| Fiscal year | starts 1 July; named after the calendar year in which it ends | `dim_date` |

**Elasticity caveat.** Both elasticity columns are naive before/after ratios, not causal estimates. Each product sells a few units a day, so single orders move them; competitor moves, stock-outs, other products' price changes and promotions are not controlled for beyond the same-category baseline and the `promo_days_in_window` flag. A price change of a few percent with a noisy units change gives large ratios (in the 2025 data single rows range from −84.88 to +40.66 naive and from −99.23 to +50.56 against the category). Treat them as a screening signal; pooled or median figures are more stable (see the README).

## Field notes

- `dim_customers.customer_name` is NULL for consumer accounts by design (private individuals' names are not extracted).
- `dim_products` holds the current standard cost and list price (type 1); `dim_product_prices` holds the history (type 2) and its current row matches `dim_products`.
- `created_at` in fact tables carries the source event time (order, return, snapshot or observation), so rebuilds are deterministic.
- `fact_competitor_prices.availability_status` is one of `IN_STOCK`, `LIMITED`, `OUT_OF_STOCK`.
- `fact_sales.unit_cost` and `fact_inventory_snapshot.unit_cost` are the standard cost valid on the event date, so margins of earlier sales do not move when a cost changes.
