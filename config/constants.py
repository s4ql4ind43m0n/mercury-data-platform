"""Stable, non-secret constants shared by the pipeline and tests."""

from __future__ import annotations

from pathlib import Path

SQL_DIR = Path("sql")
RAW_DIR = Path("data/raw")

# Execution order matters: later models join to earlier ones.
STAGING_MODELS: tuple[str, ...] = (
    "stg_erp__regions",
    "stg_erp__categories",
    "stg_erp__suppliers",
    "stg_erp__warehouses",
    "stg_erp__customers",
    "stg_erp__products",
    "stg_erp__price_changes",
    "stg_erp__promotions",
    "stg_erp__orders",
    "stg_erp__order_lines",
    "stg_erp__returns",
    "stg_erp__inventory_snapshots",
    "stg_pricefeed__competitors",
    "stg_pricefeed__competitor_prices",
)

# Dimensions before facts; dim_product_prices after dim_products; fact_returns
# after fact_sales (it looks up sales_id).
WAREHOUSE_MODELS: tuple[str, ...] = (
    "dim_date",
    "dim_categories",
    "dim_suppliers",
    "dim_regions",
    "dim_warehouses",
    "dim_competitors",
    "dim_promotions",
    "dim_customers",
    "dim_products",
    "dim_product_prices",
    "fact_sales",
    "fact_returns",
    "fact_inventory_snapshot",
    "fact_competitor_prices",
)

ANALYTICS_MODELS: tuple[str, ...] = (
    "sales_monthly_performance",
    "pricing_margin_by_category",
    "pricing_competitor_price_gap",
    "inventory_reorder_alerts",
    "promotion_effectiveness",
    "pricing_price_change_impact",
    "pricing_competitor_gap_trend",
    "pricing_realized_vs_list",
)

# Incremental mode: a batch folder (data/raw/batches/<YYYY-MM>) holds these
# extracts. They are staged into the `incoming` schema with the same SQL files;
# other staging tables (customers, promotions, ...) are read from `main`.
INCREMENTAL_STAGING_MODELS: tuple[str, ...] = (
    "stg_erp__products",
    "stg_erp__price_changes",
    "stg_erp__orders",
    "stg_erp__order_lines",
    "stg_erp__returns",
    "stg_erp__inventory_snapshots",
    "stg_pricefeed__competitor_prices",
)

# sql/incremental/<name>.sql, in load order.
INCREMENTAL_MODELS: tuple[str, ...] = (
    "dim_date",
    "dim_products",
    "dim_product_prices",
    "fact_sales",
    "fact_returns",
    "fact_inventory_snapshot",
    "fact_competitor_prices",
)

# Latest event time per warehouse table, recorded in etl_load_state after each load.
HIGH_WATERMARKS: dict[str, str] = {
    "dim_date": "MAX(full_date)",
    "dim_products": "MAX(updated_at)",
    "dim_product_prices": "MAX(valid_from)",
    "fact_sales": "MAX(created_at)",
    "fact_returns": "MAX(created_at)",
    "fact_inventory_snapshot": "MAX(created_at)",
    "fact_competitor_prices": "MAX(observed_at)",
}
