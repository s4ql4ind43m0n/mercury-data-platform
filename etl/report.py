"""Print the analytics views from a built Mercury database.

Usage (from the project root, after `make pipeline`):
    python -m etl.report                  # every view, first 12 rows each
    python -m etl.report --view pricing_competitor_price_gap --limit 5
    python -m etl.report --markdown       # Markdown tables (used for the README)
"""

from __future__ import annotations

import argparse
from decimal import Decimal
from pathlib import Path

import duckdb

from config.constants import ANALYTICS_MODELS
from config.settings import get_settings


def _format(value: object, column: str = "") -> str:
    if value is None:
        return ""
    if isinstance(value, (float, Decimal)):
        return f"{value:,.2f}"
    if isinstance(value, int) and not isinstance(value, bool):
        # Years, month numbers and keys read better without thousands separators.
        if any(part in column for part in ("year", "number", "_key", "_id")):
            return str(value)
        return f"{value:,}"
    return str(value)


def render(columns: list[str], rows: list[tuple], markdown: bool) -> str:
    cells = [[_format(v, c) for v, c in zip(row, columns, strict=True)] for row in rows]
    if markdown:
        lines = ["| " + " | ".join(columns) + " |", "|" + "|".join(" --- " for _ in columns) + "|"]
        lines += ["| " + " | ".join(row) + " |" for row in cells]
        return "\n".join(lines)
    widths = [max(len(c), *(len(r[i]) for r in cells)) if cells else len(c) for i, c in enumerate(columns)]
    header = "  ".join(c.ljust(w) for c, w in zip(columns, widths, strict=True))
    body = ["  ".join(v.rjust(w) for v, w in zip(row, widths, strict=True)) for row in cells]
    return "\n".join([header, "  ".join("-" * w for w in widths), *body])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Show Mercury analytics views.")
    parser.add_argument("--db", type=Path, default=get_settings().duckdb_path)
    parser.add_argument("--view", choices=ANALYTICS_MODELS, action="append")
    parser.add_argument("--limit", type=int, default=12)
    parser.add_argument("--markdown", action="store_true")
    args = parser.parse_args(argv)

    con = duckdb.connect(str(args.db), read_only=True)
    try:
        for view in args.view or ANALYTICS_MODELS:
            result = con.execute(f"SELECT * FROM {view} LIMIT {int(args.limit)}")
            columns = [d[0] for d in result.description]
            print(f"\n## {view}\n")
            print(render(columns, result.fetchall(), args.markdown))
    finally:
        con.close()


if __name__ == "__main__":
    main()
