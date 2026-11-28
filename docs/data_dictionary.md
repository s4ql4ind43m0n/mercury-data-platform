# Data Dictionary

All data is synthetic (see `data_generator/`). Amounts are USD. Row counts are for the default seed (42).

## Dataset inventory

| Dataset | Layer | Grain | Source | Rows |
| --- | --- | --- | --- | ---: |
| `data/raw/erp__*.csv` (11 files) | Raw | as extracted | synthetic ERP | – |
| `data/raw/pricefeed__*.csv` (2 files) | Raw | as delivered | synthetic price feed | – |
| `stg_erp__regions` | Staging | region | `erp__regions.csv` | 4 |
| `stg_erp__categories` | Staging | category | `erp__categories.csv` | 11 |
| `stg_erp__suppliers` | Staging | supplier | `erp__suppliers.csv` | 7 |
| `stg_erp__warehouses` | Staging | warehouse | `erp__warehouses.csv` | 4 |
| `stg_erp__customers` | Staging | customer | `erp__customers.csv` | 600 |
| `stg_erp__products` | Staging | product | `erp__products.csv` | 63 |
| `stg_erp__promotions` | Staging | promotion | `erp__promotions.csv` | 7 |
| `stg_erp__orders` | Staging | order | `erp__orders.csv` | 8,516 |
| `stg_erp__order_lines` | Staging | order line (latest extract) | `erp__order_lines.csv` | 13,653 |
| `stg_erp__returns` | Staging | return | `erp__returns.csv` | 478 |
| `stg_erp__inventory_snapshots` | Staging | week × warehouse × product | `erp__inventory_snapshots.csv` | 13,104 |
| `stg_pricefeed__competitors` | Staging | competitor | `pricefeed__competitors.csv` | 4 |
| `stg_pricefeed__competitor_prices` | Staging | distinct observation | `pricefeed__competitor_prices.csv` | 25,334 |
| `dim_*` (9 tables) | Warehouse | one row per member | staging | see README |
| `fact_sales` | Warehouse | order line | staging | 13,653 |
| `fact_returns` | Warehouse | return | staging + `fact_sales` | 478 |
| `fact_inventory_snapshot` | Warehouse | week × warehouse × product | staging | 13,104 |
| `fact_competitor_prices` | Warehouse | observation | staging | 25,334 |
| `sales_monthly_performance` | Analytics (view) | month | facts | 12 |
| `pricing_margin_by_category` | Analytics (view) | leaf category | facts | 7 |
| `pricing_competitor_price_gap` | Analytics (view) | product carried by a competitor | facts | 62 |
| `inventory_reorder_alerts` | Analytics (view) | product × warehouse below reorder point | facts | 35 |
| `promotion_effectiveness` | Analytics (view) | promotion | facts | 7 |

Column types and constraints for the warehouse are in `sql/ddl/schema.sql`; each table carries a `COMMENT`.

## Metric definitions

| Metric | Definition | Used in |
| --- | --- | --- |
| Gross revenue | `SUM(quantity_sold * unit_price)` | sales, category, promotion views |
| Discounts | `SUM(discount_amount)` (line-level, already multiplied by quantity) | sales, category, promotion views |
| Net revenue | gross revenue − discounts | all sales views |
| Cost of goods | `SUM(quantity_sold * unit_cost)`; `unit_cost` = product standard cost | sales, category views |
| Gross margin % | (net revenue − cost of goods) ÷ net revenue × 100 | sales, category, promotion views |
| Discount % | discounts ÷ gross revenue × 100 | category, promotion views |
| Return rate % | units returned ÷ units sold × 100 | category view |
| Units returned (monthly) | returned units attributed to the month of the original sale | sales view |
| Median competitor price | median of in-stock and limited-stock observations in the latest 28 days | price-gap view |
| Price gap % | (our list price − median competitor price) ÷ median competitor price × 100 | price-gap view |
| Price position | `ABOVE_MARKET` if gap > 3%, `BELOW_MARKET` if gap < −3%, else `IN_LINE` | price-gap view |
| Units below reorder point | reorder point − available quantity, latest weekly snapshot | reorder view |
| Fiscal year | starts 1 July; named after the calendar year in which it ends | `dim_date` |

## Field notes

- `dim_customers.customer_name` is NULL for consumer accounts by design (private individuals' names are not extracted).
- `dim_products` holds the current standard cost and list price (type 1); there is no price history yet.
- `created_at` in fact tables carries the source event time (order, return, snapshot or observation), so rebuilds are deterministic.
- `fact_competitor_prices.availability_status` is one of `IN_STOCK`, `LIMITED`, `OUT_OF_STOCK`.
