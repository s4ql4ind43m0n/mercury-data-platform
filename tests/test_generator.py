"""The synthetic data generator is deterministic and contains no real contact data."""

from __future__ import annotations

import hashlib

import pandas as pd

from data_generator.generate import build_extracts, write_extracts


def _digest(directory) -> dict[str, str]:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(directory.glob("*.csv"))}


def test_same_seed_gives_identical_files(tmp_path) -> None:
    write_extracts(tmp_path / "a", seed=7)
    write_extracts(tmp_path / "b", seed=7)
    assert _digest(tmp_path / "a") == _digest(tmp_path / "b")


def test_different_seed_changes_transactions(tmp_path) -> None:
    write_extracts(tmp_path / "a", seed=7)
    write_extracts(tmp_path / "b", seed=8)
    a, b = _digest(tmp_path / "a"), _digest(tmp_path / "b")
    assert a["erp__order_lines.csv"] != b["erp__order_lines.csv"]
    assert a["erp__products.csv"] == b["erp__products.csv"]  # the catalog is static


def test_contact_and_web_addresses_use_reserved_example_domain() -> None:
    extracts = build_extracts(seed=1)
    emails = extracts["erp__suppliers"]["contact_email"]
    assert emails.str.endswith(".example").all()
    urls = pd.concat(
        [extracts["pricefeed__competitors"]["website_url"], extracts["pricefeed__competitor_prices"]["source_url"]]
    )
    assert urls.str.match(r"^https://[a-z-]+\.example(/|$)").all()


def test_catalog_has_unique_skus() -> None:
    products = build_extracts(seed=1)["erp__products"]
    assert products["sku"].is_unique
    assert len(products) == 63
