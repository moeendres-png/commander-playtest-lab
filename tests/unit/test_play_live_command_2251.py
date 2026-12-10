"""SYNTHETIC native Chromium coverage of the desktop PLAY command strip."""

from tests.unit.test_play_animation_pipeline_1937 import STATIC_DIR, _drive


def test_native_play_jumps_and_rejects_stale_navigation() -> None:
    result = _drive(STATIC_DIR, "live_command_2251.js")
    assert result["cases"] == [
        "5-1920x1080",
        "5-2560x1440",
        "6-1920x1080",
        "6-2560x1440",
        "6-stale-disconnect-narrow",
    ]
