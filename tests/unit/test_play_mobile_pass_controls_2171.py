"""SYNTHETIC native Chromium evidence for the mobile PLAY pass controls (#2171)."""

from typing import TypedDict, cast

import pytest

from tests.unit.test_play_animation_pipeline_1937 import STATIC_DIR, _drive


class _ViewportResult(TypedDict):
    seats: int
    width: int
    pointer: int
    touch: int
    tab: int
    deliberatePasses: int


@pytest.mark.parametrize("seats", [5, 6])
@pytest.mark.parametrize("width", [390, 999, 1000, 1001, 1100, 1440])
def test_native_mobile_pass_controls_clear_the_board_bar(
    monkeypatch: pytest.MonkeyPatch, seats: int, width: int
) -> None:
    monkeypatch.setenv("PLAY_2171_WIDTH", str(width))
    monkeypatch.setenv("PLAY_2171_SEATS", str(seats))
    result = _drive(STATIC_DIR, "mobile_pass_controls_2171.js")
    (case,) = cast(list[_ViewportResult], result["cases"])
    assert (case["seats"], case["width"]) == (seats, width)
    assert case["pointer"] == case["tab"] == 3
    assert case["touch"] == (3 if width == 390 else 0)
    assert case["deliberatePasses"] == (1 if width == 390 else 0)


def test_a_phone_on_its_side_reaches_the_table_and_every_answer() -> None:
    result = _drive(STATIC_DIR, "phone_landscape.js")
    assert result["cases"] == ["390x844", "844x390", "740x360", "667x375", "932x430"]
