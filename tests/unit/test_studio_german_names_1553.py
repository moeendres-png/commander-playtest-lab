"""German printed card names in a pasted deck list (#1553)."""

from __future__ import annotations

import json
from pathlib import Path

from commander_lab.studio.german_names import load_german_names, read_german_names

CMD = ["Chulane, Teller of Tales"]
STATIC_DIR = Path(__file__).resolve().parents[2] / "src" / "commander_lab" / "studio" / "static"

# five German names of the checked-in print files -> Oracle id (read from the files)
FIVE = {
    "Verdammen": "377d31b5-0a48-4d5b-91bd-b5a62d4f7899",  # Condemn
    "Heilige Stärke": "9357de36-f8be-4f49-b2c8-9fe9eaf82b07",  # Holy Strength
    "Simic-Wachstumskammer": "046f5783-cc7b-416a-8cf6-2bcef9c2cc1a",
    "Rakdos-Gildeneingang": "361f534b-39d1-4421-b5a8-d3813c62f86d",
    "Finsterboggart": "9cc3b91b-ad70-4b01-b718-fda3819f84d0",  # Eclipsed Boggart
}
ZWANG = {
    "33d405ea-7a9a-4970-b70f-9c05d90dd6f0",  # Duress
    "68413337-ddb9-46f8-8c8e-f3d2d672c652",  # Coercion
}


def _row(oracle_id: str, name: str, german: list[str]) -> str:
    foreign = [{"language": "German", "name": n} for n in german]
    foreign.append({"language": "French", "name": "Autre"})
    return json.dumps({"oracle_id": oracle_id, "name": name, "foreign_names": foreign})


def test_five_german_names_resolve_to_their_oracle_id() -> None:
    names = load_german_names()
    assert len(FIVE) == 5
    for german, oracle_id in FIVE.items():
        assert names.oracle_ids(german) == {oracle_id}
        assert names.oracle_ids(german.upper()) == {oracle_id}  # case does not matter


def test_a_name_of_two_cards_returns_both() -> None:
    names = load_german_names()
    assert names.oracle_ids("Zwang") == ZWANG
    assert {names.oracle_name(i) for i in ZWANG} == {"Duress", "Coercion"}


def test_split_card_faces_resolve_to_the_card() -> None:
    names = load_german_names()
    assert names.oracle_ids("Abrieb") == names.oracle_ids("Abnutzung") != frozenset()


def test_every_card_of_the_collection_has_a_german_name() -> None:
    # 1.655 of 1.655 identities (data/research/deckbuilder_1655/README.md); an identity
    # without one would be unknown (None), never an empty list.
    names = load_german_names()
    assert names.card_count == 1655
    assert names.names_for("no-such-oracle-id") is None
    assert names.names_for(None) is None


def test_reader_orders_parts_numerically_and_skips_damage(tmp_path: Path) -> None:
    (tmp_path / "mtgjson_printings_1655_10.jsonl").write_text(
        _row("o2", "Two", ["Zwei"]) + "\n", encoding="utf-8"
    )
    (tmp_path / "mtgjson_printings_1655_2.jsonl").write_text(
        "not json\n" + _row("o1", "One", ["Eins", "Eins", "Ein"]) + "\n[1]\n", encoding="utf-8"
    )
    (tmp_path / "other.jsonl").write_text(_row("o3", "Three", ["Drei"]), encoding="utf-8")
    names = read_german_names(tmp_path)
    assert names.names == {"o1": ("Eins", "Ein"), "o2": ("Zwei",)}
    assert names.names_for("o3") is None
    assert read_german_names(tmp_path / "missing").card_count == 0


def test_unreadable_files_are_survived_and_reported_as_not_available(tmp_path: Path) -> None:
    (tmp_path / "mtgjson_printings_1655_1.jsonl").write_bytes(b"\xff\xfe\x00 not utf-8\n")
    names = read_german_names(tmp_path)
    assert names.card_count == 0 and names.available is False
    (tmp_path / "mtgjson_printings_1655_2.jsonl").write_text(
        _row("o1", "One", ["Eins"]) + "\n", encoding="utf-8"
    )
    assert read_german_names(tmp_path).available is True
    assert read_german_names(tmp_path / "missing").available is False


def test_names_are_matched_in_composed_form_and_case_folded(tmp_path: Path) -> None:
    (tmp_path / "mtgjson_printings_1655_1.jsonl").write_text(
        _row("o1", "Street", ["Straße"]) + "\n" + _row("o2", "Bear", ["Bär"]) + "\n",
        encoding="utf-8",
    )
    names = read_german_names(tmp_path)
    assert names.oracle_ids("STRASSE") == {"o1"}  # sharp s folds to ss
    assert names.oracle_ids("straße") == {"o1"}
    assert names.oracle_ids("Ba\u0308r") == {"o2"}  # decomposed umlaut
    assert names.oracle_ids("  bär  ") == {"o2"}


def test_real_names_with_sharp_s_are_found_by_their_ss_spelling() -> None:
    names = load_german_names()
    sharp = [n for ns in names.names.values() for n in ns if "ß" in n]
    assert len(sharp) > 0
    for name in sharp[:10]:
        assert names.oracle_ids(name.replace("ß", "ss")) == names.oracle_ids(name) != frozenset()
