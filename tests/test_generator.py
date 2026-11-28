"""The synthetic data generator is deterministic and contains no real contact data."""

from __future__ import annotations

import hashlib

import pandas as pd

from data_generator.generate import BATCH_FILES, build_batch, build_extracts, simulate, write_extracts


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
    assert a["erp__categories.csv"] == b["erp__categories.csv"]  # reference data is static


def test_catalog_identity_is_static_across_seeds() -> None:
    # Prices move with the seed (price changes react to the competitor feed); the catalog does not.
    columns = ["product_id", "sku", "product_name", "brand", "category", "supplier_id", "created_at"]
    a = build_extracts(seed=7)["erp__products"][columns]
    b = build_extracts(seed=8)["erp__products"][columns]
    pd.testing.assert_frame_equal(a, b)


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


def test_initial_extract_plus_batch_covers_the_cumulative_extract() -> None:
    """Every transactional row of the cumulative extract is in exactly one delivery."""
    initial = build_extracts(seed=3)
    batch = build_batch(seed=3, batch="2026-01")
    cumulative = build_extracts(seed=3, through="2026-01")
    keys = {
        "erp__orders": ["order_id"],
        "erp__order_lines": ["order_line_id", "extracted_at"],
        "erp__returns": ["return_id"],
        "erp__inventory_snapshots": ["snapshot_date", "warehouse_code", "product_sku"],
        "erp__price_changes": ["price_change_id", "extracted_at"],
    }
    for stem, key in keys.items():
        delivered = pd.concat([initial[stem], batch[stem]]).drop_duplicates(key)
        # the batch may re-send rows of the previous delivery (overlap), never invent new ones
        assert len(delivered) >= len(cumulative[stem]), stem
        assert set(map(tuple, cumulative[stem][key].astype(str).values)) <= set(map(tuple, delivered[key].astype(str).values)), stem
    assert set(batch) == set(BATCH_FILES)


def test_batch_overlaps_the_previous_delivery_by_one_day() -> None:
    batch = build_batch(seed=3, batch="2026-01")
    assert batch["erp__orders"]["order_ts"].str.startswith("2025-12-31").any()
    assert batch["pricefeed__competitor_prices"]["observed_at"].str.startswith("2025-12-31").any()
    assert not batch["erp__orders"]["order_ts"].str.startswith("2025-12-30").any()


def test_order_lines_are_priced_from_the_price_book() -> None:
    sim = simulate(42)
    lines = sim.order_lines.drop_duplicates("order_line_id").merge(sim.orders[["order_id", "order_ts"]], on="order_id")
    index = {sku: i for i, sku in enumerate(sim.book.skus)}
    expected = [
        sim.book.list_price(pd.Timestamp(ts).date(), index[sku])
        for ts, sku in zip(lines["order_ts"], lines["product_sku"], strict=True)
    ]
    assert (lines["unit_price"].to_numpy() == pd.Series(expected).to_numpy()).all()


def test_price_change_extract_has_its_documented_quirks() -> None:
    changes = build_extracts(seed=42)["erp__price_changes"]
    assert changes["price_change_id"].duplicated().any(), "re-sent records"
    no_op = (changes["old_list_price"] == changes["new_list_price"]) & (changes["old_standard_cost"] == changes["new_standard_cost"])
    assert no_op.any(), "no-op re-saves"
    assert (changes["change_reason"] != changes["change_reason"].str.strip().str.upper()).any(), "messy reasons"
    real = changes[~no_op].drop_duplicates("price_change_id")
    assert 20 <= real["product_sku"].nunique() <= 30
    assert real.groupby("product_sku").size().max() <= 3
