# Mercury Analytics

[![CI](https://github.com/s4ql4ind43m0n/mercury-data-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/s4ql4ind43m0n/mercury-data-platform/actions/workflows/ci.yml)
[![Dashboard](https://img.shields.io/badge/dashboard-GitHub%20Pages-2a78d6)](https://s4ql4ind43m0n.github.io/mercury-data-platform/)

A pricing-intelligence data warehouse on **DuckDB**: synthetic ERP and competitor price-feed extracts flow through SQL **staging**, a **star schema** with a **type 2 price history**, and eight **analytics views**, loaded either as a **full refresh** or **incrementally** from monthly batches, checked by a **pytest data-quality suite** of 307 tests and published as a **static dashboard** by CI/CD.

**Stage:** functional demonstration. `make all` generates the data, builds the warehouse and runs every check locally in under a minute; CI runs the same command on every push and pull request, then loads the January 2026 batch incrementally and builds the dashboard. All data is synthetic.

**Dashboard:** <https://s4ql4ind43m0n.github.io/mercury-data-platform/> (deployed from `main` by the `deploy` job; GitHub Pages must be enabled by the repository owner with **Source: GitHub Actions**, see [Dashboard](#dashboard)).

> **What is new (November 2026).** Version 0.3.0 adds list-price history and price-change analytics, an incremental load path and a published dashboard:
> - the generator emits list-price change events (`erp__price_changes.csv`, 32 changes on 25 products in 2025, 4 more in January 2026) and prices every order line at the price valid on its order date;
> - `dim_product_prices`, a slowly changing dimension type 2, with `fact_sales.price_version_key` ([ADR-005](docs/adr/ADR-005-scd2-price-history.md));
> - three new views: `pricing_price_change_impact`, `pricing_competitor_gap_trend`, `pricing_realized_vs_list`; the competitor gap view now uses the price valid on each observation date;
> - `make incremental` loads the January 2026 batch with a watermark table (`etl_load_state`) and idempotent merges; tests prove initial load + batch equals one full refresh ([ADR-006](docs/adr/ADR-006-incremental-loading.md));
> - `make dashboard` generates a static site (overview, pricing, inventory, data quality) that CI deploys to GitHub Pages;
> - the suite grew from 208 to 307 tests.
>
> Because prices now change during the year, the 2025 figures below differ from version 0.2.0.

## Contents

- [Why this exists](#why-this-exists)
- [Quick start](#quick-start)
- [Data lineage](#data-lineage)
- [Tables](#tables)
- [Price history (SCD type 2)](#price-history-scd-type-2)
- [Incremental loading](#incremental-loading)
- [Source quirks the staging layer handles](#source-quirks-the-staging-layer-handles)
- [Data-quality tests](#data-quality-tests)
- [Dashboard](#dashboard)
- [Sample queries](#sample-queries)
- [Repository structure](#repository-structure)
- [Design decisions](#design-decisions)
- [Known limitations](#known-limitations)
- [Roadmap](#roadmap)

## Why this exists

Pricing teams need sales, returns, stock, competitor prices and their own price history in one trusted model to answer questions such as: which products are priced above the market, what happened to demand after a price change, where discounts erode margin, which categories return most, and where stock is about to run out. Mercury models a fictional electronics retailer selling 63 products across four US regions from January 2025 to January 2026 and answers those questions with plain SQL.

The data is generated rather than downloaded: public retail datasets (for example on Kaggle) need an account and come with their own licences, and none has a matching ERP, price feed and price-change log, so a deterministic generator keeps the project reproducible from a clean clone.

## Quick start

Requirements: Python 3.12 or newer and `make`. Run everything from the repository root.

```bash
make setup        # creates .venv and installs the pinned requirements
make all          # generate the 2025 extract -> full refresh -> run the 307 tests
make incremental  # write the January 2026 batch and load it into the same database
make dashboard    # generate the static dashboard in site/ (open site/index.html)
make report       # print the analytics views
```

`make all` writes the CSVs to `data/raw/` and the database to `data/processed/mercury.duckdb`; `make incremental` adds `data/raw/batches/2026-01/`; `make dashboard` writes `site/` (all git-ignored). The same seed always produces identical files; change it with `MERCURY_SEED` (see [`.env.example`](.env.example)).

| Target | What it runs |
| --- | --- |
| `make generate-data` | `python -m data_generator --out data/raw` (initial extract, 2025) |
| `make build` | `python -m etl.run_pipeline --skip-generate` (full refresh from existing CSVs) |
| `make pipeline` | `python -m etl.run_pipeline` (generate, then full refresh) |
| `make incremental` | `python -m etl.run_pipeline --mode incremental` (write and load new batches) |
| `make test` | `python -m pytest --junitxml=reports/pytest-junit.xml` (builds its own copies in a temporary directory) |
| `make dashboard` | `python -m etl.dashboard` (reads the database, writes `site/`) |
| `make report` | `python -m etl.report` |
| `make clean` | removes the generated CSVs, batches, DuckDB file, `site/` and `reports/` |

Each SQL file can also be run on its own with the DuckDB CLI from the repository root, for example `duckdb data/processed/mercury.duckdb < sql/staging/stg_erp__regions.sql`, as long as the files it depends on ran first (the order is in [`config/constants.py`](config/constants.py)). Staging files read `COALESCE(getvariable('mercury_raw_dir'), 'data/raw') || '/<file>.csv'`, so they default to `data/raw` and the runner can point them at a batch folder.

## Data lineage

```mermaid
flowchart LR
    subgraph RAW["Raw · data/raw (CSV)"]
        erp["ERP extracts · 12 files<br/>incl. erp__price_changes"]
        feed["Price feed · 2 files"]
        batch["Batch data/raw/batches/2026-01<br/>7 files · overlaps 1 day"]
    end

    subgraph STG["Staging · sql/staging (14 tables)"]
        sref["Reference: regions, categories, suppliers,<br/>warehouses, customers, products, promotions"]
        spc["stg_erp__price_changes<br/>dedupe · drop no-ops"]
        sord["stg_erp__orders<br/>stg_erp__order_lines · dedupe re-sent lines"]
        sret["stg_erp__returns"]
        sinv["stg_erp__inventory_snapshots"]
        scomp["stg_pricefeed__competitors"]
        scp["stg_pricefeed__competitor_prices<br/>parse prices · map availability · dedupe"]
    end

    subgraph INC["Incremental · --mode incremental"]
        incoming["schema incoming<br/>same staging SQL on the batch"]
        merge["sql/incremental<br/>MERGE · SCD2 close + append ·<br/>INSERT WHERE NOT EXISTS"]
        state[("etl_load_state<br/>batch watermark")]
    end

    subgraph WH["Warehouse · sql/warehouse (star schema)"]
        dims["9 dimensions<br/>dim_products (type 1), dim_date, …"]
        dpp["dim_product_prices<br/>SCD type 2"]
        fs["fact_sales<br/>price_version_key"]
        fr["fact_returns"]
        fi["fact_inventory_snapshot"]
        fc["fact_competitor_prices"]
    end

    subgraph AN["Analytics · sql/analytics (8 views)"]
        a1["sales_monthly_performance<br/>pricing_margin_by_category<br/>promotion_effectiveness"]
        a2["pricing_price_change_impact<br/>pricing_realized_vs_list"]
        a3["pricing_competitor_price_gap<br/>pricing_competitor_gap_trend"]
        a4["inventory_reorder_alerts"]
    end

    site["Dashboard · site/<br/>GitHub Pages"]
    qa{{"pytest · 307 tests"}}

    erp --> sref & spc & sord & sret & sinv
    feed --> scomp & scp
    sref & scomp --> dims
    sref & spc --> dpp
    sord --> fs
    sret --> fr
    fs --> fr
    sinv --> fi
    scp --> fc
    dims --> fs & fr & fi & fc
    dpp --> fs & fi
    batch --> incoming --> merge
    merge --> dims & dpp & fs & fr & fi & fc
    merge --> state
    fs --> a1 & a2
    fr --> a1
    dpp --> a2 & a3
    fc --> a3
    fi --> a4
    AN --> site
    qa -.-> STG & WH & AN & INC
```

**Full refresh** ([`etl/run_pipeline.py`](etl/run_pipeline.py)) deletes and rebuilds the database: staging tables, then `sql/ddl/schema.sql`, then dimensions before facts (`dim_product_prices` after `dim_products`), then views, then one `etl_load_state` row per warehouse table. DuckDB enforces the primary-key, `UNIQUE`, `CHECK`, `NOT NULL` and foreign-key constraints from the DDL during the load, so a broken join fails the build instead of producing orphan rows.

**Incremental** (`--mode incremental`) leaves the database in place and loads each batch folder above the watermark in one transaction: the same staging SQL builds the batch tables in an `incoming` schema, then [`sql/incremental/`](sql/incremental/) merges them into the warehouse. See [Incremental loading](#incremental-loading).

## Tables

Row counts are from `make pipeline` (full refresh of the 2025 extract) and after `make incremental` (January 2026 batch loaded), default seed 42.

**Warehouse (star schema)**

| Table | Grain | Rows (2025) | Rows (+ Jan 2026) | Built from |
| --- | --- | ---: | ---: | --- |
| `dim_date` | one calendar day | 365 | 396 | every date in staging |
| `dim_categories` | category, with parent group (self-referencing key) | 11 | 11 | `stg_erp__categories` |
| `dim_suppliers` | supplier | 7 | 7 | `stg_erp__suppliers` |
| `dim_regions` | sales region | 4 | 4 | `stg_erp__regions` |
| `dim_warehouses` | fulfilment centre | 4 | 4 | `stg_erp__warehouses` |
| `dim_competitors` | competitor | 4 | 4 | `stg_pricefeed__competitors` |
| `dim_promotions` | promotion | 7 | 7 | `stg_erp__promotions` |
| `dim_customers` | customer account | 600 | 600 | `stg_erp__customers` |
| `dim_products` | product, current cost and list price (type 1) | 63 | 63 | `stg_erp__products` |
| `dim_product_prices` | product × price version (type 2) | 95 | 99 | `stg_erp__products` + `stg_erp__price_changes` |
| `fact_sales` | order line | 13,474 | 14,455 | order lines + orders + customers + price versions |
| `fact_returns` | return, linked to its sale | 427 | 472 | `stg_erp__returns` + `fact_sales` |
| `fact_inventory_snapshot` | week × warehouse × product | 13,104 | 14,112 | `stg_erp__inventory_snapshots` + price versions |
| `fact_competitor_prices` | observation (competitor × product × region × time) | 26,288 | 28,272 | `stg_pricefeed__competitor_prices` |
| `etl_load_state` | load (batch) × warehouse table | 14 | 21 | the runner |

**Analytics views**

| View | Answers | Rows (2025) | Rows (+ Jan 2026) |
| --- | --- | ---: | ---: |
| `sales_monthly_performance` | orders, units, revenue, discount, cost, margin and returns per month | 12 | 13 |
| `pricing_margin_by_category` | margin %, discount depth and return rate per category | 7 | 7 |
| `pricing_competitor_price_gap` | our list price vs. the competitor median over the latest four weeks | 63 | 63 |
| `inventory_reorder_alerts` | stock at or below the reorder point in the latest snapshot | 30 | 31 |
| `promotion_effectiveness` | units, revenue, discount and margin per promotion | 7 | 7 |
| `pricing_price_change_impact` | units and revenue per day 21 days before vs. after each list-price change, naive elasticity | 32 | 32 |
| `pricing_competitor_gap_trend` | weekly our-price vs. competitor-median gap per category | 371 | 399 |
| `pricing_realized_vs_list` | list value vs. net revenue (price realisation) per month and category | 84 | 91 |

The 14 staging tables (`stg_erp__*`, `stg_pricefeed__*`) keep source grain with explicit types. The 2025 extract has 8,478 orders, 34,373 units and $24.02M of net revenue; with January 2026 it is 9,082 orders, 36,921 units and $26.00M. Returns are delivered with the extract that covers their return date, so 45 returns of December and January sales arrive with the January batch. Fiscal years are assumed to start on 1 July (set in [`sql/warehouse/dim_date.sql`](sql/warehouse/dim_date.sql)). Full field definitions are in [`docs/data_dictionary.md`](docs/data_dictionary.md).

## Price history (SCD type 2)

The generator plans list-price changes the way a pricing team might react to the competitor feed ([`data_generator/pricing.py`](data_generator/pricing.py)): the 14 products furthest above the market median get cuts towards it (`COMPETITOR_MATCH`, some followed by a second cut or a partial reversal, `MARGIN_RECOVERY`), under-market products are raised (`MARKET_ALIGNMENT`), five supplier cost increases are passed on (`SUPPLIER_COST`, cost and price change together), and four products get a clearance cut in January 2026 (`CLEARANCE`). Changes are scheduled in windows that keep 21 days on either side free of promotions. Every order line is priced at the list price valid on its order date, and demand shifts with price (constant elasticity per category, synthetic).

`dim_product_prices` holds one row per product and version: `price_version_key`, `version_number`, `list_price`, `standard_cost`, `valid_from`, `valid_to` (inclusive, `9999-12-31` when open), `is_current`, `change_reason`, `price_change_id`. `dim_products` stays type 1 (current values) and a test keeps the two consistent. `fact_sales.price_version_key` and `unit_cost`, and `fact_inventory_snapshot.unit_cost`, come from the version valid on the event date. Why type 2 next to type 1, and why `price_version_key` is checked by tests rather than a declared foreign key, is in [ADR-005](docs/adr/ADR-005-scd2-price-history.md).

## Incremental loading

```bash
make pipeline      # full refresh of the 2025 extract; etl_load_state records batch 2025-12
make incremental   # writes data/raw/batches/2026-01 and loads it
make incremental   # again: "batch 2026-01 skipped: at or below the watermark"
python -m etl.run_pipeline --mode incremental --skip-generate --force   # re-applies it: inserts 0 rows
```

Measured on the default seed, the January batch file has 1,029 order-line rows, 1,022 after de-duplication, of which 41 belong to 31 December orders already loaded, so 981 are inserted into `fact_sales`; of 2,480 staged competitor observations, 496 are the 31 December overlap and 1,984 are inserted; it adds 45 returns (some for December sales), 1,008 inventory rows and 31 calendar days, overwrites 4 products in `dim_products`, and closes 4 price versions and appends 4 in `dim_product_prices`. The run takes about 2 seconds.

How it stays correct ([ADR-006](docs/adr/ADR-006-incremental-loading.md)):

- **Watermark.** Batches at or below the latest `batch_id` in `etl_load_state` are skipped; a full refresh records the month of its latest order.
- **Idempotent merges.** Facts are appended with `INSERT ... WHERE NOT EXISTS` on their natural keys; surrogate keys continue from the maximum in the order a full rebuild uses. `dim_products` is a `MERGE`; `dim_product_prices` closes the current version and appends new ones, and stops on a back-dated change.
- **Atomic.** One transaction per batch; a failure leaves the warehouse and `etl_load_state` unchanged (tested).
- **Equivalent.** Tests compare initial load + batch with a single full refresh over a cumulative extract: all 14 warehouse tables and 8 views are identical row for row.

## Source quirks the staging layer handles

The generator ([`data_generator/`](data_generator/)) injects problems that real extracts have, so the staging SQL has real work to do:

| Quirk in the raw files | Handled in | How |
| --- | --- | --- |
| Overlapping extract windows re-send about 0.6% of order lines a day later | `stg_erp__order_lines` | keep the latest `extracted_at` per `order_line_id` (`ROW_NUMBER`) |
| The price feed re-delivers about 1.2% of observations unchanged | `stg_pricefeed__competitor_prices` | `SELECT DISTINCT` on the parsed rows |
| Prices arrive as display text (`"$1,099.99"`) | `stg_pricefeed__competitor_prices` | strip `$` and `,`, cast to `DECIMAL(18,4)` |
| Availability uses free-text variants (`In Stock`, `in_stock`, `OOS`, `low stock`, …) | `stg_pricefeed__competitor_prices` | map to `IN_STOCK`, `LIMITED`, `OUT_OF_STOCK` |
| Price-change records re-sent a day later | `stg_erp__price_changes` | keep the latest `extracted_at` per `price_change_id` |
| "No-op" price re-saves (`PRICE_REVIEW`, nothing changed) | `stg_erp__price_changes` | dropped, so every history version is a real change |
| Change reasons in mixed case with spaces (`"competitor match "`) | `stg_erp__price_changes` | `REPLACE(UPPER(TRIM(...)), ' ', '_')` |
| A batch re-sends the last day of the previous delivery | `sql/incremental/*` | anti-join on natural keys (`WHERE NOT EXISTS`) |
| Status values in mixed case with stray spaces (`" ACTIVE"`, `"active "`) | customer and supplier staging | `UPPER(TRIM(...))` |
| Sources refer to products, customers, regions and warehouses by code, not id | staging joins | resolve codes to ids; a test fails if any code is left unresolved |
| Blank return reasons, blank promotion codes | `stg_erp__returns`, `stg_erp__order_lines` | `NULLIF(TRIM(...), '')` |
| Available stock is not sent | `stg_erp__inventory_snapshots` | `on_hand - reserved` |

Every raw file is read with `all_varchar = true`, so all typing is explicit in SQL rather than guessed by the CSV reader.

## Data-quality tests

`make test` builds three warehouses in a temporary directory (full refresh of 2025, the same plus the January batch loaded incrementally, and one full refresh over a cumulative extract) and runs 307 pytest checks against them ([`tests/`](tests/)):

| File | Tests | Checks |
| --- | ---: | --- |
| `test_row_counts.py` | 65 | every table and view is populated; no rows lost from raw to staging or staging to warehouse; duplicates and no-op changes removed rather than dropped; the full load is recorded in `etl_load_state` |
| `test_reconciliation.py` | 8 | quantities, values, discounts, refunds, prices and price changes sum to the same totals in raw, staging and facts; fact costs are the cost valid on the event date |
| `test_not_null.py` | 57 | required columns in staging and facts; consumer accounts carry no name; each promotion sets exactly one discount field |
| `test_uniqueness.py` | 33 | primary and natural keys (SKU, order line, snapshot and observation grain, price version, load state) |
| `test_referential_integrity.py` | 29 | all 26 declared foreign keys and the undeclared `price_version_key` have a parent row; the list matches the DDL; no source code is left unresolved |
| `test_business_rules.py` | 23 | ranges, discounts within line value and promotion window, returns after the sale, inventory arithmetic, fiscal calendar, accepted values |
| `test_price_history.py` | 32 | 14 SCD2 rules on both the full and the incremental build (one current row per product, no overlaps, contiguous windows, sequential versions, no no-op versions, current version = `dim_products`, fact price and version valid on the order date), change chain, accepted reasons |
| `test_incremental.py` | 30 | initial + batch equals a full refresh for every table and view; batch rows added; overlap skipped; late returns; state rows; re-run skipped; forced re-run inserts nothing; a back-dated change rolls the batch back |
| `test_analytics.py` | 15 | views reconcile with the facts; the gap view uses the price valid on the observation date; impact windows reconcile with `fact_sales` |
| `test_dashboard.py` | 6 | publish-time checks pass; pages are linked, self-contained and show warehouse numbers |
| `test_generator.py` | 9 | determinism, `.example` domains, initial extract + batch cover the cumulative extract, the overlap, order lines priced from the price book, price-change quirks present |

The suite was checked against deliberate defects in throwaway copies of the repository: making SCD2 windows overlap by one day (`valid_to` = next `valid_from`) fails 29 tests (including "no overlapping validity windows" and "windows are contiguous") and the dashboard's publish-time checks; pricing facts from the current version instead of the version valid on the order date fails 8; keeping no-op price changes fails 6; skipping the close of the current version in the incremental SCD2 merge fails 20 (equivalence and SCD2 rules); and removing the `NOT EXISTS` guard from the incremental `fact_sales` load makes the incremental build fail to load (52 errors). Earlier checks from 0.2.0 (order-line de-duplication, `OOS` mapping, fiscal quarter, halved discounts) still apply.

## Dashboard

`make dashboard` runs [`etl/dashboard.py`](etl/dashboard.py), which queries the warehouse and writes four static pages to `site/`. Charts are inline SVG generated in Python, so there is no JavaScript, no CDN and no extra dependency; pages follow the light or dark system setting and reflow on small screens. Every chart has a "Show data" table view.

- **Overview:** net revenue, gross margin, units, price realisation; monthly revenue and margin; category table.
- **Pricing:** price-change counts and pooled response, the price-change impact table with its caveat, list-price history steps against weekly competitor medians, weekly gap trend per category, products above market.
- **Inventory:** reorder alerts by warehouse and in full.
- **Data quality:** 16 checks re-run on the published database ([`etl/checks.py`](etl/checks.py); the build fails if one fails), the pytest result from the JUnit report, and the `etl_load_state` history.

| Overview | Pricing | Data quality |
| --- | --- | --- |
| ![Overview page](docs/screenshots/dashboard-overview.png) | ![Pricing page](docs/screenshots/dashboard-pricing.png) | ![Data quality page](docs/screenshots/dashboard-quality.png) |

Screenshots: headless Chrome at 1280×900 of the site built after `make all` and `make incremental` (the pricing capture omits the long impact table).

**Deployment.** The CI workflow ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) builds the pipeline, the incremental load and the dashboard on every push and pull request and uploads `mercury.duckdb`, `site/` and the JUnit report as the `mercury-warehouse-and-dashboard` artifact. On pushes to `main` it uploads `site/` with `actions/upload-pages-artifact` and the `deploy` job publishes it with `actions/configure-pages` and `actions/deploy-pages` to the `github-pages` environment; only that job has `pages: write` and `id-token: write`. All actions are pinned to full commit SHAs. **The repository owner must enable GitHub Pages once: Settings → Pages → Build and deployment → Source: "GitHub Actions".** Until then the `deploy` job fails and <https://s4ql4ind43m0n.github.io/mercury-data-platform/> is not served.

## Sample queries

Output below is copied from `data/processed/mercury.duckdb` with the default seed: after `make pipeline` (2025) unless marked "after `make incremental`". Amounts are in USD.

**Monthly performance**

```sql
SELECT month_name AS month, orders, units_sold, net_revenue, gross_margin_pct, units_returned
FROM sales_monthly_performance
ORDER BY year_number, month_number;
```

| month | orders | units_sold | net_revenue | gross_margin_pct | units_returned |
| --- | ---: | ---: | ---: | ---: | ---: |
| January | 673 | 2,618 | 1,849,138.50 | 34.48 | 56 |
| February | 484 | 1,861 | 1,377,051.89 | 35.75 | 26 |
| March | 607 | 2,345 | 1,675,727.43 | 34.53 | 65 |
| April | 536 | 2,256 | 1,621,992.83 | 35.89 | 64 |
| May | 653 | 2,840 | 2,104,905.97 | 35.52 | 65 |
| June | 626 | 2,405 | 1,677,189.66 | 35.84 | 67 |
| July | 600 | 2,445 | 1,765,498.99 | 35.60 | 65 |
| August | 1,094 | 4,669 | 2,990,541.63 | 32.61 | 114 |
| September | 572 | 2,225 | 1,547,115.53 | 35.60 | 30 |
| October | 618 | 2,427 | 1,704,263.14 | 35.90 | 54 |
| November | 901 | 3,613 | 2,554,243.35 | 34.38 | 93 |
| December | 1,114 | 4,669 | 3,154,777.83 | 34.82 | 54 |

August (back-to-school promotion) and December carry the most orders; margin is lowest in August, the longest percentage-off promotion. Returns are counted against the month of the original sale; December's are incomplete until the January batch arrives (117 after `make incremental`).

**Price history of one product** (after `make incremental`)

```sql
SELECT p.sku, v.version_number, v.list_price, v.standard_cost, v.valid_from, v.valid_to, v.is_current, v.change_reason
FROM dim_product_prices v JOIN dim_products p USING (product_id)
WHERE p.sku = 'HP-KEY-00038'
ORDER BY v.version_number;
```

| sku | version_number | list_price | standard_cost | valid_from | valid_to | is_current | change_reason |
| --- | ---: | ---: | ---: | --- | --- | --- | --- |
| HP-KEY-00038 | 1 | 119.00 | 65.00 | 2024-06-01 | 2025-02-05 | False | INITIAL |
| HP-KEY-00038 | 2 | 111.99 | 65.00 | 2025-02-06 | 2025-06-08 | False | COMPETITOR_MATCH |
| HP-KEY-00038 | 3 | 107.99 | 65.00 | 2025-06-09 | 2025-10-23 | False | COMPETITOR_MATCH |
| HP-KEY-00038 | 4 | 102.99 | 65.00 | 2025-10-24 | 2026-01-16 | False | COMPETITOR_MATCH |
| HP-KEY-00038 | 5 | 96.99 | 65.00 | 2026-01-17 | 9999-12-31 | True | CLEARANCE |

Before the January batch, version 4 was current with `valid_to = 9999-12-31`; the incremental load closed it on 16 January and appended version 5.

**Price on a given date**

```sql
SELECT p.sku, p.product_name, v.list_price AS list_price_on_2025_07_01
FROM dim_products p
JOIN dim_product_prices v
  ON v.product_id = p.product_id AND DATE '2025-07-01' BETWEEN v.valid_from AND v.valid_to
WHERE p.sku IN ('HP-KEY-00038', 'LOG-MOU-00058', 'SAM-SMA-00013')
ORDER BY p.sku;
```

| sku | product_name | list_price_on_2025_07_01 |
| --- | --- | ---: |
| HP-KEY-00038 | HP 970 Programmable Wireless Keyboard | 107.99 |
| LOG-MOU-00058 | Lift Vertical Mouse | 63.99 |
| SAM-SMA-00013 | Galaxy S24 | 754.99 |

**What happened after price changes**

```sql
SELECT CASE WHEN price_change_pct < 0 THEN 'cut' ELSE 'increase' END AS direction,
       COUNT(*) AS changes,
       ROUND(AVG(price_change_pct), 2) AS avg_price_change_pct,
       ROUND(100 * (SUM(units_per_day_after) / SUM(units_per_day_before) - 1), 2) AS pooled_units_change_pct,
       MEDIAN(category_units_change_pct) AS median_category_units_change_pct,
       MEDIAN(elasticity_vs_category) AS median_elasticity_vs_category
FROM pricing_price_change_impact
GROUP BY direction
ORDER BY direction;
```

| direction | changes | avg_price_change_pct | pooled_units_change_pct | median_category_units_change_pct | median_elasticity_vs_category |
| --- | ---: | ---: | ---: | ---: | ---: |
| cut | 19 | -5.24 | 14.18 | 2.05 | -3.42 |
| increase | 13 | 4.19 | 4.18 | 6.61 | -2.40 |

Pooled over the 19 cuts, units per day rose 14.18% while other products in the same categories moved 2.05% (median); after the 13 increases, the product rose 4.18% against 6.61% for its category. Per change the figures are noisy:

```sql
SELECT sku, change_date, change_reason, old_list_price, new_list_price, price_change_pct,
       units_per_day_before, units_per_day_after, units_change_pct, category_units_change_pct,
       elasticity_naive, elasticity_vs_category
FROM pricing_price_change_impact
WHERE sku = 'LOG-MOU-00058'
ORDER BY change_date;
```

| sku | change_date | change_reason | old_list_price | new_list_price | price_change_pct | units_per_day_before | units_per_day_after | units_change_pct | category_units_change_pct | elasticity_naive | elasticity_vs_category |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| LOG-MOU-00058 | 2025-06-09 | COMPETITOR_MATCH | 69.00 | 63.99 | -7.26 | 1.19 | 2.90 | 144.00 | -27.46 | -19.83 | -32.56 |
| LOG-MOU-00058 | 2025-11-02 | COMPETITOR_MATCH | 63.99 | 61.99 | -3.13 | 1.52 | 2.43 | 59.38 | 32.00 | -19.00 | -6.64 |

> **Caveat.** These are naive before/after comparisons over 21 days, not causal estimates. A product sells a few units a day at most, so a single order moves the result; seasonality, competitor moves and stock are only partly controlled by the same-category baseline. The synthetic demand model uses elasticities between −1.4 and −2.2; the medians above recover the sign, not the size. Use the view to pick changes worth a proper analysis.

**Where we sit against the market** (price valid on each observation date, latest four weeks)

```sql
SELECT price_position, COUNT(*) AS products, ROUND(AVG(price_gap_pct), 2) AS avg_gap_pct,
       MIN(price_gap_pct) AS min_gap_pct, MAX(price_gap_pct) AS max_gap_pct
FROM pricing_competitor_price_gap
GROUP BY price_position
ORDER BY products DESC;
```

| price_position | products | avg_gap_pct | min_gap_pct | max_gap_pct |
| --- | ---: | ---: | ---: | ---: |
| IN_LINE | 38 | 1.24 | -2.63 | 2.97 |
| ABOVE_MARKET | 22 | 4.89 | 3.12 | 12.04 |
| BELOW_MARKET | 3 | -5.76 | -8.04 | -3.87 |

```sql
SELECT sku, product_name, list_price, median_competitor_price, competitors, price_gap_pct
FROM pricing_competitor_price_gap
ORDER BY price_gap_pct DESC
LIMIT 5;
```

| sku | product_name | list_price | median_competitor_price | competitors | price_gap_pct |
| --- | --- | ---: | ---: | ---: | ---: |
| APP-SMA-00003 | iPhone 15 | 828.99 | 742.99 | 2 | 12.04 |
| DEL-LAP-00025 | Alienware m16 | 2,396.99 | 2,235.99 | 4 | 7.20 |
| HP-LAP-00031 | Spectre x360 14 | 1,461.99 | 1,364.99 | 3 | 7.11 |
| HP-MON-00036 | HP U32 4K HDR | 523.99 | 489.99 | 4 | 6.94 |
| SAM-TAB-00016 | Galaxy Tab A9 Plus | 282.99 | 265.99 | 4 | 6.39 |

All five had their list price raised in 2025 to pass on a supplier cost increase (`SUPPLIER_COST`) while competitors kept theirs; they are the first candidates for a pricing review.

**Gap trend for one category**

```sql
SELECT week_start, category, products_observed, avg_price_gap_pct, products_above_market
FROM pricing_competitor_gap_trend
WHERE category = 'Laptop'
  AND week_start IN (DATE '2025-01-27', DATE '2025-06-30', DATE '2025-11-24', DATE '2025-12-29')
ORDER BY week_start;
```

| week_start | category | products_observed | avg_price_gap_pct | products_above_market |
| --- | --- | ---: | ---: | ---: |
| 2025-01-27 | Laptop | 16 | 1.76 | 3 |
| 2025-06-30 | Laptop | 16 | 2.02 | 6 |
| 2025-11-24 | Laptop | 16 | 16.60 | 16 |
| 2025-12-29 | Laptop | 16 | 2.51 | 5 |

The week of 24 November is the competitors' holiday promotion: every laptop is more than 3% above the market that week.

**Price realisation**

```sql
SELECT category, SUM(list_value) AS list_value, SUM(net_revenue) AS net_revenue,
       ROUND(100 * SUM(net_revenue) / SUM(list_value), 2) AS price_realization_pct
FROM pricing_realized_vs_list
GROUP BY category
ORDER BY price_realization_pct;
```

| category | list_value | net_revenue | price_realization_pct |
| --- | ---: | ---: | ---: |
| Keyboard | 433,579.63 | 423,068.23 | 97.58 |
| Headphones | 1,264,581.79 | 1,241,475.03 | 98.17 |
| Mouse | 306,739.31 | 301,530.99 | 98.30 |
| Tablet | 2,112,879.32 | 2,080,937.32 | 98.49 |
| Laptop | 13,546,658.61 | 13,358,881.17 | 98.61 |
| Monitor | 2,559,243.74 | 2,523,775.43 | 98.61 |
| Smartphone | 4,147,587.06 | 4,092,778.58 | 98.68 |

**Margin and returns by category**

```sql
SELECT category_group, category, units_sold, net_revenue, gross_margin_pct, discount_pct, return_rate_pct
FROM pricing_margin_by_category;
```

| category_group | category | units_sold | net_revenue | gross_margin_pct | discount_pct | return_rate_pct |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Computing | Laptop | 9,187 | 13,358,881.17 | 34.48 | 1.39 | 2.29 |
| Mobile | Smartphone | 4,183 | 4,092,778.58 | 35.14 | 1.32 | 2.25 |
| Computing | Monitor | 4,629 | 2,523,775.43 | 33.58 | 1.39 | 1.81 |
| Computing | Tablet | 3,976 | 2,080,937.32 | 34.48 | 1.51 | 1.43 |
| Audio | Headphones | 4,382 | 1,241,475.03 | 39.20 | 1.83 | 3.77 |
| Accessories | Keyboard | 4,072 | 423,068.23 | 39.43 | 2.42 | 1.89 |
| Accessories | Mouse | 3,944 | 301,530.99 | 39.84 | 1.70 | 1.67 |

**Promotion effectiveness**

```sql
SELECT promotion_code, promotion_type, start_date, end_date, units_sold, net_revenue,
       effective_discount_pct, gross_margin_pct
FROM promotion_effectiveness;
```

| promotion_code | promotion_type | start_date | end_date | units_sold | net_revenue | effective_discount_pct | gross_margin_pct |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| NEWYEAR25 | PERCENT_OFF | 2025-01-02 | 2025-01-12 | 740 | 444,631.50 | 10.00 | 29.40 |
| SPRING25 | PERCENT_OFF | 2025-03-17 | 2025-03-23 | 543 | 398,112.77 | 8.00 | 30.34 |
| ACC15 | AMOUNT_OFF | 2025-05-05 | 2025-05-18 | 317 | 47,036.42 | 9.18 | 34.10 |
| SCHOOL25 | PERCENT_OFF | 2025-08-01 | 2025-08-31 | 3,277 | 2,107,446.90 | 7.00 | 31.03 |
| BFRIDAY25 | PERCENT_OFF | 2025-11-28 | 2025-11-30 | 405 | 255,578.82 | 18.00 | 21.37 |
| CYBER25 | PERCENT_OFF | 2025-12-01 | 2025-12-01 | 93 | 48,406.40 | 15.00 | 24.78 |
| HOLIDAY25 | AMOUNT_OFF | 2025-12-10 | 2025-12-24 | 1,471 | 1,234,897.09 | 2.89 | 33.91 |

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
| WH-DFW | 6 | 51 | 26,247.00 |
| WH-KCY | 9 | 51 | 23,726.88 |
| WH-RNO | 7 | 39 | 17,084.00 |
| WH-EWR | 8 | 38 | 12,742.94 |

**Load history** (after `make incremental`)

```sql
SELECT batch_id, load_mode, table_name, rows_inserted, rows_updated, row_count_after, high_watermark
FROM etl_load_state
WHERE table_name IN ('fact_sales', 'fact_returns', 'dim_product_prices', 'dim_products')
ORDER BY batch_id, table_name;
```

| batch_id | load_mode | table_name | rows_inserted | rows_updated | row_count_after | high_watermark |
| --- | --- | --- | ---: | ---: | ---: | --- |
| 2025-12 | full | dim_product_prices | 95 | 0 | 95 | 2025-11-05 00:00:00 |
| 2025-12 | full | dim_products | 63 | 0 | 63 | 2025-10-31 09:27:00 |
| 2025-12 | full | fact_returns | 427 | 0 | 427 | 2025-12-31 18:28:21 |
| 2025-12 | full | fact_sales | 13,474 | 0 | 13,474 | 2025-12-31 21:40:48 |
| 2026-01 | incremental | dim_product_prices | 4 | 4 | 99 | 2026-01-17 00:00:00 |
| 2026-01 | incremental | dim_products | 0 | 4 | 63 | 2026-01-13 14:54:00 |
| 2026-01 | incremental | fact_returns | 45 | 0 | 472 | 2026-01-31 21:33:04 |
| 2026-01 | incremental | fact_sales | 981 | 0 | 14,455 | 2026-01-31 20:57:19 |

## Repository structure

```text
data_generator/     synthetic source extracts (catalog, reference data, price changes, transactions, batches)
sql/
  ddl/schema.sql    star schema: 10 dimensions incl. SCD2 price history, 4 facts, etl_load_state, constraints
  staging/          14 source-aligned models (stg_<source>__<entity>.sql)
  warehouse/        14 full-refresh loads, one per dimension or fact
  incremental/      7 merges for --mode incremental
  analytics/        8 decision-ready views
etl/
  run_pipeline.py   full refresh or incremental load
  dashboard.py      static dashboard generator (site/)
  checks.py         checks re-run on the published database
  report.py         prints the analytics views (text or Markdown)
config/             settings from environment variables, model order, logging
tests/              pytest data-quality suite (307 tests)
docs/               architecture, ADR-001..006, data dictionary, business problem, screenshots
.github/workflows/  CI (pipeline, tests, dashboard) and Pages deployment
data/raw/           generated CSVs and batches (git-ignored)
data/processed/     generated DuckDB file (git-ignored)
site/, reports/     generated dashboard and JUnit report (git-ignored)
```

## Design decisions

- **SQL for transformations, Python for orchestration.** Every transform is a `.sql` file that runs on its own; Python only generates data, runs files in order, renders the dashboard and checks results ([ADR-004](docs/adr/ADR-004-full-refresh-sql-pipeline.md)).
- **Full refresh by default, incremental when data arrives in batches.** The full refresh rebuilds 54,453 warehouse rows in about 2.3 seconds and is the reference; the incremental path must reproduce it exactly ([ADR-006](docs/adr/ADR-006-incremental-loading.md)).
- **Type 2 history next to a type 1 dimension.** Past facts use the price valid at the time; "current price" questions stay simple ([ADR-005](docs/adr/ADR-005-scd2-price-history.md)).
- **Constraints enforced on load, then tested independently.** DuckDB rejects duplicate keys and orphan foreign keys during the load; the pytest suite re-checks them with plain SQL and adds checks constraints cannot express (reconciliation, SCD2 windows, business rules). One reference (`fact_sales.price_version_key`) is tested but not declared, because of a DuckDB foreign-key limitation.
- **Explicit typing in staging.** Raw files are read as text and cast in SQL, so a format change fails loudly instead of silently changing a column type.
- **Codes in, ids out.** Sources use business codes (SKU, customer code, region code); staging resolves them to the ids the warehouse uses.
- **A dashboard without a front-end stack.** Inline SVG from Python keeps the site self-contained and the CI dependency-free.
- **Privacy by design.** Names of consumer customers are never extracted; only organisation accounts have a name. All contact and web addresses use the reserved `.example` domain.
- **One currency.** All four regions are in the United States, so amounts are USD and no FX conversion is needed.
- **Portable SQL where possible.** Standard SQL is used except for DuckDB's `read_csv`, `getvariable`, `generate_series`, `arg_min`/`arg_max`, `error()`, table macros and a few date functions.

## Known limitations

- **Synthetic data only.** Volumes, seasonality, prices, costs, price changes, elasticities and competitor behaviour are invented. Product names are real public products used for realism; their costs, prices and demand are illustrative, not real figures.
- **Naive impact estimates.** `pricing_price_change_impact` compares before and after windows; it is not a causal model (see the caveat above).
- **One incremental batch.** The generator's horizon ends on 31 January 2026, so only the `2026-01` batch exists. Facts are insert-only (corrected re-sends would keep the first version) and reference data other than products is read from the initial extract only; see ADR-006.
- **Single machine.** DuckDB on a local file; the MotherDuck variables in `.env.example` are reserved and not used yet.
- **No scheduler.** The runner is a CLI that an orchestrator could call; there is no Airflow DAG.
- **Dashboard is static.** Pages are regenerated on each deployment; there are no filters or drill-downs.

## Roadmap

- [x] Star schema DDL, ADRs and project scaffolding (July 2026)
- [x] Synthetic data generator, staging and warehouse transforms, analytics views (November 2026)
- [x] Data-quality suite and CI (November 2026)
- [x] Price history: type 2 product prices and list-price change events (November 2026)
- [x] Incremental loads for the fact tables (November 2026)
- [x] Dashboard on the analytics views, deployed to GitHub Pages (November 2026)
- [ ] dbt project with the same models and tests
- [ ] MotherDuck target driven by `MOTHERDUCK_TOKEN`
- [ ] More batches and late-arriving corrections (fact updates)

## License

MIT, see [LICENSE](LICENSE).
