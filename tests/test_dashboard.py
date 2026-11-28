"""The static dashboard builds from the warehouse, shows warehouse numbers and is self-contained."""

from __future__ import annotations

import re

import duckdb
import pytest

from etl.checks import run_checks
from etl.dashboard import PAGES, build_site, money_short
from tests.conftest import scalar


@pytest.fixture(scope="module")
def site(incremental_build, tmp_path_factory):
    out = tmp_path_factory.mktemp("site")
    build_site(incremental_build.db_path, out, junit_path=None)
    return out


@pytest.mark.parametrize("db", ["full", "incremental"])
def test_publish_time_checks_pass(con, inc_con, db: str) -> None:
    results = run_checks(con if db == "full" else inc_con)
    assert results and all(r.passed for r in results), [r.check.name for r in results if not r.passed]


def test_every_page_is_written_and_linked(site) -> None:
    for name, _ in PAGES:
        text = (site / name).read_text()
        assert text.startswith("<!doctype html>")
        for other, _ in PAGES:
            assert f'href="{other}"' in text


def test_pages_are_self_contained(site) -> None:
    """No scripts and no external assets: the only absolute URL is the repository link."""
    for name, _ in PAGES:
        text = (site / name).read_text()
        assert "<script" not in text
        urls = set(re.findall(r'(?:src|href)="(https?://[^"]+)"', text))
        assert urls <= {"https://github.com/s4ql4ind43m0n/mercury-data-platform"}, urls


def test_headline_numbers_come_from_the_warehouse(site, inc_con) -> None:
    index = (site / "index.html").read_text()
    revenue = scalar(inc_con, "SELECT SUM(quantity_sold * unit_price - discount_amount) FROM fact_sales")
    orders = scalar(inc_con, "SELECT COUNT(DISTINCT order_id) FROM fact_sales")
    assert money_short(revenue) in index
    assert f"{orders:,} orders" in index
    pricing = (site / "pricing.html").read_text()
    above = scalar(inc_con, "SELECT COUNT(*) FROM pricing_competitor_price_gap WHERE price_position = 'ABOVE_MARKET'")
    assert f'Above market now</div><div class="value">{above}<' in pricing
    impact_rows = scalar(inc_con, "SELECT COUNT(*) FROM pricing_price_change_impact")
    assert pricing.count("divcell") >= impact_rows


def test_quality_page_lists_both_loads(site, incremental_build) -> None:
    quality = (site / "quality.html").read_text()
    assert "2025-12 (full)" in quality and "2026-01 (incremental)" in quality
    con = duckdb.connect(str(incremental_build.db_path), read_only=True)
    try:
        rows = scalar(con, "SELECT COUNT(*) FROM etl_load_state")
    finally:
        con.close()
    assert quality.count("<td>2025-12</td>") + quality.count("<td>2026-01</td>") == rows
