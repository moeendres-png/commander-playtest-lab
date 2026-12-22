"""SYNTHETIC native Chromium checks for the fixed desktop PLAY overview."""

from tests.unit.test_play_animation_pipeline_1937 import STATIC_DIR, _drive


def test_native_fixed_overview_preserves_live_play_and_the_narrow_fallback() -> None:
    result = _drive(STATIC_DIR, "fixed_overview_2194.js")
    assert result["cases"] == [
        f"{seats}-seats-{width}x{height}-{theme}"
        for seats in (5, 6)
        for width, height in (
            (1920, 1080),
            (2560, 1440),
            (1536, 864),
            (1280, 720),
            (2048, 1152),
            (1707, 960),
            (1100, 800),
            (999, 800),
        )
        for theme in (("light", "dark") if width in (1920, 2560) else ("light",))
    ]


def test_native_keyboard_preserves_payment_cancel_and_focused_seat_controls() -> None:
    result = _drive(STATIC_DIR, "fixed_overview_keyboard_2194.js")
    assert result["cases"] == ["keys", "stats", "scope"]
