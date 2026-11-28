"""Write every synthetic source extract to CSV.

Usage (from the project root):
    python -m data_generator --out data/raw --seed 42

The same seed always produces byte-identical files.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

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
    generate_competitor_prices,
    generate_inventory_snapshots,
    generate_orders,
    generate_returns,
)

DEFAULT_SEED = 42
CUSTOMER_COUNT = 600


def build_extracts(seed: int = DEFAULT_SEED) -> dict[str, pd.DataFrame]:
    """Return {file stem: DataFrame} for every raw extract."""
    rng = np.random.default_rng(seed)
    products = generate_products()
    customers = generate_customers(rng, CUSTOMER_COUNT)
    orders, order_lines = generate_orders(rng, products, customers)
    raw_products = products.rename(
        columns={"estimated_cost": "standard_cost", "estimated_price": "list_price"}
    ).assign(created_at=CREATED_AT, updated_at=UPDATED_AT)
    return {
        "erp__categories": generate_categories(),
        "erp__suppliers": generate_suppliers(rng),
        "erp__regions": generate_regions(),
        "erp__warehouses": generate_warehouses(),
        "erp__promotions": generate_promotions(),
        "erp__customers": customers,
        "erp__products": raw_products,
        "erp__orders": orders,
        "erp__order_lines": order_lines,
        "erp__returns": generate_returns(rng, orders, order_lines, products),
        "erp__inventory_snapshots": generate_inventory_snapshots(rng, products),
        "pricefeed__competitors": generate_competitors(),
        "pricefeed__competitor_prices": generate_competitor_prices(rng, products),
    }


def write_extracts(out_dir: Path, seed: int = DEFAULT_SEED) -> dict[str, int]:
    """Write CSVs to out_dir and return {file name: row count}."""
    out_dir.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    for stem, frame in build_extracts(seed).items():
        path = out_dir / f"{stem}.csv"
        frame.to_csv(path, index=False, float_format="%.2f", lineterminator="\n")
        counts[path.name] = len(frame)
    return counts


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic Mercury source extracts.")
    parser.add_argument("--out", type=Path, default=Path("data/raw"), help="Output directory.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="Random seed.")
    args = parser.parse_args(argv)
    for name, rows in write_extracts(args.out, args.seed).items():
        print(f"{name:<38}{rows:>8,} rows")


if __name__ == "__main__":
    main()
