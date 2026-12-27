"""Tests for #1922 SIMULATE run-mode presets (decide / estimate / explore) and method declaration."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.studio import StudioStore, deck_series, decks, experiments, simulate_export
from commander_lab.studio.run_modes import RUN_MODE_PRESETS
from commander_lab.studio.store import DataClass
from commander_lab.studio.table_spec import TableSpec

ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = ROOT / "src" / "commander_lab" / "studio" / "static"


def _seed_store(tmp_path: Path) -> tuple[StudioStore, Path, str, str]:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    store = StudioStore.open(data_dir)
    src = store.register_source(
        data_class=DataClass.NORMALIZED_SOURCE, title="mode_test_src", sha256="1" * 64
    )
    for card_id, name, ci in (
        ("c_chulane", "Chulane, Teller of Tales", "WUG"),
        ("c_forest", "Forest", "G"),
        ("c_island", "Island", "U"),
        ("c_plains", "Plains", "W"),
        ("c_sol_ring", "Sol Ring", "C"),
    ):
        store.connection.execute(
            "INSERT OR IGNORE INTO card(card_id, oracle_name, color_identity, source_id) "
            "VALUES (?, ?, ?, ?)",
            (card_id, name, ci, src),
        )
    store.connection.execute(
        "INSERT OR IGNORE INTO deck(deck_id, name, created_at) VALUES (?, ?, ?)",
        ("chulane", "Chulane", "2026-12-01T00:00:00Z"),
    )
    store.connection.commit()
    rev1 = decks.create_revision(
        store,
        deck_id="chulane",
        name="Chulane",
        cards=[
            decks.RevisionCard(card_id="c_chulane", quantity=1, zone="commander"),
            decks.RevisionCard(card_id="c_sol_ring", quantity=1, zone="main"),
            decks.RevisionCard(card_id="c_plains", quantity=20, zone="main"),
            decks.RevisionCard(card_id="c_forest", quantity=40, zone="main"),
            decks.RevisionCard(card_id="c_island", quantity=38, zone="main"),
        ],
        source_id=src,
    )
    rev2 = decks.create_revision(
        store,
        deck_id="chulane",
        name="Chulane",
        cards=[
            decks.RevisionCard(card_id="c_chulane", quantity=1, zone="commander"),
            decks.RevisionCard(card_id="c_sol_ring", quantity=1, zone="main"),
            decks.RevisionCard(card_id="c_plains", quantity=20, zone="main"),
            decks.RevisionCard(card_id="c_forest", quantity=42, zone="main"),
            decks.RevisionCard(card_id="c_island", quantity=36, zone="main"),
        ],
        source_id=src,
    )
    return store, data_dir, rev1, rev2


def _make_plan(
    mode: experiments.RunMode, base_rev: str, var_rev: str, *, first_seed: int = 1000
) -> experiments.ExperimentPlan:
    preset = RUN_MODE_PRESETS[mode]
    budget = preset["default_budget_pairs"]
    payload = {
        "question": f"Test {mode}",
        "question_kind": "single_swap",
        "deck_id": "chulane",
        "base": {"revision_id": base_rev},
        "variants": [{"revision_id": var_rev}],
        "table": TableSpec(seats=4, opponents=["precon-1", "precon-2", "precon-3"]),
        "first_seed": first_seed,
        "run_mode": mode,
        "purpose": preset["purpose"],
        "stop_rule": preset["stop_rule"],
        "budget_pairs": budget,
        "look_every_pairs": budget if mode == "estimate" else preset["default_look_every_pairs"],
    }
    return experiments.ExperimentPlan.model_validate(payload)


def test_all_three_run_modes_and_method_declaration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, data_dir, rev1, rev2 = _seed_store(tmp_path)
    monkeypatch.setattr(experiments, "_opponent_hash", lambda _s, _r: "f" * 64)
    monkeypatch.setattr(experiments, "current_bridge_sha", lambda _p: "bridge123")
    monkeypatch.setattr(experiments, "engine_state", lambda _p: {"engine_commit": "eng123"})
    monkeypatch.setattr(experiments, "pilot_fingerprint", lambda **_kw: "fp-test")

    decide_plan = _make_plan("decide", rev1, rev2, first_seed=1000)
    estimate_plan = _make_plan("estimate", rev1, rev2, first_seed=2000)
    explore_plan = _make_plan("explore", rev1, rev2, first_seed=3000)

    assert decide_plan.purpose == "confirmation" and decide_plan.stop_rule == "obf_looks"
    assert estimate_plan.purpose == "confirmation" and estimate_plan.stop_rule == "fixed_n"
    assert explore_plan.purpose == "exploration" and explore_plan.budget_pairs == 12

    seq = {"n": 0}

    def _stub_start(*_args: object, **_kwargs: object) -> SimpleNamespace:
        seq["n"] += 1
        return SimpleNamespace(series_id=f"series-{seq['n']}", bridge_jar_sha256="bridge123")

    d_rec = experiments.start_experiment(store, data_dir, decide_plan, start_series=_stub_start)
    e_rec = experiments.start_experiment(store, data_dir, estimate_plan, start_series=_stub_start)
    x_rec = experiments.start_experiment(store, data_dir, explore_plan, start_series=_stub_start)

    d_det = deck_series.experiment_detail(store, data_dir, d_rec["experiment_id"])
    e_det = deck_series.experiment_detail(store, data_dir, e_rec["experiment_id"])
    x_det = deck_series.experiment_detail(store, data_dir, x_rec["experiment_id"])

    assert d_det["run_mode"] == "decide"
    assert d_det["method_declaration"]["badge"] == "ENTSCHEIDEN"
    assert d_det["method_declaration"]["shows_significance"] is True

    assert e_det["run_mode"] == "estimate"
    assert e_det["method_declaration"]["badge"] == "SCHÄTZEN"
    assert e_det["method_declaration"]["shows_significance"] is False

    assert x_det["run_mode"] == "explore"
    assert x_det["method_declaration"]["badge"] == "ERKUNDUNG"
    assert x_det["method_declaration"]["shows_significance"] is False

    # Export carries mode and method declaration
    x_export = simulate_export.build_run_report(store, data_dir, x_rec["experiment_id"])
    assert x_export["question"]["run_mode"] == "explore"
    assert x_export["question"]["method_declaration"]["badge"] == "ERKUNDUNG"
    x_html = simulate_export.render_report_html(x_export)
    assert "ERKUNDUNG" in x_html

    # Confirmation run overlapping exploration seeds is rejected by the seed register
    overlap_plan = _make_plan("decide", rev1, rev2, first_seed=3000)
    with pytest.raises(experiments.SeedOverlap):
        experiments.start_experiment(store, data_dir, overlap_plan, start_series=_stub_start)


def test_experiments_js_renders_mode_badge_and_erkundung() -> None:
    exp_js = json.dumps(str(STATIC_DIR / "experiments.js"))
    out = subprocess.run(
        [
            "node",
            "-e",
            f"""
const fs = require("fs");
const vm = require("vm");
const src = fs.readFileSync({exp_js}, "utf8");
const ctx = {{
  StudioUI: {{ num: (v) => String(v) }},
}};
vm.runInNewContext(src, ctx);
function h(tag, props, ...children) {{
  return {{ tag, props: props || {{}}, children: children.flat().filter((x) => x !== null && x !== undefined && x !== false) }};
}}
const box = ctx.experimentPlan(h, {{
  purpose: "exploration",
  run_mode: "explore",
  method_declaration: {{ mode: "explore", badge: "ERKUNDUNG", summary: "Kleines Budget" }},
  plan_state: "intact",
  plan: {{ question_kind: "single_swap", budget_pairs: 12, look_every_pairs: 4, stop_rule: "obf_looks", threshold_pp: 0, significance_level: 0.05 }},
  seeds: {{ first: 3000, last: 3011, count: 12 }},
  tested_seats: [0],
  table: {{ seats: 4 }},
  table_hash: "abc",
}});
console.log(JSON.stringify(box));
""",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    blob = out.stdout
    assert "ERKUNDUNG" in blob
    assert "mode-badge-explore" in blob
    assert "Methode: Kleines Budget" in blob
