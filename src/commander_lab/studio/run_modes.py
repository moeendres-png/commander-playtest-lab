"""Canonical SIMULATE run-mode presets and method declarations (#1922).

Separated into a leaf module so both ``experiments`` and ``deck_series`` can
resolve run modes without introducing an import cycle.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal, Protocol, cast

RunMode = Literal["decide", "estimate", "explore"]
StopRule = Literal["obf_looks", "fixed_n"]


class _HasModeFields(Protocol):
    run_mode: RunMode | None
    purpose: str
    stop_rule: StopRule


RUN_MODE_PRESETS: dict[str, dict[str, object]] = {
    "decide": {
        "mode": "decide",
        "label": "Entscheiden",
        "badge": "ENTSCHEIDEN",
        "purpose": "confirmation",
        "stop_rule": "obf_looks",
        "default_budget_pairs": 40,
        "default_look_every_pairs": 4,
        "allows_early_stop": True,
        "shows_significance": True,
        "summary": "Sequentiell (Schwelle + Looks, Selbst-Stopp)",
    },
    "estimate": {
        "mode": "estimate",
        "label": "Schätzen",
        "badge": "SCHÄTZEN",
        "purpose": "confirmation",
        "stop_rule": "fixed_n",
        "default_budget_pairs": 40,
        "default_look_every_pairs": 40,
        "allows_early_stop": False,
        "shows_significance": False,
        "summary": "Festes n (Schätzwert ± CI, kein Signifikanz-Label)",
    },
    "explore": {
        "mode": "explore",
        "label": "Erkunden",
        "badge": "ERKUNDUNG",
        "purpose": "exploration",
        "stop_rule": "obf_looks",
        "default_budget_pairs": 12,
        "default_look_every_pairs": 4,
        "allows_early_stop": True,
        "shows_significance": False,
        "summary": "Kleines Budget (dauerhaft als ERKUNDUNG markiert)",
    },
}


def infer_run_mode(
    *,
    run_mode: object = None,
    purpose: object = None,
    stop_rule: object = None,
) -> RunMode | None:
    """Resolve the canonical RunMode from explicit run_mode or legacy purpose/stop_rule."""
    if isinstance(run_mode, str) and run_mode in RUN_MODE_PRESETS:
        return cast(RunMode, run_mode)
    if purpose == "exploration":
        return "explore"
    if stop_rule == "fixed_n":
        return "estimate"
    if stop_rule == "obf_looks" and purpose in ("confirmation", "control"):
        return "decide"
    return None


def method_declaration(
    source: _HasModeFields | Mapping[str, object] | None,
    *,
    purpose: object = None,
) -> dict[str, object] | None:
    """Return the visible method declaration for a plan, record, or detail dict."""
    eff_purpose: object = purpose
    eff_stop: object = None
    if isinstance(source, Mapping):
        eff_purpose = source.get("purpose", purpose)
        eff_stop = source.get("stop_rule")
        mode = infer_run_mode(
            run_mode=source.get("run_mode"),
            purpose=eff_purpose,
            stop_rule=eff_stop,
        )
    elif source is not None and hasattr(source, "purpose") and hasattr(source, "stop_rule"):
        eff_purpose = source.purpose
        eff_stop = source.stop_rule
        mode = infer_run_mode(
            run_mode=getattr(source, "run_mode", None),
            purpose=eff_purpose,
            stop_rule=eff_stop,
        )
    else:
        mode = infer_run_mode(purpose=purpose)
    if mode is None:
        return None
    preset = dict(RUN_MODE_PRESETS[mode])
    preset["purpose"] = eff_purpose if isinstance(eff_purpose, str) else preset["purpose"]
    preset["stop_rule"] = eff_stop if isinstance(eff_stop, str) else preset["stop_rule"]
    return preset


def apply_run_mode_preset(mode: RunMode, payload: Mapping[str, object]) -> dict[str, object]:
    """Populate safe preset defaults for ``mode`` without overwriting explicit caller values."""
    if mode not in RUN_MODE_PRESETS:
        raise ValueError(f"Unbekannter Lauf-Modus: {mode!r}")
    preset = RUN_MODE_PRESETS[mode]
    out = dict(payload)
    out["run_mode"] = mode
    out["purpose"] = preset["purpose"]
    out["stop_rule"] = preset["stop_rule"]
    out.setdefault("budget_pairs", preset["default_budget_pairs"])
    default_look = out["budget_pairs"] if mode == "estimate" else preset["default_look_every_pairs"]
    out.setdefault("look_every_pairs", default_look)
    return out
