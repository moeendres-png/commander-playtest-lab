from __future__ import annotations

from collections.abc import Iterable


def holm_adjust(p_values: Iterable[float]) -> tuple[float, ...]:
    values = tuple(float(value) for value in p_values)
    if any(not 0.0 <= value <= 1.0 for value in values):
        raise ValueError("p-values must be between zero and one")
    count = len(values)
    ordered = sorted(enumerate(values), key=lambda row: row[1])
    adjusted = [0.0] * count
    running = 0.0
    for rank, (index, value) in enumerate(ordered):
        candidate = min(1.0, (count - rank) * value)
        running = max(running, candidate)
        adjusted[index] = running
    return tuple(adjusted)
