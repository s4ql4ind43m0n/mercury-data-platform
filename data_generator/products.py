"""Product DataFrame generation for the synthetic ERP simulator."""

from __future__ import annotations

import pandas as pd

from data_generator.catalog import PRODUCT_CATALOG


SUPPLIER_IDS: dict[str, int] = {
    "Apple": 1001,
    "Samsung": 1002,
    "Dell": 1003,
    "HP": 1004,
    "Lenovo": 1005,
    "Sony": 1006,
    "Logitech": 1007,
}


def generate_products() -> pd.DataFrame:
    """Return synthetic ERP products enriched with IDs, SKUs, and supplier IDs."""
    products = pd.DataFrame(PRODUCT_CATALOG).copy()
    products.insert(0, "product_id", range(1, len(products) + 1))

    brand_codes = products["brand"].str.upper().str.slice(0, 3)
    category_codes = products["category"].str.upper().str.slice(0, 3)
    products["sku"] = [
        f"{brand_code}-{category_code}-{product_id:05d}"
        for brand_code, category_code, product_id in zip(
            brand_codes,
            category_codes,
            products["product_id"],
            strict=True,
        )
    ]
    products["supplier_id"] = products["brand"].map(SUPPLIER_IDS).astype("int64")
    products["is_active"] = True

    return products[
        [
            "product_id",
            "sku",
            "product_name",
            "brand",
            "category",
            "supplier_id",
            "estimated_cost",
            "estimated_price",
            "demand_score",
            "is_active",
        ]
    ]
