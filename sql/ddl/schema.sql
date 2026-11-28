-- Mercury Analytics warehouse schema.
-- Defines core dimensions and facts for pricing intelligence workflows.

CREATE TABLE IF NOT EXISTS dim_date (
    date_key INTEGER PRIMARY KEY,
    full_date DATE NOT NULL,
    day_of_week SMALLINT NOT NULL,
    day_name VARCHAR NOT NULL,
    day_of_month SMALLINT NOT NULL,
    week_of_year SMALLINT NOT NULL,
    month_number SMALLINT NOT NULL,
    month_name VARCHAR NOT NULL,
    quarter_number SMALLINT NOT NULL,
    year_number INTEGER NOT NULL,
    fiscal_year INTEGER NOT NULL,
    fiscal_quarter SMALLINT NOT NULL,
    is_weekend BOOLEAN NOT NULL
);

COMMENT ON TABLE dim_date IS
    'Calendar dimension used for consistent reporting by day, week, month, quarter, and fiscal period.';

CREATE TABLE IF NOT EXISTS dim_categories (
    category_id BIGINT PRIMARY KEY,
    category_name VARCHAR NOT NULL,
    parent_category_id BIGINT,
    category_status VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL,
    FOREIGN KEY (parent_category_id) REFERENCES dim_categories (category_id)
);

COMMENT ON TABLE dim_categories IS
    'Product category hierarchy used to group products for pricing, margin, and performance analysis.';

CREATE TABLE IF NOT EXISTS dim_suppliers (
    supplier_id BIGINT PRIMARY KEY,
    supplier_name VARCHAR NOT NULL,
    supplier_code VARCHAR NOT NULL,
    supplier_status VARCHAR NOT NULL,
    contact_email VARCHAR,
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL
);

COMMENT ON TABLE dim_suppliers IS
    'Supplier reference table used to analyze product sourcing, availability, and margin exposure.';

CREATE TABLE IF NOT EXISTS dim_regions (
    region_id BIGINT PRIMARY KEY,
    region_name VARCHAR NOT NULL,
    country_code VARCHAR NOT NULL,
    country_name VARCHAR NOT NULL,
    currency_code VARCHAR NOT NULL,
    region_status VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL
);

COMMENT ON TABLE dim_regions IS
    'Geographic and currency reference table used for regional sales, inventory, and pricing analysis.';

CREATE TABLE IF NOT EXISTS dim_warehouses (
    warehouse_id BIGINT PRIMARY KEY,
    warehouse_code VARCHAR NOT NULL,
    warehouse_name VARCHAR NOT NULL,
    region_id BIGINT NOT NULL,
    warehouse_status VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL,
    FOREIGN KEY (region_id) REFERENCES dim_regions (region_id)
);

COMMENT ON TABLE dim_warehouses IS
    'Warehouse dimension used to track inventory snapshots by physical fulfillment and storage location.';

CREATE TABLE IF NOT EXISTS dim_competitors (
    competitor_id BIGINT PRIMARY KEY,
    competitor_name VARCHAR NOT NULL,
    competitor_code VARCHAR NOT NULL,
    website_url VARCHAR,
    competitor_status VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL
);

COMMENT ON TABLE dim_competitors IS
    'Competitor dimension used to standardize competitor identity across market price observations.';

CREATE TABLE IF NOT EXISTS dim_promotions (
    promotion_id BIGINT PRIMARY KEY,
    promotion_code VARCHAR NOT NULL,
    promotion_name VARCHAR NOT NULL,
    promotion_type VARCHAR NOT NULL,
    start_date_key INTEGER NOT NULL,
    end_date_key INTEGER NOT NULL,
    discount_percent DECIMAL(9, 4),
    discount_amount DECIMAL(18, 4),
    promotion_status VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL,
    FOREIGN KEY (start_date_key) REFERENCES dim_date (date_key),
    FOREIGN KEY (end_date_key) REFERENCES dim_date (date_key)
);

COMMENT ON TABLE dim_promotions IS
    'Promotion dimension used to describe discount campaigns applied to product sales.';

CREATE TABLE IF NOT EXISTS dim_customers (
    customer_id BIGINT PRIMARY KEY,
    customer_code VARCHAR NOT NULL,
    customer_name VARCHAR,
    customer_segment VARCHAR NOT NULL,
    region_id BIGINT NOT NULL,
    customer_status VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL,
    FOREIGN KEY (region_id) REFERENCES dim_regions (region_id)
);

COMMENT ON TABLE dim_customers IS
    'Customer dimension used to analyze demand, returns, and pricing behavior by customer segment.';

CREATE TABLE IF NOT EXISTS dim_products (
    product_id BIGINT PRIMARY KEY,
    sku VARCHAR NOT NULL,
    product_name VARCHAR NOT NULL,
    category_id BIGINT NOT NULL,
    supplier_id BIGINT NOT NULL,
    brand_name VARCHAR,
    product_status VARCHAR NOT NULL,
    standard_cost DECIMAL(18, 4) NOT NULL,
    list_price DECIMAL(18, 4) NOT NULL,
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL,
    FOREIGN KEY (category_id) REFERENCES dim_categories (category_id),
    FOREIGN KEY (supplier_id) REFERENCES dim_suppliers (supplier_id)
);

COMMENT ON TABLE dim_products IS
    'Product master dimension used for sales, inventory, promotion, and competitor pricing analysis. Type 1: holds the current list price and standard cost; history is in dim_product_prices.';

CREATE TABLE IF NOT EXISTS dim_product_prices (
    price_version_key BIGINT PRIMARY KEY,
    product_id BIGINT NOT NULL,
    version_number INTEGER NOT NULL,
    list_price DECIMAL(18, 4) NOT NULL,
    standard_cost DECIMAL(18, 4) NOT NULL,
    valid_from DATE NOT NULL,
    valid_to DATE NOT NULL,
    is_current BOOLEAN NOT NULL,
    change_reason VARCHAR NOT NULL,
    price_change_id VARCHAR,
    UNIQUE (product_id, valid_from),
    UNIQUE (product_id, version_number),
    CHECK (valid_from <= valid_to),
    CHECK (list_price > 0 AND standard_cost > 0),
    CHECK (is_current = (valid_to = DATE '9999-12-31')),
    FOREIGN KEY (product_id) REFERENCES dim_products (product_id)
);

COMMENT ON TABLE dim_product_prices IS
    'Product price history, slowly changing dimension type 2: one row per product and price version, valid from valid_from to valid_to inclusive.';

CREATE TABLE IF NOT EXISTS fact_sales (
    sales_id BIGINT PRIMARY KEY,
    order_id VARCHAR NOT NULL,
    order_line_id VARCHAR NOT NULL,
    order_date_key INTEGER NOT NULL,
    product_id BIGINT NOT NULL,
    customer_id BIGINT NOT NULL,
    region_id BIGINT NOT NULL,
    promotion_id BIGINT,
    quantity_sold INTEGER NOT NULL,
    unit_price DECIMAL(18, 4) NOT NULL,
    unit_cost DECIMAL(18, 4) NOT NULL,
    discount_amount DECIMAL(18, 4) NOT NULL,
    -- References dim_product_prices; not declared as a FOREIGN KEY because DuckDB
    -- rejects in-place updates of referenced rows, which closing an SCD2 version
    -- needs (see ADR-005). tests/test_referential_integrity.py checks it.
    price_version_key BIGINT NOT NULL,
    created_at TIMESTAMP NOT NULL,
    FOREIGN KEY (order_date_key) REFERENCES dim_date (date_key),
    FOREIGN KEY (product_id) REFERENCES dim_products (product_id),
    FOREIGN KEY (customer_id) REFERENCES dim_customers (customer_id),
    FOREIGN KEY (region_id) REFERENCES dim_regions (region_id),
    FOREIGN KEY (promotion_id) REFERENCES dim_promotions (promotion_id)
);

COMMENT ON TABLE fact_sales IS
    'Sales transaction fact table containing atomic measures for revenue, discount, and margin analysis.';

CREATE TABLE IF NOT EXISTS fact_returns (
    return_id BIGINT PRIMARY KEY,
    sales_id BIGINT NOT NULL,
    return_date_key INTEGER NOT NULL,
    product_id BIGINT NOT NULL,
    customer_id BIGINT NOT NULL,
    region_id BIGINT NOT NULL,
    quantity_returned INTEGER NOT NULL,
    refund_unit_amount DECIMAL(18, 4) NOT NULL,
    return_reason VARCHAR,
    created_at TIMESTAMP NOT NULL,
    FOREIGN KEY (sales_id) REFERENCES fact_sales (sales_id),
    FOREIGN KEY (return_date_key) REFERENCES dim_date (date_key),
    FOREIGN KEY (product_id) REFERENCES dim_products (product_id),
    FOREIGN KEY (customer_id) REFERENCES dim_customers (customer_id),
    FOREIGN KEY (region_id) REFERENCES dim_regions (region_id)
);

COMMENT ON TABLE fact_returns IS
    'Returns fact table containing atomic return measures for product, customer, and revenue reversal analysis.';

CREATE TABLE IF NOT EXISTS fact_inventory_snapshot (
    inventory_snapshot_id BIGINT PRIMARY KEY,
    snapshot_date_key INTEGER NOT NULL,
    product_id BIGINT NOT NULL,
    supplier_id BIGINT NOT NULL,
    warehouse_id BIGINT NOT NULL,
    quantity_on_hand INTEGER NOT NULL,
    quantity_reserved INTEGER NOT NULL,
    quantity_available INTEGER NOT NULL,
    reorder_point INTEGER NOT NULL,
    unit_cost DECIMAL(18, 4) NOT NULL,
    created_at TIMESTAMP NOT NULL,
    FOREIGN KEY (snapshot_date_key) REFERENCES dim_date (date_key),
    FOREIGN KEY (product_id) REFERENCES dim_products (product_id),
    FOREIGN KEY (supplier_id) REFERENCES dim_suppliers (supplier_id),
    FOREIGN KEY (warehouse_id) REFERENCES dim_warehouses (warehouse_id)
);

COMMENT ON TABLE fact_inventory_snapshot IS
    'Inventory snapshot fact table used to monitor stock availability, replenishment risk, and unit cost over time.';

CREATE TABLE IF NOT EXISTS fact_competitor_prices (
    competitor_price_id BIGINT PRIMARY KEY,
    observed_date_key INTEGER NOT NULL,
    product_id BIGINT NOT NULL,
    competitor_id BIGINT NOT NULL,
    region_id BIGINT NOT NULL,
    competitor_sku VARCHAR,
    competitor_price DECIMAL(18, 4) NOT NULL,
    currency_code VARCHAR NOT NULL,
    availability_status VARCHAR NOT NULL,
    source_url VARCHAR,
    observed_at TIMESTAMP NOT NULL,
    created_at TIMESTAMP NOT NULL,
    FOREIGN KEY (observed_date_key) REFERENCES dim_date (date_key),
    FOREIGN KEY (product_id) REFERENCES dim_products (product_id),
    FOREIGN KEY (competitor_id) REFERENCES dim_competitors (competitor_id),
    FOREIGN KEY (region_id) REFERENCES dim_regions (region_id)
);

COMMENT ON TABLE fact_competitor_prices IS
    'Competitor price observation fact table used to compare market prices and detect pricing pressure.';

-- Pipeline metadata ------------------------------------------------------------

CREATE TABLE IF NOT EXISTS etl_load_state (
    batch_id VARCHAR NOT NULL,
    table_name VARCHAR NOT NULL,
    load_mode VARCHAR NOT NULL,
    rows_inserted BIGINT NOT NULL,
    rows_updated BIGINT NOT NULL,
    row_count_after BIGINT NOT NULL,
    high_watermark TIMESTAMP,
    loaded_at TIMESTAMP NOT NULL,
    PRIMARY KEY (batch_id, table_name),
    CHECK (load_mode IN ('full', 'incremental'))
);

COMMENT ON TABLE etl_load_state IS
    'One row per load and warehouse table: rows inserted and updated, and the high watermark (latest event time) after the load. Incremental runs read it to skip batches already loaded.';
