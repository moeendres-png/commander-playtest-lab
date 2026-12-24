"""A second Scryfall price import keeps what the price guide said about unchanged printings
(Refs #2548). All cards and amounts are synthetic."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from commander_lab.studio import DataClass, StudioStore, tam_prices

ORACLE_A = "11111111-1111-4111-8111-111111111111"
ORACLE_B = "11111111-1111-4111-8111-111111111112"
# Cardmarket product -> (oracle, printing id, name, collector number)
PRINTINGS = {
    7: (ORACLE_A, "22222222-2222-4222-8222-222222222227", "Card A", "1"),
    9: (ORACLE_A, "22222222-2222-4222-8222-222222222229", "Card A", "3"),
    8: (ORACLE_B, "22222222-2222-4222-8222-222222222228", "Card B", "2"),
}


def _bulk(folder: Path, products: list[int], **renumbered: str) -> Path:
    cards = [
        {
            "oracle_id": oracle,
            "id": printing,
            "name": name,
            "set": "abc",
            "collector_number": renumbered.get(f"p{product}", number),
            "cardmarket_id": product,
            "layout": "normal",
            "prices": {"eur": "5.00"},
        }
        for product, (oracle, printing, name, number) in PRINTINGS.items()
        if product in products
    ]
    path = folder / "default-cards-20261220.json"
    path.write_text("[\n" + ",\n".join(map(json.dumps, cards)) + "\n]\n", encoding="utf-8")
    return path


def _store(folder: Path, *, names: bool) -> StudioStore:
    store = StudioStore.open(folder / "studio")
    source = store.register_source(
        data_class=DataClass.ORIGINAL_SOURCE,
        title="x",
        sha256="a" * 64,
        snapshot_date="2026-11-10",
    )
    with store.connection as db:
        for oracle, printing, name in (
            (ORACLE_A, PRINTINGS[7][1], "Card A"),
            (ORACLE_B, PRINTINGS[8][1], "Card B"),
        ):
            db.execute(
                "INSERT INTO scryfall_card VALUES (?,?,?,?,'normal','{2}{U}',3,'Enchantment','',"
                "'U','legal',10,'[]','[]',NULL,NULL,0,'2020-01-01',NULL,NULL,?,NULL,NULL,NULL)",
                (oracle, printing, name, name, source),
            )
    guide = folder / "price_guide_1.json"
    rows = [
        {"idProduct": 7, "low": 0.5, "trend": 5.0},
        {"idProduct": 9, "low": 0.2, "trend": 2.0},
        {"idProduct": 8, "trend": 3.0},
    ]
    guide.write_text(
        json.dumps({"createdAt": "2026-12-20T00:00:00", "priceGuides": rows}), encoding="utf-8"
    )
    products = folder / "products.json"
    listed = [{"idProduct": p, "name": PRINTINGS[p][2]} for p in PRINTINGS]
    products.write_text(json.dumps({"products": listed}), encoding="utf-8")
    tam_prices.import_scryfall_prices(store, _bulk(folder, [7, 8, 9]))
    tam_prices.import_cardmarket_priceguide(store, guide, products_path=products if names else None)
    return store


def _state(store: StudioStore) -> dict[str, object]:
    snapshot = store.connection.execute(
        "SELECT printings_known, printings_matched, cards_with_value "
        "FROM tam_cardmarket_guide_snapshot"
    ).fetchone()
    return {
        "a": tam_prices._guide(store, ORACLE_A),
        "b": tam_prices._guide(store, ORACLE_B),
        "counts": tuple(snapshot),
    }


@pytest.mark.parametrize("names", [True, False], ids=["name-check", "no-names"])
def test_the_same_printings_keep_every_guide_value(tmp_path: Path, names: bool) -> None:
    store = _store(tmp_path, names=names)
    before = _state(store)
    tam_prices.import_scryfall_prices(store, _bulk(tmp_path, [7, 8, 9]))
    assert _state(store) == before
    assert before["counts"] == (3, 3, 2)


@pytest.mark.parametrize("names", [True, False], ids=["name-check", "no-names"])
def test_a_card_without_any_printing_left_has_no_guide_value(tmp_path: Path, names: bool) -> None:
    store = _store(tmp_path, names=names)
    before = _state(store)
    tam_prices.import_scryfall_prices(store, _bulk(tmp_path, [7, 9]))
    after = _state(store)
    assert after["a"] == before["a"]
    assert after["b"] is None
    assert after["counts"] == (2, 2, 1)


@pytest.mark.parametrize(
    ("renumbered", "products"),
    [({}, [7, 8]), ({"p9": "99"}, [7, 8, 9])],
    ids=["vanished", "changed"],
)
def test_a_vanished_printing_takes_its_own_values_with_it(
    tmp_path: Path, renumbered: dict[str, str], products: list[int]
) -> None:
    store = _store(tmp_path, names=True)
    tam_prices.import_scryfall_prices(store, _bulk(tmp_path, products, **renumbered))
    after = _state(store)
    guide = after["a"]
    assert isinstance(guide, dict)
    # the lowest "low" came from that printing and no other low is stored: unknown, never 0
    assert guide["low_cents"] is None
    assert guide["trend_cents"] == 500
    assert after["counts"] == (len(products), 2, 2)


def test_without_names_a_vanished_printing_leaves_the_trend_unknown(tmp_path: Path) -> None:
    store = _store(tmp_path, names=False)
    tam_prices.import_scryfall_prices(store, _bulk(tmp_path, [7, 8]))
    after = _state(store)
    assert after["a"] is None
    assert after["counts"] == (2, 2, 1)
