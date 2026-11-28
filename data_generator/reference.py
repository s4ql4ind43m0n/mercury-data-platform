"""Reference (master) data for the synthetic ERP and price-feed sources.

Every company, person and website here is fictional. Supplier names reuse the
product brands from the catalog because the catalog maps each brand to one
supplier; contact addresses use the reserved ``.example`` domain.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from data_generator.products import SUPPLIER_IDS

# Category hierarchy: parent groups, then the leaf categories used in the catalog.
PARENT_CATEGORIES: dict[str, int] = {
    "Computing": 10,
    "Mobile": 20,
    "Accessories": 30,
    "Audio": 40,
}
LEAF_CATEGORIES: dict[str, tuple[int, str]] = {
    "Laptop": (11, "Computing"),
    "Tablet": (12, "Computing"),
    "Monitor": (13, "Computing"),
    "Smartphone": (21, "Mobile"),
    "Mouse": (31, "Accessories"),
    "Keyboard": (32, "Accessories"),
    "Headphones": (41, "Audio"),
}

# All regions are in one country so every amount is in a single currency (USD).
REGIONS: list[dict[str, object]] = [
    {"region_id": 1, "region_code": "US-W", "region_name": "US West"},
    {"region_id": 2, "region_code": "US-C", "region_name": "US Central"},
    {"region_id": 3, "region_code": "US-S", "region_name": "US South"},
    {"region_id": 4, "region_code": "US-E", "region_name": "US East"},
]

WAREHOUSES: list[dict[str, object]] = [
    {"warehouse_id": 101, "warehouse_code": "WH-RNO", "warehouse_name": "Reno Fulfilment Centre", "region_code": "US-W"},
    {"warehouse_id": 102, "warehouse_code": "WH-KCY", "warehouse_name": "Kansas City Distribution Hub", "region_code": "US-C"},
    {"warehouse_id": 103, "warehouse_code": "WH-DFW", "warehouse_name": "Dallas Fulfilment Centre", "region_code": "US-S"},
    {"warehouse_id": 104, "warehouse_code": "WH-EWR", "warehouse_name": "Newark Distribution Hub", "region_code": "US-E"},
]

# Fictional competitors. `bias` is the typical price level relative to our list
# price and `regions` are the regions each one sells in.
COMPETITORS: list[dict[str, object]] = [
    {"competitor_id": 1, "competitor_code": "BRT", "competitor_name": "Brightline Electronics", "bias": 0.97, "coverage": 0.85, "regions": ["US-W", "US-C", "US-S", "US-E"]},
    {"competitor_id": 2, "competitor_code": "VLT", "competitor_name": "Volt Market", "bias": 0.93, "coverage": 0.60, "regions": ["US-S", "US-E"]},
    {"competitor_id": 3, "competitor_code": "PXD", "competitor_name": "Pixel Depot", "bias": 1.02, "coverage": 0.75, "regions": ["US-W", "US-C"]},
    {"competitor_id": 4, "competitor_code": "CSQ", "competitor_name": "Circuit Square", "bias": 0.99, "coverage": 0.70, "regions": ["US-C", "US-E"]},
]

PROMOTIONS: list[dict[str, object]] = [
    {"promotion_id": 1, "promotion_code": "NEWYEAR25", "promotion_name": "New Year Tech Sale", "promotion_type": "PERCENT_OFF", "start_date": "2025-01-02", "end_date": "2025-01-12", "discount_percent": 0.10, "discount_amount": None},
    {"promotion_id": 2, "promotion_code": "SPRING25", "promotion_name": "Spring Upgrade Week", "promotion_type": "PERCENT_OFF", "start_date": "2025-03-17", "end_date": "2025-03-23", "discount_percent": 0.08, "discount_amount": None},
    {"promotion_id": 3, "promotion_code": "ACC15", "promotion_name": "Accessories $15 Off", "promotion_type": "AMOUNT_OFF", "start_date": "2025-05-05", "end_date": "2025-05-18", "discount_percent": None, "discount_amount": 15.00},
    {"promotion_id": 4, "promotion_code": "SCHOOL25", "promotion_name": "Back to School", "promotion_type": "PERCENT_OFF", "start_date": "2025-08-01", "end_date": "2025-08-31", "discount_percent": 0.07, "discount_amount": None},
    {"promotion_id": 5, "promotion_code": "BFRIDAY25", "promotion_name": "Black Friday", "promotion_type": "PERCENT_OFF", "start_date": "2025-11-28", "end_date": "2025-11-30", "discount_percent": 0.18, "discount_amount": None},
    {"promotion_id": 6, "promotion_code": "CYBER25", "promotion_name": "Cyber Monday", "promotion_type": "PERCENT_OFF", "start_date": "2025-12-01", "end_date": "2025-12-01", "discount_percent": 0.15, "discount_amount": None},
    {"promotion_id": 7, "promotion_code": "HOLIDAY25", "promotion_name": "Holiday Gift Event", "promotion_type": "AMOUNT_OFF", "start_date": "2025-12-10", "end_date": "2025-12-24", "discount_percent": None, "discount_amount": 25.00},
]

CUSTOMER_SEGMENTS = ["Consumer", "Small Business", "Enterprise", "Education"]
SEGMENT_WEIGHTS = [0.62, 0.20, 0.10, 0.08]

_ORG_FIRST = ["Blue Harbor", "Northgate", "Cedar Point", "Silver Lake", "Red Mesa", "Granite Bay", "Oak Ridge", "Summit", "Clearwater", "Ironwood", "Maple Grove", "Stonebridge"]
_ORG_SECOND = ["Labs", "Systems", "Partners", "Studios", "Logistics", "Analytics", "Health", "Works", "Consulting", "Engineering"]
_SCHOOL = ["Academy", "Community College", "Institute", "Learning Trust"]

# Raw extracts use the source system's own spelling of statuses. The staging
# layer normalises these variants.
_STATUS_VARIANTS = ["active", "Active", " ACTIVE", "active "]

CREATED_AT = "2024-06-01 09:00:00"
UPDATED_AT = "2024-12-15 09:00:00"


def _messy_status(rng: np.random.Generator) -> str:
    return str(rng.choice(_STATUS_VARIANTS, p=[0.7, 0.15, 0.1, 0.05]))


def generate_categories() -> pd.DataFrame:
    rows = [
        {"category_id": cid, "category_name": name, "parent_category_name": None}
        for name, cid in PARENT_CATEGORIES.items()
    ]
    rows += [
        {"category_id": cid, "category_name": name, "parent_category_name": parent}
        for name, (cid, parent) in LEAF_CATEGORIES.items()
    ]
    frame = pd.DataFrame(rows)
    frame["status"] = "active"
    frame["created_at"] = CREATED_AT
    frame["updated_at"] = UPDATED_AT
    return frame


def generate_suppliers(rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    for brand, supplier_id in SUPPLIER_IDS.items():
        slug = brand.lower()
        rows.append(
            {
                "supplier_id": supplier_id,
                "supplier_code": f"SUP-{brand.upper()[:3]}",
                "supplier_name": brand,
                "status": _messy_status(rng),
                "contact_email": f"trade@{slug}-supply.example",
                "created_at": CREATED_AT,
                "updated_at": UPDATED_AT,
            }
        )
    return pd.DataFrame(rows)


def generate_regions() -> pd.DataFrame:
    frame = pd.DataFrame(REGIONS)
    frame["country_code"] = "US"
    frame["country_name"] = "United States"
    frame["currency_code"] = "USD"
    frame["status"] = "active"
    frame["created_at"] = CREATED_AT
    frame["updated_at"] = UPDATED_AT
    return frame


def generate_warehouses() -> pd.DataFrame:
    frame = pd.DataFrame(WAREHOUSES)
    frame["status"] = "active"
    frame["created_at"] = CREATED_AT
    frame["updated_at"] = UPDATED_AT
    return frame


def generate_competitors() -> pd.DataFrame:
    frame = pd.DataFrame(COMPETITORS)[["competitor_id", "competitor_code", "competitor_name"]]
    frame["website_url"] = "https://" + frame["competitor_name"].str.lower().str.replace(" ", "-") + ".example"
    frame["status"] = "active"
    frame["created_at"] = CREATED_AT
    frame["updated_at"] = UPDATED_AT
    return frame


def generate_promotions() -> pd.DataFrame:
    frame = pd.DataFrame(PROMOTIONS)
    frame["status"] = "completed"
    frame["created_at"] = CREATED_AT
    frame["updated_at"] = UPDATED_AT
    return frame


def generate_customers(rng: np.random.Generator, count: int) -> pd.DataFrame:
    segments = rng.choice(CUSTOMER_SEGMENTS, size=count, p=SEGMENT_WEIGHTS)
    region_codes = rng.choice([r["region_code"] for r in REGIONS], size=count, p=[0.3, 0.2, 0.22, 0.28])
    created_days = rng.integers(0, 540, size=count)
    rows = []
    for i in range(count):
        segment = str(segments[i])
        # Consumer names are not extracted from the source system (privacy by
        # design), so only organisation accounts carry a name.
        if segment in ("Small Business", "Enterprise"):
            name = f"{rng.choice(_ORG_FIRST)} {rng.choice(_ORG_SECOND)}"
        elif segment == "Education":
            name = f"{rng.choice(_ORG_FIRST)} {rng.choice(_SCHOOL)}"
        else:
            name = None
        created = pd.Timestamp("2023-07-01") + pd.Timedelta(days=int(created_days[i]))
        updated = max(created, pd.Timestamp(UPDATED_AT))
        rows.append(
            {
                "customer_id": 50001 + i,
                "customer_code": f"CUST-{50001 + i}",
                "customer_name": name,
                "segment": segment,
                "region_code": str(region_codes[i]),
                "status": _messy_status(rng),
                "created_at": created.strftime("%Y-%m-%d %H:%M:%S"),
                "updated_at": updated.strftime("%Y-%m-%d %H:%M:%S"),
            }
        )
    return pd.DataFrame(rows)
