# Mercury Analytics

[![CI](https://github.com/s4ql4ind43m0n/mercury-data-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/s4ql4ind43m0n/mercury-data-platform/actions/workflows/ci.yml)

A pricing-intelligence data warehouse on **DuckDB**: synthetic ERP and competitor price-feed extracts flow through SQL **staging**, a **star schema** (9 dimensions, 4 facts) and five **analytics views**, checked by a **pytest data-quality suite** of 208 tests.

**Stage:** functional demonstration. `make all` generates the data, builds the warehouse and runs every check locally in under a minute; CI runs the same command on every push. All data is synthetic.

> **What is new (November 2026).** The repository previously held the schema, ADRs and scaffolding only ("architecture defined"). This update adds the data generator, the 13 staging models, the 13 warehouse loads, the 5 analytics views, the pipeline runner and report, the data-quality suite, the Makefile targets, CI and this README. The star schema in `sql/ddl/schema.sql` is unchanged from July 2026.

## Contents

- [Why this exists](#why-this-exists)
- [Quick start](#quick-start)
- [Data lineage](#data-lineage)
- [Tables](#tables)
- [Source quirks the staging layer handles](#source-quirks-the-staging-layer-handles)
- [Data-quality tests](#data-quality-tests)
- [Sample queries](#sample-queries)
- [Repository structure](#repository-structure)
- [Design decisions](#design-decisions)
- [Known limitations](#known-limitations)
- [Roadmap](#roadmap)

## Why this exists

Pricing teams need sales, returns, stock and competitor prices in one trusted model to answer questions such as: which products are priced above the market, where discounts erode margin, which categories return most, and where stock is about to run out. Mercury models a fictional electronics retailer selling 63 products across four US regions in 2025 and answers those questions with plain SQL.

## Quick start

Requirements: Python 3.12 or newer and `make`. Run everything from the repository root.

```bash
make setup        # creates .venv and installs the pinned requirements
make all          # generate data -> build the warehouse -> run the 208 tests
make report       # print the analytics views
```

`make all` writes the CSVs to `data/raw/` and the database to `data/processed/mercury.duckdb` (both git-ignored). The same seed always produces identical files; change it with `MERCURY_SEED` (see [`.env.example`](.env.example)).

| Target | What it runs |
| --- | --- |
| `make generate-data` | `python -m data_generator --out data/raw` |
| `make build` | `python -m etl.run_pipeline --skip-generate` (rebuild from existing CSVs) |
| `make pipeline` | `python -m etl.run_pipeline` (generate, then build) |
| `make test` | `python -m pytest` (builds its own copy in a temporary directory) |
| `make report` | `python -m etl.report` |
| `make clean` | removes the generated CSVs and DuckDB file |

Each SQL file can also be run on its own with the DuckDB CLI from the repository root, for example `duckdb data/processed/mercury.duckdb < sql/staging/stg_erp__regions.sql`, as long as the files it depends on ran first (the order is in [`config/constants.py`](config/constants.py)).

## Data lineage

```mermaid
flowchart LR
    subgraph RAW["Raw · data/raw (CSV)"]
        erp["ERP extracts · 11 files"]
        feed["Price feed · 2 files"]
    end

    subgraph STG["Staging · sql/staging (13 tables)"]
        sref["Reference: regions, categories, suppliers,<br/>warehouses, customers, products, promotions"]
        sord["stg_erp__orders<br/>stg_erp__order_lines · dedupe re-sent lines"]
        sret["stg_erp__returns"]
        sinv["stg_erp__inventory_snapshots"]
        scomp["stg_pricefeed__competitors"]
        scp["stg_pricefeed__competitor_prices<br/>parse prices · map availability · dedupe"]
    end

    subgraph WH["Warehouse · sql/warehouse (star schema)"]
        dims["9 dimensions<br/>dim_date, dim_products, dim_customers, …"]
        fs["fact_sales"]
        fr["fact_returns"]
        fi["fact_inventory_snapshot"]
        fc["fact_competitor_prices"]
    end

    subgraph AN["Analytics · sql/analytics (views)"]
        a1["sales_monthly_performance"]
        a2["pricing_margin_by_category"]
        a3["pricing_competitor_price_gap"]
        a4["inventory_reorder_alerts"]
        a5["promotion_effectiveness"]
    end

    qa{{"pytest · 208 data-quality tests"}}

    erp --> sref & sord & sret & sinv
    feed --> scomp & scp
    sref & scomp --> dims
    sord --> fs
    sret --> fr
    fs --> fr
    sinv --> fi
    scp --> fc
    dims --> fs & fr & fi & fc
    fs --> a1 & a2 & a5
    fr --> a1 & a2
    fc --> a3
    fi --> a4
    qa -.-> STG & WH & AN
```

The runner ([`etl/run_pipeline.py`](etl/run_pipeline.py)) deletes and rebuilds the database on every run: staging tables, then `sql/ddl/schema.sql`, then dimensions before facts, then views. DuckDB enforces the primary-key, `NOT NULL` and foreign-key constraints from the DDL during the load, so a broken join fails the build instead of producing orphan rows.

## Tables

Row counts are from `make pipeline` with the default seed (42).

**Warehouse (star schema)**

| Table | Grain | Rows | Built from |
| --- | --- | ---: | --- |
| `dim_date` | one calendar day (1 Jan 2025 to 30 Jan 2026) | 395 | every date in staging |
| `dim_categories` | category, with parent group (self-referencing key) | 11 | `stg_erp__categories` |
| `dim_suppliers` | supplier | 7 | `stg_erp__suppliers` |
| `dim_regions` | sales region | 4 | `stg_erp__regions` |
| `dim_warehouses` | fulfilment centre | 4 | `stg_erp__warehouses` |
| `dim_competitors` | competitor | 4 | `stg_pricefeed__competitors` |
| `dim_promotions` | promotion | 7 | `stg_erp__promotions` |
| `dim_customers` | customer account | 600 | `stg_erp__customers` |
| `dim_products` | product (current cost and list price) | 63 | `stg_erp__products` |
| `fact_sales` | order line | 13,653 | order lines + orders + customers + products |
| `fact_returns` | return, linked to its sale | 478 | `stg_erp__returns` + `fact_sales` |
| `fact_inventory_snapshot` | week × warehouse × product | 13,104 | `stg_erp__inventory_snapshots` |
| `fact_competitor_prices` | observation (competitor × product × region × time) | 25,334 | `stg_pricefeed__competitor_prices` |

**Analytics views**

| View | Answers | Rows |
| --- | --- | ---: |
| `sales_monthly_performance` | orders, units, revenue, discount, cost, margin and returns per month | 12 |
| `pricing_margin_by_category` | margin %, discount depth and return rate per category | 7 |
| `pricing_competitor_price_gap` | our list price vs. the competitor median over the latest four weeks | 62 |
| `inventory_reorder_alerts` | stock at or below the reorder point in the latest snapshot | 35 |
| `promotion_effectiveness` | units, revenue, discount and margin per promotion | 7 |

The 13 staging tables (`stg_erp__*`, `stg_pricefeed__*`) keep source grain with explicit types; the generated data has 8,516 orders, 34,070 units and about $24.75M of net revenue. Fiscal years are assumed to start on 1 July (set in [`sql/warehouse/dim_date.sql`](sql/warehouse/dim_date.sql)). Full field definitions are in [`docs/data_dictionary.md`](docs/data_dictionary.md).

## Source quirks the staging layer handles

The generator ([`data_generator/`](data_generator/)) injects problems that real extracts have, so the staging SQL has real work to do:

| Quirk in the raw files | Handled in | How |
| --- | --- | --- |
| Overlapping extract windows re-send about 0.6% of order lines a day later | `stg_erp__order_lines` | keep the latest `extracted_at` per `order_line_id` (`ROW_NUMBER`) |
| The price feed re-delivers about 1.2% of observations unchanged | `stg_pricefeed__competitor_prices` | `SELECT DISTINCT` on the parsed rows |
| Prices arrive as display text (`"$1,099.99"`) | `stg_pricefeed__competitor_prices` | strip `$` and `,`, cast to `DECIMAL(18,4)` |
| Availability uses free-text variants (`In Stock`, `in_stock`, `OOS`, `low stock`, …) | `stg_pricefeed__competitor_prices` | map to `IN_STOCK`, `LIMITED`, `OUT_OF_STOCK` |
| Status values in mixed case with stray spaces (`" ACTIVE"`, `"active "`) | customer and supplier staging | `UPPER(TRIM(...))` |
| Sources refer to products, customers, regions and warehouses by code, not id | staging joins | resolve codes to ids; a test fails if any code is left unresolved |
| Blank return reasons, blank promotion codes | `stg_erp__returns`, `stg_erp__order_lines` | `NULLIF(TRIM(...), '')` |
| Available stock is not sent | `stg_erp__inventory_snapshots` | `on_hand - reserved` |

Every raw file is read with `all_varchar = true`, so all typing is explicit in SQL rather than guessed by the CSV reader.

## Data-quality tests

`make test` builds the whole pipeline in a temporary directory and runs 208 pytest checks against it ([`tests/`](tests/)):

| File | Checks |
| --- | --- |
| `test_row_counts.py` | every table and view is populated; no rows lost from raw to staging or staging to warehouse; duplicates removed rather than dropped |
| `test_reconciliation.py` | quantities, values, discounts, refunds and prices sum to the same totals in raw, staging and facts |
| `test_not_null.py` | required columns in staging and facts; consumer accounts carry no name; each promotion sets exactly one discount field |
| `test_uniqueness.py` | primary keys and natural keys (SKU, order line, snapshot grain, observation grain) |
| `test_referential_integrity.py` | all 25 foreign keys have a parent row, the list matches the DDL, and no source code is left unresolved |
| `test_business_rules.py` | positive quantities and prices, discounts within line value and promotion window, returns after the sale and within quantity sold, inventory arithmetic, fiscal calendar, no gaps in `dim_date`, accepted values |
| `test_analytics.py` | views reconcile with the facts (revenue, orders, returns, discounts) and stay within plausible ranges |
| `test_generator.py` | identical output for the same seed, only reserved `.example` domains in contact and web addresses |

The suite was checked against deliberate defects: removing the order-line de-duplication fails the build, leaving `OOS` unmapped fails an accepted-values test, shifting the fiscal quarter fails the calendar rule, and halving discounts in `fact_sales` fails a reconciliation test.

## Sample queries

Output below is copied from `data/processed/mercury.duckdb` after `make pipeline` with the default seed. Amounts are in USD.

**Monthly performance**

```sql
SELECT month_name AS month, orders, units_sold, net_revenue, gross_margin_pct, units_returned
FROM sales_monthly_performance
ORDER BY month_number;
```

| month | orders | units_sold | net_revenue | gross_margin_pct | units_returned |
| --- | ---: | ---: | ---: | ---: | ---: |
| January | 684 | 2,700 | 1,925,676.80 | 34.02 | 75 |
| February | 462 | 1,861 | 1,444,589.00 | 36.43 | 40 |
| March | 631 | 2,536 | 1,705,661.32 | 35.21 | 74 |
| April | 595 | 2,252 | 1,647,448.00 | 36.40 | 71 |
| May | 680 | 2,703 | 2,048,557.00 | 35.81 | 57 |
| June | 550 | 2,353 | 1,706,372.00 | 36.18 | 63 |
| July | 598 | 2,301 | 1,756,174.00 | 36.12 | 29 |
| August | 1,032 | 4,164 | 2,852,606.36 | 32.80 | 91 |
| September | 556 | 2,239 | 1,684,451.00 | 36.06 | 89 |
| October | 651 | 2,684 | 1,998,851.00 | 35.97 | 54 |
| November | 886 | 3,497 | 2,524,859.26 | 34.83 | 98 |
| December | 1,191 | 4,780 | 3,455,269.20 | 35.03 | 104 |

August (back-to-school promotion) and December carry the most orders; margin dips in the months with the deepest discounts. Returns are counted against the month of the original sale.

**Margin and returns by category**

```sql
SELECT category_group, category, units_sold, net_revenue, gross_margin_pct, discount_pct, return_rate_pct
FROM pricing_margin_by_category;
```

| category_group | category | units_sold | net_revenue | gross_margin_pct | discount_pct | return_rate_pct |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Computing | Laptop | 9,644 | 13,995,717.06 | 34.69 | 1.34 | 2.77 |
| Mobile | Smartphone | 4,159 | 4,130,032.26 | 35.80 | 1.34 | 2.50 |
| Computing | Monitor | 4,610 | 2,620,419.03 | 33.46 | 1.52 | 1.76 |
| Computing | Tablet | 3,737 | 2,054,770.76 | 35.26 | 1.55 | 2.11 |
| Audio | Headphones | 4,439 | 1,256,823.02 | 39.92 | 1.98 | 4.19 |
| Accessories | Keyboard | 3,659 | 396,478.99 | 40.99 | 2.17 | 1.56 |
| Accessories | Mouse | 3,822 | 296,273.82 | 40.21 | 1.77 | 1.86 |

**Where we sit against the market**

```sql
SELECT price_position, COUNT(*) AS products, ROUND(AVG(price_gap_pct), 2) AS avg_gap_pct,
       MIN(price_gap_pct) AS min_gap_pct, MAX(price_gap_pct) AS max_gap_pct
FROM pricing_competitor_price_gap
GROUP BY price_position
ORDER BY products DESC;
```

| price_position | products | avg_gap_pct | min_gap_pct | max_gap_pct |
| --- | ---: | ---: | ---: | ---: |
| IN_LINE | 32 | 1.13 | -2.74 | 2.92 |
| ABOVE_MARKET | 29 | 4.74 | 3.10 | 7.53 |
| BELOW_MARKET | 1 | -3.62 | -3.62 | -3.62 |

```sql
SELECT sku, product_name, list_price, median_competitor_price, competitors, price_gap_pct
FROM pricing_competitor_price_gap
ORDER BY price_gap_pct DESC
LIMIT 5;
```

| sku | product_name | list_price | median_competitor_price | competitors | price_gap_pct |
| --- | --- | ---: | ---: | ---: | ---: |
| SAM-LAP-00012 | Galaxy Book4 Ultra | 2,399.00 | 2,230.99 | 3 | 7.53 |
| HP-LAP-00031 | Spectre x360 14 | 1,399.00 | 1,304.99 | 4 | 7.20 |
| DEL-HEA-00030 | Premier Wireless ANC Headset | 219.00 | 205.99 | 4 | 6.32 |
| LEN-MON-00046 | ThinkVision P27h | 389.00 | 366.49 | 3 | 6.14 |
| SAM-MON-00017 | ViewFinity S8 27 | 549.00 | 517.99 | 3 | 5.99 |

These five are the first candidates for a pricing review.

**Promotion effectiveness**

```sql
SELECT promotion_code, promotion_type, start_date, end_date, units_sold, net_revenue,
       effective_discount_pct, gross_margin_pct
FROM promotion_effectiveness;
```

| promotion_code | promotion_type | start_date | end_date | units_sold | net_revenue | effective_discount_pct | gross_margin_pct |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| NEWYEAR25 | PERCENT_OFF | 2025-01-02 | 2025-01-12 | 868 | 569,683.80 | 10.00 | 28.95 |
| SPRING25 | PERCENT_OFF | 2025-03-17 | 2025-03-23 | 594 | 368,893.32 | 8.00 | 31.49 |
| ACC15 | AMOUNT_OFF | 2025-05-05 | 2025-05-18 | 330 | 42,020.00 | 10.54 | 35.25 |
| SCHOOL25 | PERCENT_OFF | 2025-08-01 | 2025-08-31 | 2,918 | 1,955,652.36 | 7.00 | 31.24 |
| BFRIDAY25 | PERCENT_OFF | 2025-11-28 | 2025-11-30 | 377 | 240,869.26 | 18.00 | 22.11 |
| CYBER25 | PERCENT_OFF | 2025-12-01 | 2025-12-01 | 123 | 106,651.20 | 15.00 | 23.48 |
| HOLIDAY25 | AMOUNT_OFF | 2025-12-10 | 2025-12-24 | 1,581 | 1,325,604.00 | 2.90 | 33.98 |

A fixed $25 off (HOLIDAY25) cost far less margin on high-priced items than the 15 to 18% events.

**Stock to replenish**

```sql
SELECT warehouse_code, COUNT(*) AS products_at_or_below_reorder_point,
       SUM(units_below_reorder_point) AS units_short, SUM(cost_to_reach_reorder_point) AS cost_to_reorder
FROM inventory_reorder_alerts
GROUP BY warehouse_code
ORDER BY units_short DESC;
```

| warehouse_code | products_at_or_below_reorder_point | units_short | cost_to_reorder |
| --- | ---: | ---: | ---: |
| WH-DFW | 11 | 119 | 47,867.00 |
| WH-RNO | 7 | 96 | 47,620.00 |
| WH-KCY | 8 | 73 | 24,780.00 |
| WH-EWR | 9 | 50 | 18,310.00 |

## Repository structure

```text
data_generator/     synthetic source extracts (catalog, reference data, transactions)
sql/
  ddl/schema.sql    star schema: 9 dimensions, 4 facts, PK/FK constraints
  staging/          13 source-aligned models (stg_<source>__<entity>.sql)
  warehouse/        13 loads, one per dimension or fact
  analytics/        5 decision-ready views
etl/
  run_pipeline.py   generate -> staging -> schema -> warehouse -> analytics
  report.py         prints the analytics views (text or Markdown)
config/             settings from environment variables, model order, logging
tests/              pytest data-quality suite (208 tests)
docs/               architecture, ADRs, data dictionary, business problem
data/raw/           generated CSVs (git-ignored)
data/processed/     generated DuckDB file (git-ignored)
```

## Design decisions

- **SQL for transformations, Python for orchestration.** Every transform is a `.sql` file that runs on its own; Python only generates data, runs files in order and checks results ([ADR-004](docs/adr/ADR-004-full-refresh-sql-pipeline.md)).
- **Full refresh.** The database is rebuilt from scratch on each run. At this volume (53,664 warehouse rows, built in about 2 seconds) it is simpler and safer than incremental loads, and every run is reproducible.
- **Constraints enforced on load, then tested independently.** DuckDB rejects duplicate keys and orphan foreign keys during the load; the pytest suite re-checks them with plain SQL and adds checks constraints cannot express (reconciliation, business rules).
- **Explicit typing in staging.** Raw files are read as text and cast in SQL, so a format change fails loudly instead of silently changing a column type.
- **Codes in, ids out.** Sources use business codes (SKU, customer code, region code); staging resolves them to the ids the warehouse uses.
- **Privacy by design.** Names of consumer customers are never extracted; only organisation accounts have a name. All contact and web addresses use the reserved `.example` domain.
- **One currency.** All four regions are in the United States, so amounts are USD and no FX conversion is needed.
- **Portable SQL where possible.** Standard SQL is used except for DuckDB's `read_csv`, `generate_series` and a few date functions.

## Known limitations

- **Synthetic data only.** Volumes, seasonality, prices, costs and competitor behaviour are invented. Product names are real public products used for realism; their costs, prices and demand are illustrative, not real figures.
- **No incremental loading or history.** Products are type 1 (current price only); there is no slowly changing dimension and no price-change history.
- **Single machine.** DuckDB on a local file; the MotherDuck variables in `.env.example` are reserved and not used yet.
- **No orchestration or scheduling.** The runner is a CLI that an orchestrator could call; there is no Airflow DAG.
- **No dashboard yet.** Results are SQL views and the `make report` output.

## Roadmap

- [x] Star schema DDL, ADRs and project scaffolding (July 2026)
- [x] Synthetic data generator, staging and warehouse transforms, analytics views (November 2026)
- [x] Data-quality suite and CI (November 2026)
- [ ] Price history: type 2 product dimension and list-price change events
- [ ] Incremental loads for the fact tables
- [ ] dbt project with the same models and tests
- [ ] MotherDuck target driven by `MOTHERDUCK_TOKEN`
- [ ] Dashboard on the analytics views

## License

MIT, see [LICENSE](LICENSE).
