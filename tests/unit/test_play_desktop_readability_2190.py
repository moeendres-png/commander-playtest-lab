"""SYNTHETIC seeded browser checks for the dense desktop PLAY table at #2190."""

from __future__ import annotations

from typing import cast

import pytest

from tests.unit.test_play_animation_pipeline_1937 import STATIC_DIR, _drive


@pytest.fixture(scope="module")
def layouts() -> dict[str, dict[str, object]]:
    return cast(dict[str, dict[str, object]], _drive(STATIC_DIR, "desktop_readability_2190.js"))


@pytest.mark.parametrize("seats", [5, 6])
@pytest.mark.parametrize("width", [1920, 2560])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_wide_table_exposes_live_stack_and_readable_seats(
    layouts: dict[str, dict[str, object]], seats: int, width: int, theme: str
) -> None:
    result = layouts[f"{seats}x{width}-{theme}"]
    assert result["documentWidth"] == width
    assert result["colorScheme"] == theme
    assert result["sourceOrder"] and result["visualOrder"], result
    assert result["stackInInitialRail"], (
        f"top stack name starts at y={result['stackTop']}; rail ends at y={result['railBottom']}"
    )
    assert result["stackName"] == "Burnout Bolt"
    assert result["names"] == [f"Seat {i + 1}" for i in range(seats)]
    assert result["life"] == (
        ["31", "19", "8", "0", "33"] if seats == 5 else ["31", "19", "8", "25", "0", "12"]
    )
    chips = cast(list[str], result["chips"])
    assert [title.split()[0] for title in chips] == ["16/21", "3/21", "7/21"] + (
        ["21/21"] if seats == 6 else []
    )
    name_floor, life_floor = (16, 34) if width == 2560 else (14, 30)
    assert min(cast(list[float], result["namePx"])) >= name_floor
    assert min(cast(list[float], result["lifePx"])) >= life_floor
    assert result["offscreen"] == []
    assert result["passHits"] == ["pass-once", "pass-continue", "pass-to-my-turn"]
    assert result["selectedLog"] and result["selectedStack"]
    first, shorter, restored = cast(list[list[int]], result["fixedWidthResize"])
    # A tile takes its size from the height of the window: readable at any height, the same again after.
    assert first[0] >= 100 and first[1] > 0
    assert 80 <= shorter[0] < first[0] and shorter[1:] == first[1:]
    assert first == restored


@pytest.mark.parametrize("seats", [5, 6])
@pytest.mark.parametrize("width", [390, 1100])
def test_desktop_seat_scaling_does_not_spill_into_narrow_layout(
    layouts: dict[str, dict[str, object]], seats: int, width: int
) -> None:
    result = layouts[f"{seats}x{width}-light"]
    assert result["names"] == [f"Seat {i + 1}" for i in range(seats)]
    assert result["namePx"] == [12] * seats
    assert min(cast(list[float], result["lifePx"])) == 26
    # The independent #2169 fix can remove pre-existing 1100px document overflow.
    # Preserve the table geometry and assert no root overflow only at 390px.
    assert result["tableWidth"] == (390 if width == 390 else 804)
    if width == 390:
        assert result["documentWidth"] == width
