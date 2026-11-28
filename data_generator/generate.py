"""Write the synthetic source extracts to CSV.

One deterministic simulation covers 1 January 2025 to 31 January 2026. Two
deliveries are cut from it by event date:

* the initial extract (events up to 31 December 2025), written to ``data/raw``;
* the January 2026 incremental batch, written to ``data/raw/batches/2026-01``.

Usage (from the project root):
    python -m data_generator --out data/raw                    # initial extract
    python -m data_generator --out data/raw --batch 2026-01    # + incremental batch
    python -m data_generator --out /tmp/x --through 2026-01    # one cumulative extract

The same seed always produces byte-identical files.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from data_generator.pricing import PriceBook, PriceChange, plan_price_changes, price_change_records
from data_generator.products import generate_products
from data_generator.reference import (
    CREATED_AT,
    UPDATED_AT,
    generate_categories,
    generate_competitors,
    generate_customers,
    generate_promotions,
    generate_regions,
    generate_suppliers,
    generate_warehouses,
)
from data_generator.transactions import (
    SIM_END,
    SIM_START,
    generate_competitor_prices,
    generate_inventory_snapshots,
    generate_orders,
    generate_returns,
)

DEFAULT_SEED = 42
CUSTOMER_COUNT = 600

# Delivery periods. The initial extract covers 2025; each batch covers one month.
INITIAL_PERIOD = "2025-12"
PERIOD_END = {"2025-12": date(2025, 12, 31), "2026-01": date(2026, 1, 31)}
BATCHES = ("2026-01",)
BATCH_DIR = Path("batches")

# Files that change between deliveries. Reference files other than products are
# only in the initial extract; a batch re-sends the full product master.
BATCH_FILES = (
    "erp__products",
    "erp__price_changes",
    "erp__orders",
    "erp__order_lines",
    "erp__returns",
    "erp__inventory_snapshots",
    "pricefeed__competitor_prices",
)

# Independent random streams, so changing one extract does not reshuffle the others.
STREAMS = {"customers": 1, "suppliers": 2, "competitor_prices": 3, "price_changes": 4, "orders": 5, "returns": 6, "inventory": 7, "price_records": 8}


def _rng(seed: int, stream: str) -> np.random.Generator:
    return np.random.default_rng([seed, STREAMS[stream]])


@dataclass(frozen=True)
class Simulation:
    reference: dict[str, pd.DataFrame]
    products: pd.DataFrame
    changes: tuple[PriceChange, ...]
    book: PriceBook
    price_changes: pd.DataFrame
    orders: pd.DataFrame
    order_lines: pd.DataFrame
    returns: pd.DataFrame
    inventory: pd.DataFrame
    competitor_prices: pd.DataFrame


@lru_cache(maxsize=4)
def simulate(seed: int = DEFAULT_SEED) -> Simulation:
    """Run the whole horizon once per seed (cached: deliveries are cut from it)."""
    products = generate_products()
    customers = generate_customers(_rng(seed, "customers"), CUSTOMER_COUNT)
    competitor_prices = generate_competitor_prices(_rng(seed, "competitor_prices"), products)
    changes = plan_price_changes(_rng(seed, "price_changes"), products, competitor_prices)
    book = PriceBook(products, changes, SIM_START, SIM_END)
    orders, order_lines = generate_orders(_rng(seed, "orders"), products, customers, book)
    reference = {
        "erp__categories": generate_categories(),
        "erp__suppliers": generate_suppliers(_rng(seed, "suppliers")),
        "erp__regions": generate_regions(),
        "erp__warehouses": generate_warehouses(),
        "erp__promotions": generate_promotions(),
        "erp__customers": customers,
        "pricefeed__competitors": generate_competitors(),
    }
    return Simulation(
        reference=reference,
        products=products,
        changes=tuple(changes),
        book=book,
        price_changes=price_change_records(_rng(seed, "price_records"), changes, book),
        orders=orders,
        order_lines=order_lines,
        returns=generate_returns(_rng(seed, "returns"), orders, order_lines, products),
        inventory=generate_inventory_snapshots(_rng(seed, "inventory"), products),
        competitor_prices=competitor_prices,
    )


def _product_master(sim: Simulation, as_of: date) -> pd.DataFrame:
    """ERP product master as extracted on as_of: current list price and cost."""
    price, cost = sim.book.as_of(as_of)
    log = sim.price_changes
    real = (log["new_list_price"] != log["old_list_price"]) | (log["new_standard_cost"] != log["old_standard_cost"])
    last_change = log[real & _between(log["effective_date"], None, as_of)].groupby("product_sku")["changed_at"].max()
    master = sim.products.drop(columns=["estimated_cost", "estimated_price"]).assign(
        standard_cost=cost.round(2), list_price=price.round(2)
    )
    master = master[["product_id", "sku", "product_name", "brand", "category", "supplier_id", "standard_cost", "list_price", "demand_score", "is_active"]]
    return master.assign(created_at=CREATED_AT, updated_at=master["sku"].map(last_change).fillna(UPDATED_AT))


def _between(values: pd.Series, start: date | None, end: date) -> pd.Series:
    days = pd.to_datetime(values).dt.date
    mask = days <= end
    if start is not None:
        mask &= days >= start
    return mask


def _transactions(sim: Simulation, start: date | None, end: date) -> dict[str, pd.DataFrame]:
    orders = sim.orders[_between(sim.orders["order_ts"], start, end)]
    return {
        "erp__price_changes": sim.price_changes[_between(sim.price_changes["effective_date"], start, end)],
        "erp__orders": orders,
        "erp__order_lines": sim.order_lines[sim.order_lines["order_id"].isin(orders["order_id"])],
        "erp__returns": sim.returns[_between(sim.returns["return_ts"], start, end)],
        "erp__inventory_snapshots": sim.inventory[_between(sim.inventory["snapshot_date"], start, end)],
        "pricefeed__competitor_prices": sim.competitor_prices[_between(sim.competitor_prices["observed_at"], start, end)],
    }


def build_extracts(seed: int = DEFAULT_SEED, through: str = INITIAL_PERIOD) -> dict[str, pd.DataFrame]:
    """Return {file stem: DataFrame} for a full extract of every event up to `through`."""
    sim = simulate(seed)
    end = PERIOD_END[through]
    return {
        **sim.reference,
        "erp__products": _product_master(sim, end),
        **_transactions(sim, None, end),
    }


def build_batch(seed: int, batch: str) -> dict[str, pd.DataFrame]:
    """Return the incremental delivery for one month.

    Quirk: the extract window overlaps the previous delivery by one day, so the
    batch re-sends the last day of the previous period (orders, their lines and
    competitor observations). Loads must not duplicate them.
    """
    sim = simulate(seed)
    end = PERIOD_END[batch]
    start = date(end.year, end.month, 1)
    overlap_day = start - timedelta(days=1)
    frames = _transactions(sim, start, end)
    overlap_orders = sim.orders[_between(sim.orders["order_ts"], overlap_day, overlap_day)]
    resent_lines = sim.order_lines[sim.order_lines["order_id"].isin(overlap_orders["order_id"])].drop_duplicates("order_line_id").copy()
    resent_lines["extracted_at"] = (pd.Timestamp(end) + pd.Timedelta(days=1, hours=2)).strftime("%Y-%m-%d %H:%M:%S")
    overlap_obs = sim.competitor_prices[_between(sim.competitor_prices["observed_at"], overlap_day, overlap_day)]
    frames["erp__orders"] = pd.concat([overlap_orders, frames["erp__orders"]])
    frames["erp__order_lines"] = pd.concat([resent_lines, frames["erp__order_lines"]])
    frames["pricefeed__competitor_prices"] = pd.concat([overlap_obs, frames["pricefeed__competitor_prices"]])
    frames["erp__products"] = _product_master(sim, end)
    return {stem: frames[stem] for stem in BATCH_FILES}


def _write(frames: dict[str, pd.DataFrame], out_dir: Path) -> dict[str, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    for stem, frame in frames.items():
        path = out_dir / f"{stem}.csv"
        frame.to_csv(path, index=False, float_format="%.2f", lineterminator="\n")
        counts[path.name] = len(frame)
    return counts


def write_extracts(out_dir: Path, seed: int = DEFAULT_SEED, through: str = INITIAL_PERIOD) -> dict[str, int]:
    """Write a full extract to out_dir and return {file name: row count}."""
    return _write(build_extracts(seed, through), out_dir)


def write_batch(raw_dir: Path, batch: str, seed: int = DEFAULT_SEED) -> dict[str, int]:
    """Write one incremental batch to raw_dir/batches/<batch> and return {file name: row count}."""
    return _write(build_batch(seed, batch), raw_dir / BATCH_DIR / batch)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic Mercury source extracts.")
    parser.add_argument("--out", type=Path, default=Path("data/raw"), help="Output directory.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="Random seed.")
    parser.add_argument("--through", choices=sorted(PERIOD_END), default=INITIAL_PERIOD, help="Last month in the full extract.")
    parser.add_argument("--batch", choices=BATCHES, action="append", help="Also write this incremental batch.")
    args = parser.parse_args(argv)
    for name, rows in write_extracts(args.out, args.seed, args.through).items():
        print(f"{name:<38}{rows:>8,} rows")
    for batch in args.batch or ():
        print(f"\nbatch {batch} -> {args.out / BATCH_DIR / batch}")
        for name, rows in write_batch(args.out, batch, args.seed).items():
            print(f"{name:<38}{rows:>8,} rows")


if __name__ == "__main__":
    main()
