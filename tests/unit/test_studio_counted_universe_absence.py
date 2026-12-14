"""Known absence requires an actually counted decklist universe and a valid observation."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from commander_lab.studio import StudioStore, strength, universe_choice
from tests.unit.test_studio_builder import _fill
from tests.unit.test_studio_counted_universe import (
    _compute,
    _import_counted,
    _rows,
    _write_counted,
)
from tests.unit.test_studio_strength import COMMANDER, _by_name, _component, _write_signals


@pytest.fixture
def store(tmp_path: Path) -> Iterator[StudioStore]:
    opened = StudioStore.open(tmp_path / "studio")
    try:
        _fill(opened, tmp_path)
        _write_signals(tmp_path / "signals")
        yield opened
    finally:
        opened.close()


@pytest.mark.parametrize(
    ("numerator", "denominator", "value"),
    [
        (None, 200, None),
        (0, 100, 0.0),
        (0, 200, 0.15),
        (0, 200, 1e-9),
        (0, 200, -1e-9),
        (-1, 200, -0.005),
        (201, 200, 1.005),
        (0, 201, 0.0),
        (150, 400, 0.375),
        (150, "not_numeric", 0.75),
        (150, 200, "not_numeric"),
    ],
)
def test_incomplete_stored_row_is_unknown_not_counted_absence(
    store: StudioStore,
    tmp_path: Path,
    numerator: int | None,
    denominator: int | str,
    value: float | str | None,
) -> None:
    rows = _rows("edhrec", 3, 200, {"Filler 01": 150, "Filler 02": 20})
    _import_counted(store, _write_counted(tmp_path / "counted", rows))
    # Simulate incomplete legacy storage after a valid snapshot was imported. The
    # whole-snapshot import already rejects bad input, but the read path must fail closed too.
    store.connection.execute(
        "UPDATE card_signal SET numerator = ?, denominator = ?, value = ? "
        "WHERE commander_name = ? AND signal = ? AND card_name = ?",
        (numerator, denominator, value, COMMANDER, "decklist_universe:edhrec:3", "Filler 01"),
    )
    store.connection.commit()
    assert universe_choice.counted_universes(store, COMMANDER)[0]["denominator"] == 200
    output = _by_name(_compute(store, universe_source="counted:edhrec:3"))
    incomplete = _component(output["Filler 01"], "deck_universe")
    unaffected = _component(output["Filler 02"], "deck_universe")
    absent = _component(output["Filler 20"], "deck_universe")
    assert incomplete["status"] == strength.NO_VALUE
    assert incomplete["numerator"] is None
    assert unaffected["status"] == strength.PRESENT and unaffected["numerator"] == 20
    assert (absent["status"], absent["numerator"], absent["denominator"]) == (
        strength.ZERO_COUNT,
        0,
        200,
    )


@pytest.mark.parametrize("numerator", [None, 0, 199])
def test_universe_with_broken_commander_anchor_cannot_supply_a_zero(
    store: StudioStore, tmp_path: Path, numerator: int | None
) -> None:
    rows = _rows("edhrec", 3, 200, {"Filler 01": 150, "Filler 02": 20})
    _import_counted(store, _write_counted(tmp_path / "counted", rows))
    store.connection.execute(
        "UPDATE card_signal SET numerator = ? WHERE commander_name = ? AND signal = ? "
        "AND card_name = ?",
        (numerator, COMMANDER, "decklist_universe:edhrec:3", COMMANDER),
    )
    store.connection.commit()
    assert universe_choice.counted_universes(store, COMMANDER) == []
    result = _compute(store, universe_source="counted:edhrec:3")
    card = _component(_by_name(result)["Filler 20"], "deck_universe")
    assert result["universe_choice"]["kind"] == universe_choice.KIND_NONE
    assert card["numerator"] is None
    assert card["status"] != strength.ZERO_COUNT
