"""List-price change events and the price book that order lines are priced from.

The pricing team reacts to the competitor feed: products that sit well above the
market median get a cut towards it (COMPETITOR_MATCH), a few below-market
products are raised (MARKET_ALIGNMENT), some follow a supplier cost increase
(SUPPLIER_COST), and a handful of older models get a post-holiday clearance cut
in January 2026. Changes are scheduled in windows that keep 21 days on either
side clear of promotions, so before/after comparisons are not dominated by a
promotion. All of this is invented for demonstration.

Raw-extract quirks (handled in sql/staging/stg_erp__price_changes.sql):
  * change reasons arrive in mixed case with spaces ("competitor match ");
  * the ERP logs "no-op" re-saves where nothing changed (PRICE_REVIEW);
  * overlapping extract windows re-send a few change records a day later.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd

# Effective-date windows (inclusive). Each keeps +/-21 days free of promotions.
CHANGE_WINDOWS_2025: list[tuple[date, date]] = [
    (date(2025, 2, 3), date(2025, 2, 21)),
    (date(2025, 6, 9), date(2025, 7, 10)),
    (date(2025, 9, 22), date(2025, 11, 5)),
]
CLEARANCE_WINDOW: tuple[date, date] = (date(2026, 1, 12), date(2026, 1, 20))

# Price elasticity of demand used to shift product mix after a change (synthetic).
CATEGORY_ELASTICITY = {
    "Laptop": -1.6,
    "Smartphone": -1.4,
    "Tablet": -1.8,
    "Monitor": -2.0,
    "Headphones": -2.2,
    "Mouse": -1.5,
    "Keyboard": -1.5,
}

COMPETITOR_MATCH_PRODUCTS = 14
MARKET_ALIGNMENT_PRODUCTS = 6
SUPPLIER_COST_PRODUCTS = 5
CLEARANCE_PRODUCTS = 4
NO_OP_RECORDS = 4
RESENT_RECORDS = 3

_REASON_SPELLINGS = {
    "COMPETITOR_MATCH": ["COMPETITOR_MATCH", "competitor match", "Competitor_Match "],
    "MARKET_ALIGNMENT": ["MARKET_ALIGNMENT", "market alignment"],
    "SUPPLIER_COST": ["SUPPLIER_COST", "supplier cost "],
    "MARGIN_RECOVERY": ["MARGIN_RECOVERY", "margin recovery"],
    "CLEARANCE": ["CLEARANCE", "clearance"],
    "PRICE_REVIEW": ["PRICE_REVIEW", "price review"],
}


@dataclass(frozen=True)
class PriceChange:
    sku: str
    effective_date: date
    old_list_price: float
    new_list_price: float
    old_standard_cost: float
    new_standard_cost: float
    reason: str


def _round_down(value: float) -> float:
    """Retail price ending in .99 at or below value."""
    return float(math.floor(value)) - 0.01


def _round_up(value: float) -> float:
    """Retail price ending in .99 at or above value."""
    return float(math.ceil(value)) - 0.01


def _random_day(rng: np.random.Generator, window: tuple[date, date]) -> date:
    start, end = window
    return start + timedelta(days=int(rng.integers(0, (end - start).days + 1)))


def market_gap(products: pd.DataFrame, competitor_prices: pd.DataFrame) -> pd.Series:
    """Base list price vs. the competitor median in January 2025, by SKU (fraction)."""
    jan = competitor_prices[
        competitor_prices["observed_at"].str.startswith("2025-01")
        & ~competitor_prices["availability"].isin(["Out of Stock", "OOS"])
    ]
    parsed = jan["price_text"].str.replace("$", "", regex=False).str.replace(",", "", regex=False).astype(float)
    median = parsed.groupby(jan["our_sku"]).median()
    base = products.set_index("sku")["estimated_price"]
    return (base / median - 1).dropna()


def plan_price_changes(
    rng: np.random.Generator,
    products: pd.DataFrame,
    competitor_prices: pd.DataFrame,
) -> list[PriceChange]:
    """Return every real (non no-op) list-price change, ordered by date and SKU."""
    gap = market_gap(products, competitor_prices)
    by_sku = products.set_index("sku")
    state = {sku: (float(row.estimated_price), float(row.estimated_cost)) for sku, row in by_sku.iterrows()}
    changes: list[PriceChange] = []

    def apply(sku: str, day: date, price: float, cost: float, reason: str) -> None:
        old_price, old_cost = state[sku]
        price = round(max(price, cost * 1.12), 2)
        changes.append(PriceChange(sku, day, old_price, price, old_cost, round(cost, 2), reason))
        state[sku] = (price, round(cost, 2))

    # Cuts: the products furthest above the market, towards the median.
    above = gap[gap > 0.03].sort_values(ascending=False).index[:COMPETITOR_MATCH_PRODUCTS]
    for sku in above:
        windows = list(range(len(CHANGE_WINDOWS_2025)))
        first = int(rng.choice(windows[:2]))
        median = state[sku][0] / (1 + gap[sku])
        apply(sku, _random_day(rng, CHANGE_WINDOWS_2025[first]), _round_down(median * rng.uniform(1.0, 1.015)), state[sku][1], "COMPETITOR_MATCH")
        later = windows[first + 1 :]
        if later and rng.random() < 0.55:
            second = int(rng.choice(later))
            price, cost = state[sku]
            if rng.random() < 0.5:
                apply(sku, _random_day(rng, CHANGE_WINDOWS_2025[second]), _round_down(price * rng.uniform(0.96, 0.98)), cost, "COMPETITOR_MATCH")
            else:
                apply(sku, _random_day(rng, CHANGE_WINDOWS_2025[second]), _round_up(price * rng.uniform(1.02, 1.03)), cost, "MARGIN_RECOVERY")
            if second + 1 < len(CHANGE_WINDOWS_2025) and rng.random() < 0.4:
                price, cost = state[sku]
                apply(sku, _random_day(rng, CHANGE_WINDOWS_2025[second + 1]), _round_down(price * rng.uniform(0.95, 0.98)), cost, "COMPETITOR_MATCH")

    # Increases where we are under the market.
    below = [sku for sku in gap[gap < 0.0].index if sku not in above]
    for sku in rng.choice(below, size=min(MARKET_ALIGNMENT_PRODUCTS, len(below)), replace=False):
        window = CHANGE_WINDOWS_2025[int(rng.integers(0, len(CHANGE_WINDOWS_2025)))]
        price, cost = state[str(sku)]
        apply(str(sku), _random_day(rng, window), _round_up(price * rng.uniform(1.03, 1.05)), cost, "MARKET_ALIGNMENT")

    # Supplier cost increases passed on to the list price.
    touched = {c.sku for c in changes}
    others = [sku for sku in by_sku.index if sku not in touched]
    for sku in rng.choice(others, size=SUPPLIER_COST_PRODUCTS, replace=False):
        window = CHANGE_WINDOWS_2025[int(rng.integers(1, len(CHANGE_WINDOWS_2025)))]
        price, cost = state[str(sku)]
        apply(str(sku), _random_day(rng, window), _round_up(price * rng.uniform(1.03, 1.06)), cost * rng.uniform(1.04, 1.06), "SUPPLIER_COST")

    # January 2026: post-holiday clearance on a few products (delivered in the incremental batch).
    for sku in rng.choice(list(by_sku.index), size=CLEARANCE_PRODUCTS, replace=False):
        price, cost = state[str(sku)]
        apply(str(sku), _random_day(rng, CLEARANCE_WINDOW), _round_down(price * rng.uniform(0.92, 0.96)), cost, "CLEARANCE")

    return sorted(changes, key=lambda c: (c.effective_date, c.sku))


class PriceBook:
    """List price and standard cost of every product on every day."""

    def __init__(self, products: pd.DataFrame, changes: list[PriceChange], start: date, end: date) -> None:
        self.start = start
        self.skus = list(products["sku"])
        index = {sku: i for i, sku in enumerate(self.skus)}
        days = (end - start).days + 1
        self.price = np.tile(products["estimated_price"].to_numpy(dtype=float), (days, 1))
        self.cost = np.tile(products["estimated_cost"].to_numpy(dtype=float), (days, 1))
        for change in changes:
            offset = max(0, (change.effective_date - start).days)
            self.price[offset:, index[change.sku]] = change.new_list_price
            self.cost[offset:, index[change.sku]] = change.new_standard_cost
        self.base_price = products["estimated_price"].to_numpy(dtype=float)
        self.elasticity = products["category"].map(CATEGORY_ELASTICITY).to_numpy(dtype=float)

    def row(self, day: date) -> int:
        return (day - self.start).days

    def list_price(self, day: date, product_idx: int) -> float:
        return float(self.price[self.row(day), product_idx])

    def standard_cost(self, day: date, product_idx: int) -> float:
        return float(self.cost[self.row(day), product_idx])

    def demand_multiplier(self, day: date) -> np.ndarray:
        """Constant-elasticity demand shift relative to each product's base price."""
        return (self.price[self.row(day)] / self.base_price) ** self.elasticity

    def as_of(self, day: date) -> tuple[np.ndarray, np.ndarray]:
        return self.price[self.row(day)], self.cost[self.row(day)]


def price_change_records(
    rng: np.random.Generator,
    changes: list[PriceChange],
    book: PriceBook,
) -> pd.DataFrame:
    """Raw ERP change log rows: real changes plus no-op re-saves and re-sent rows."""
    events = [(c.effective_date, c.sku, c) for c in changes]
    # No-op re-saves on 2025 dates: the ERP logs a review that kept price and cost.
    for _ in range(NO_OP_RECORDS):
        day = date(2025, 3, 1) + timedelta(days=int(rng.integers(0, 240)))
        idx = int(rng.integers(0, len(book.skus)))
        price, cost = book.list_price(day, idx), book.standard_cost(day, idx)
        sku = book.skus[idx]
        if any(c.sku == sku and c.effective_date == day for c in changes):
            continue
        events.append((day, sku, PriceChange(sku, day, price, price, cost, cost, "PRICE_REVIEW")))
    events.sort(key=lambda e: (e[0], e[1]))

    rows = []
    for number, (day, sku, change) in enumerate(events, start=1):
        changed_at = pd.Timestamp(day) - pd.Timedelta(days=int(rng.integers(2, 7))) + pd.Timedelta(minutes=int(rng.integers(9 * 60, 17 * 60)))
        extracted_at = changed_at.normalize() + pd.Timedelta(days=1, hours=2)
        spellings = _REASON_SPELLINGS[change.reason]
        rows.append(
            {
                "price_change_id": f"PC-{number:05d}",
                "product_sku": sku,
                "effective_date": day.isoformat(),
                "old_list_price": change.old_list_price,
                "new_list_price": change.new_list_price,
                "old_standard_cost": change.old_standard_cost,
                "new_standard_cost": change.new_standard_cost,
                "change_reason": str(rng.choice(spellings)),
                "changed_at": changed_at.strftime("%Y-%m-%d %H:%M:%S"),
                "extracted_at": extracted_at.strftime("%Y-%m-%d %H:%M:%S"),
            }
        )
    frame = pd.DataFrame(rows)
    resent = frame.sample(n=RESENT_RECORDS, random_state=rng.integers(1 << 31)).copy()
    resent["extracted_at"] = (pd.to_datetime(resent["extracted_at"]) + pd.Timedelta(days=1)).dt.strftime("%Y-%m-%d %H:%M:%S")
    return pd.concat([frame, resent]).sort_values(["price_change_id", "extracted_at"], kind="stable").reset_index(drop=True)
