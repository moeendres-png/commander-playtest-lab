"""Tests for #1968 PLAY UX wave 2."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import ux_benchmark_1968  # noqa: E402


def test_1968_ux_benchmark_and_calibration() -> None:
    """#1968: latency measurement, viewport hitbox check, and pacing calibration pass."""
    lat = ux_benchmark_1968.measure_frame_projection_latency_ms([{"turn": 1}, {"turn": 2}])
    box_ok = ux_benchmark_1968.verify_hover_hitbox_bounds(
        [{"x": 10, "y": 10, "w": 200, "h": 280}], 1280, 800
    )
    pacing = ux_benchmark_1968.calibrate_pacing_targets(2.0)
    assert lat["frames"] == 2
    assert box_ok["passed"] is True
    assert pacing["speed"] == 2.0
    assert pacing["draw_ms"] == 110.0
