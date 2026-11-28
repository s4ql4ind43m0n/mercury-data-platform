"""Synthetic transactional extracts: orders, returns, inventory and competitor prices.

The volumes, seasonality and discount levels are invented for demonstration.
Several source-system quirks are injected on purpose so the staging layer has
real cleaning to do (see the README section "Source quirks").
"""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd

from data_generator.pricing import PriceBook
from data_generator.reference import COMPETITORS, PROMOTIONS, REGIONS, WAREHOUSES

# The simulation always runs over the whole horizon; extracts and batches are
# cut from it by event date (see data_generator/generate.py).
SIM_START = date(2025, 1, 1)
SIM_END = date(2026, 1, 31)

# Relative order volume by month (August: back to school; November and December: holidays).
MONTH_FACTOR = {1: 0.9, 2: 0.8, 3: 0.9, 4: 0.9, 5: 0.95, 6: 0.9, 7: 0.95, 8: 1.15, 9: 0.95, 10: 1.0, 11: 1.35, 12: 1.5}
BASE_ORDERS_PER_DAY = 20

QUANTITY_RANGE = {"Consumer": (1, 2), "Small Business": (1, 4), "Enterprise": (2, 12), "Education": (2, 8)}
RETURN_RATE = {"Headphones": 0.06, "Laptop": 0.04, "Smartphone": 0.035, "Tablet": 0.03, "Monitor": 0.03, "Mouse": 0.025, "Keyboard": 0.025}
RETURN_REASONS = ["Defective", "Not as described", "Changed mind", "Arrived late", "Wrong item", ""]
RETURN_REASON_WEIGHTS = [0.3, 0.2, 0.3, 0.08, 0.07, 0.05]

AMOUNT_OFF_ELIGIBLE = {"ACC15": {"Mouse", "Keyboard", "Headphones"}}
AMOUNT_OFF_MIN_PRICE = {"HOLIDAY25": 100.0}

AVAILABILITY_VARIANTS = {
    "IN_STOCK": (["In Stock", "in_stock", "available"], [0.6, 0.3, 0.1]),
    "LIMITED": (["Limited", "low stock"], [0.7, 0.3]),
    "OUT_OF_STOCK": (["Out of Stock", "OOS"], [0.6, 0.4]),
}

ORDER_LINE_DUPLICATE_RATE = 0.006
COMPETITOR_DUPLICATE_RATE = 0.012


def _days(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def _active_promotion(day: date) -> dict[str, object] | None:
    for promo in PROMOTIONS:
        if date.fromisoformat(str(promo["start_date"])) <= day <= date.fromisoformat(str(promo["end_date"])):
            return promo
    return None


def generate_orders(
    rng: np.random.Generator,
    products: pd.DataFrame,
    customers: pd.DataFrame,
    book: PriceBook,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (orders, order_lines) over the simulation horizon.

    Each line is priced at the list price valid on the order date, and the
    product mix shifts with price changes (constant elasticity per category).
    """
    base_weights = products["demand_score"].to_numpy(dtype=float) ** 2
    customer_codes = customers["customer_code"].to_numpy()
    customer_segments = dict(zip(customers["customer_code"], customers["segment"], strict=True))

    orders: list[dict[str, object]] = []
    lines: list[dict[str, object]] = []
    order_number = 0

    for day in _days(SIM_START, SIM_END):
        weights = base_weights * book.demand_multiplier(day)
        weights = weights / weights.sum()
        promo = _active_promotion(day)
        expected = BASE_ORDERS_PER_DAY * MONTH_FACTOR[day.month]
        expected *= 1.15 if day.weekday() >= 5 else 1.0
        expected *= 1.4 if promo else 1.0
        for _ in range(int(rng.poisson(expected))):
            order_number += 1
            order_id = f"SO-{order_number:07d}"
            customer_code = str(rng.choice(customer_codes))
            segment = customer_segments[customer_code]
            seconds = int(rng.integers(8 * 3600, 22 * 3600))
            order_ts = pd.Timestamp(day) + pd.Timedelta(seconds=seconds)
            extracted_at = pd.Timestamp(day) + pd.Timedelta(days=1, hours=2)
            orders.append(
                {
                    "order_id": order_id,
                    "customer_code": customer_code,
                    "order_ts": order_ts.strftime("%Y-%m-%d %H:%M:%S"),
                    "order_status": "completed",
                }
            )

            line_count = min(1 + int(rng.poisson(0.6)), 4)
            picks = rng.choice(len(products), size=line_count, replace=False, p=weights)
            low, high = QUANTITY_RANGE[segment]
            for line_number, idx in enumerate(picks, start=1):
                product = products.iloc[int(idx)]
                quantity = int(rng.integers(low, high + 1))
                unit_price = book.list_price(day, int(idx))
                promotion_code = ""
                discount = 0.0
                if promo and rng.random() < 0.7:
                    code = str(promo["promotion_code"])
                    eligible = (
                        product["category"] in AMOUNT_OFF_ELIGIBLE.get(code, {product["category"]})
                        and unit_price >= AMOUNT_OFF_MIN_PRICE.get(code, 0.0)
                    )
                    if eligible:
                        promotion_code = code
                        if promo["promotion_type"] == "PERCENT_OFF":
                            discount = round(quantity * unit_price * float(promo["discount_percent"]), 2)
                        else:
                            discount = round(quantity * float(promo["discount_amount"]), 2)
                lines.append(
                    {
                        "order_line_id": f"{order_id}-{line_number}",
                        "order_id": order_id,
                        "line_number": line_number,
                        "product_sku": product["sku"],
                        "quantity": quantity,
                        "unit_price": unit_price,
                        "promotion_code": promotion_code,
                        "discount_amount": discount,
                        "extracted_at": extracted_at.strftime("%Y-%m-%d %H:%M:%S"),
                    }
                )

    order_lines = pd.DataFrame(lines)
    # Quirk: an overlapping extract window re-sends some lines a day later.
    resend = order_lines.sample(frac=ORDER_LINE_DUPLICATE_RATE, random_state=rng.integers(1 << 31)).copy()
    resend["extracted_at"] = (pd.to_datetime(resend["extracted_at"]) + pd.Timedelta(days=1)).dt.strftime("%Y-%m-%d %H:%M:%S")
    order_lines = pd.concat([order_lines, resend]).sort_values(["order_line_id", "extracted_at"], kind="stable")
    return pd.DataFrame(orders), order_lines.reset_index(drop=True)


def generate_returns(
    rng: np.random.Generator,
    orders: pd.DataFrame,
    order_lines: pd.DataFrame,
    products: pd.DataFrame,
) -> pd.DataFrame:
    lines = order_lines.drop_duplicates("order_line_id").merge(orders[["order_id", "order_ts"]], on="order_id")
    category_by_sku = dict(zip(products["sku"], products["category"], strict=True))
    rows = []
    return_id = 900000
    horizon_end = pd.Timestamp(SIM_END) + pd.Timedelta(days=1)
    for line in lines.itertuples(index=False):
        if rng.random() >= RETURN_RATE[category_by_sku[line.product_sku]]:
            continue
        return_ts = pd.Timestamp(line.order_ts) + pd.Timedelta(days=int(rng.integers(3, 31)), hours=int(rng.integers(0, 8)))
        quantity_returned = int(rng.integers(1, line.quantity + 1))
        reason = str(rng.choice(RETURN_REASONS, p=RETURN_REASON_WEIGHTS))
        if return_ts >= horizon_end:
            continue  # has not happened yet at the end of the horizon
        return_id += 1
        refund_unit = round(line.unit_price - line.discount_amount / line.quantity, 2)
        rows.append(
            {
                "return_id": return_id,
                "order_line_id": line.order_line_id,
                "return_ts": return_ts.strftime("%Y-%m-%d %H:%M:%S"),
                "quantity_returned": quantity_returned,
                "refund_unit_amount": refund_unit,
                "reason": reason,
            }
        )
    return pd.DataFrame(rows)


def generate_inventory_snapshots(rng: np.random.Generator, products: pd.DataFrame) -> pd.DataFrame:
    """Weekly (Sunday) stock positions per product and warehouse."""
    sundays = [d for d in _days(SIM_START, SIM_END) if d.weekday() == 6]
    rows = []
    for warehouse in WAREHOUSES:
        for product in products.itertuples(index=False):
            weekly_demand = max(1.0, product.demand_score / 9)
            reorder_point = int(round(weekly_demand * 2)) + 5
            on_hand = int(rng.integers(reorder_point + 10, reorder_point + 60))
            for sunday in sundays:
                reserved = int(min(on_hand, rng.binomial(6, 0.3)))
                rows.append(
                    {
                        "snapshot_date": sunday.isoformat(),
                        "warehouse_code": warehouse["warehouse_code"],
                        "product_sku": product.sku,
                        "qty_on_hand": on_hand,
                        "qty_reserved": reserved,
                        "reorder_point": reorder_point,
                    }
                )
                sold = int(rng.poisson(weekly_demand))
                on_hand = max(0, on_hand - sold)
                # Replenishment arrives with a lag, so some weeks dip below the reorder point.
                if on_hand < reorder_point and rng.random() < 0.55:
                    on_hand += int(rng.integers(reorder_point * 2, reorder_point * 4))
    return pd.DataFrame(rows)


def _price_text(value: float) -> str:
    return f"${value:,.2f}"


def generate_competitor_prices(rng: np.random.Generator, products: pd.DataFrame) -> pd.DataFrame:
    """Weekly (Wednesday) price observations from a third-party price feed."""
    wednesdays = [d for d in _days(SIM_START, SIM_END) if d.weekday() == 2]
    region_codes = {r["region_code"] for r in REGIONS}
    rows = []
    for competitor in COMPETITORS:
        code = str(competitor["competitor_code"])
        website = "https://" + str(competitor["competitor_name"]).lower().replace(" ", "-") + ".example"
        carried = rng.random(len(products)) < float(competitor["coverage"])
        product_factor = rng.normal(1.0, 0.03, size=len(products))
        competitor_skus = rng.integers(100000, 999999, size=len(products))
        for region_code in competitor["regions"]:
            assert region_code in region_codes
            for p_idx, product in enumerate(products.itertuples(index=False)):
                if not carried[p_idx]:
                    continue
                competitor_sku = f"{code}-{competitor_skus[p_idx]}"
                for wednesday in wednesdays:
                    level = float(competitor["bias"]) * product_factor[p_idx] * rng.normal(1.0, 0.015)
                    if date(2025, 11, 26) <= wednesday <= date(2025, 12, 3):
                        level *= 0.88  # competitor holiday promotions
                    price = max(1.0, np.floor(product.estimated_price * level) - 0.01)
                    status = str(rng.choice(list(AVAILABILITY_VARIANTS), p=[0.85, 0.10, 0.05]))
                    variants, variant_weights = AVAILABILITY_VARIANTS[status]
                    observed_at = pd.Timestamp(wednesday) + pd.Timedelta(minutes=int(rng.integers(6 * 60, 20 * 60)))
                    rows.append(
                        {
                            "competitor_code": code,
                            "region_code": region_code,
                            "our_sku": product.sku,
                            "competitor_sku": competitor_sku,
                            "price_text": _price_text(price),
                            "currency": "USD",
                            "availability": str(rng.choice(variants, p=variant_weights)),
                            "source_url": f"{website}/p/{competitor_sku.lower()}",
                            "observed_at": observed_at.strftime("%Y-%m-%d %H:%M:%S"),
                        }
                    )
    frame = pd.DataFrame(rows)
    # Quirk: the feed re-delivers some observations unchanged after scraper retries.
    duplicates = frame.sample(frac=COMPETITOR_DUPLICATE_RATE, random_state=rng.integers(1 << 31))
    return pd.concat([frame, duplicates]).reset_index(drop=True)
