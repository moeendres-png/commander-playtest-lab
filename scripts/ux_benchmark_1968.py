"""UX measurement and calibration harness for #1968 (latency, hitbox, pacing)."""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Mapping, Sequence


def measure_frame_projection_latency_ms(
    frames: Sequence[Mapping[str, object]],
) -> dict[str, object]:
    """Measure JSON serialization/projection latency across frames in milliseconds."""
    start = time.perf_counter()
    bytes_total = sum(len(json.dumps(f, separators=(",", ":"))) for f in frames)
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    per_frame_ms = elapsed_ms / max(1, len(frames))
    return {
        "frames": len(frames),
        "bytes_total": bytes_total,
        "elapsed_ms": round(elapsed_ms, 3),
        "per_frame_ms": round(per_frame_ms, 4),
    }


def verify_hover_hitbox_bounds(
    rects: Sequence[dict[str, int]], viewport_w: int, viewport_h: int
) -> dict[str, object]:
    """Verify hover preview hitboxes stay within viewport bounds without overflow."""
    out_of_bounds = 0
    for r in rects:
        x = int(r.get("x", 0))
        y = int(r.get("y", 0))
        w = int(r.get("w", 0))
        h = int(r.get("h", 0))
        if x < 0 or y < 0 or x + w > viewport_w or y + h > viewport_h:
            out_of_bounds += 1
    return {"checked": len(rects), "out_of_bounds": out_of_bounds, "passed": out_of_bounds == 0}


def calibrate_pacing_targets(speed_multiplier: float = 1.0) -> dict[str, float]:
    """Return calibrated animation/step pacing budgets in ms for a speed multiplier."""
    mult = max(0.25, min(4.0, float(speed_multiplier)))
    return {
        "speed": mult,
        "draw_ms": round(220.0 / mult, 1),
        "cast_ms": round(320.0 / mult, 1),
        "combat_step_ms": round(450.0 / mult, 1),
    }


def main() -> int:
    """Emit calibration JSON summary to stdout."""
    sample = [{"turn": i, "seat": i % 4, "life": 40 - i} for i in range(50)]
    summary = {
        "latency": measure_frame_projection_latency_ms(sample),
        "hitbox": verify_hover_hitbox_bounds([{"x": 20, "y": 20, "w": 220, "h": 308}], 1280, 800),
        "pacing_1x": calibrate_pacing_targets(1.0),
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
