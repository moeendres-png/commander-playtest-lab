"""Tests for SIMULATE run manifest and verification replay (#1928)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

from commander_lab.studio import (
    deck_series,
    decks,
    experiments,
    run_manifest,
    series_record,
    simulate_export,
    web,
)
from commander_lab.studio.store import DataClass, StudioStore
from commander_lab.studio.table_spec import TableSpec

REPO_ROOT = Path(__file__).resolve().parents[2]
HEADERS = {"Origin": "http://127.0.0.1:8765", "X-Studio": "1"}


def _setup_experiment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[StudioStore, Path, str, str]:
    monkeypatch.setattr(experiments, "current_bridge_sha", lambda _p: "b" * 64)
    data_dir = tmp_path / "studio_data"
    data_dir.mkdir(parents=True, exist_ok=True)
    store = StudioStore.open(data_dir)
    deck_id = "chulane"
    src = store.register_source(
        data_class=DataClass.NORMALIZED_SOURCE, title="manifest_test_src", sha256="1" * 64
    )
    for card_id, name, ci in (
        ("c_chulane", "Chulane, Teller of Tales", "WUG"),
        ("c_island", "Island", "U"),
        ("c_forest", "Forest", "G"),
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
        (deck_id, "Chulane", "2026-12-01T00:00:00Z"),
    )
    store.connection.commit()
    base_rev = decks.create_revision(
        store,
        deck_id=deck_id,
        name="base",
        cards=[
            decks.RevisionCard(card_id="c_chulane", quantity=1, zone="commander"),
            decks.RevisionCard(card_id="c_island", quantity=39, zone="main"),
            decks.RevisionCard(card_id="c_forest", quantity=40, zone="main"),
            decks.RevisionCard(card_id="c_plains", quantity=20, zone="main"),
        ],
        source_id=src,
    )
    var_rev = decks.create_revision(
        store,
        deck_id=deck_id,
        name="variant",
        cards=[
            decks.RevisionCard(card_id="c_chulane", quantity=1, zone="commander"),
            decks.RevisionCard(card_id="c_island", quantity=38, zone="main"),
            decks.RevisionCard(card_id="c_forest", quantity=40, zone="main"),
            decks.RevisionCard(card_id="c_plains", quantity=20, zone="main"),
            decks.RevisionCard(card_id="c_sol_ring", quantity=1, zone="main"),
        ],
        source_id=src,
    )
    opp_rev = decks.create_revision(
        store,
        deck_id=deck_id,
        name="opponent",
        cards=[
            decks.RevisionCard(card_id="c_chulane", quantity=1, zone="commander"),
            decks.RevisionCard(card_id="c_island", quantity=37, zone="main"),
            decks.RevisionCard(card_id="c_forest", quantity=42, zone="main"),
            decks.RevisionCard(card_id="c_plains", quantity=20, zone="main"),
        ],
        source_id=src,
    )
    plan = experiments.ExperimentPlan(
        question="Sol Ring Test (#1928)",
        question_kind="single_swap",
        deck_id=deck_id,
        base=experiments.ArmRef(revision_id=base_rev),
        variants=[experiments.ArmRef(revision_id=var_rev)],
        table=TableSpec(
            seats=2,
            opponents=[opp_rev],
        ),
        purpose="confirmation",
        budget_pairs=12,
        look_every_pairs=4,
        first_seed=100,
        stop_rule="obf_looks",
        run_mode="decide",
    )

    def _stub_start(*_args: object, **_kwargs: object) -> SimpleNamespace:
        return SimpleNamespace(
            series_id="series-1928-1",
            bridge_jar_sha256="b" * 64,
        )

    rec = experiments.start_experiment(store, data_dir, plan, start_series=_stub_start)
    exp_id = str(rec["experiment_id"])
    series_id = "series-1928-1"
    # Write minimal paired result + journal.jsonl with transcript SHAs
    games_dir = data_dir / "games"
    games_dir.mkdir(parents=True, exist_ok=True)
    (games_dir / f"{series_id}.paired.json").write_text(
        json.dumps(
            {
                "schema": "studio-paired-series-1",
                "series_id": series_id,
                "status": "completed",
                "plan_sha": rec["plan_sha"],
                "pairs_completed": 3,
                "pairs_planned": 12,
                "difference_pp": 5.0,
            }
        ),
        encoding="utf-8",
    )
    s_dir = series_record.series_folder(data_dir, series_id)
    s_dir.mkdir(parents=True, exist_ok=True)
    journal_lines = [
        json.dumps(
            {
                "seed": 100 + i,
                "arm": "base",
                "seat": 0,
                "game_key": f"gk-{i}",
                "semantic_transcript_sha256": f"{i}" * 64,
            }
        )
        for i in range(1, 5)
    ]
    (s_dir / "journal.jsonl").write_text("\n".join(journal_lines) + "\n", encoding="utf-8")
    return store, data_dir, exp_id, series_id


def test_manifest_and_verify_replay_match_and_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, data_dir, exp_id, series_id = _setup_experiment(tmp_path, monkeypatch)
    try:
        detail = deck_series.experiment_detail(store, data_dir, exp_id)
        manifest = detail["run_manifest"]
        assert isinstance(manifest, dict)
        assert manifest["schema"] == run_manifest.SCHEMA_MANIFEST
        assert manifest["experiment_id"] == exp_id
        assert manifest["run_mode"] == "decide"
        assert isinstance(manifest["manifest_sha256"], str)
        assert len(manifest["transcript_samples"]) == 4

        # Unchanged environment -> REPRODUZIERT 3/3
        ok = run_manifest.verify_manifest_replay(
            manifest,
            k=3,
            replay_fn=lambda _m, s: str(s["semantic_transcript_sha256"]),
        )
        assert ok["status"] == "REPRODUZIERT"
        assert ok["label"] == "REPRODUZIERT 3/3"
        assert ok["matched"] == 3
        assert ok["total"] == 3
        assert ok["mismatched_seeds"] == []

        # Mutated transcript for seed 102 -> ABWEICHUNG naming seed 102, original result untouched
        paired_path = data_dir / "games" / f"{series_id}.paired.json"
        before_paired = paired_path.read_text(encoding="utf-8")

        def _mutated_replay(_m: object, sample: dict[str, object]) -> str:
            if sample["seed"] == 102:
                return "f" * 64
            return str(sample["semantic_transcript_sha256"])

        bad = run_manifest.verify_manifest_replay(manifest, k=3, replay_fn=_mutated_replay)
        assert bad["status"] == "ABWEICHUNG"
        assert 102 in bad["mismatched_seeds"]
        assert paired_path.read_text(encoding="utf-8") == before_paired

        # Persisting verification marks detail + export (JSON & HTML)
        run_manifest.save_run_manifest(data_dir, exp_id, manifest)
        run_manifest.save_verification(data_dir, exp_id, bad)
        detail2 = deck_series.experiment_detail(store, data_dir, exp_id)
        assert detail2["verification"]["status"] == "ABWEICHUNG"
        report = simulate_export.build_run_report(store, data_dir, exp_id)
        assert report["verification"]["status"] == "ABWEICHUNG"
        html = simulate_export.render_report_html(report)
        assert "Verifikations-Replay" in html
        assert "ABWEICHUNG" in html
        assert "102" in html
    finally:
        store.close()


def test_verify_replay_detects_changed_deck_hash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, data_dir, exp_id, _series_id = _setup_experiment(tmp_path, monkeypatch)
    try:
        detail = deck_series.experiment_detail(store, data_dir, exp_id)
        manifest = detail["run_manifest"]
        first_rev = manifest["arms"][0]["revision_id"]
        bad = run_manifest.verify_manifest_replay(
            manifest,
            k=2,
            replay_fn=lambda _m, s: str(s["semantic_transcript_sha256"]),
            current_deck_hashes={first_rev: "0" * 64},
        )
        assert bad["status"] == "ABWEICHUNG"
        assert first_rev in bad["deck_hash_mismatches"]
    finally:
        store.close()


def test_verify_replay_http_route_and_ui_button(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, data_dir, exp_id, _series_id = _setup_experiment(tmp_path, monkeypatch)
    store.close()
    app = web.create_app(data_folder=data_dir)
    client = TestClient(app)
    res = client.post(f"/api/experiments/{exp_id}/verify-replay", headers=HEADERS, json={"k": 2})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["schema"] == run_manifest.SCHEMA_VERIFICATION
    assert (data_dir / "games" / "experiments" / exp_id / "run_manifest.json").is_file()
    assert (data_dir / "games" / "experiments" / exp_id / "verification.json").is_file()

    node = shutil.which("node")
    if node is None:
        pytest.skip("node not available")
    script = """
    global.StudioUI = { num: (v) => String(v), germanError: (e) => String(e) };
    global.StudioZahl = { badge: () => null };
    const exp = require('./src/commander_lab/studio/static/experiments.js');
    function h(tag, attrs, ...children) {
      const el = { tag, attrs: attrs || {}, children: [], textContent: '' };
      if (attrs && attrs.class) el.className = attrs.class;
      for (const c of children.flat(Infinity)) {
        if (c == null || c === false) continue;
        el.children.push(typeof c === 'string' || typeof c === 'number' ? String(c) : c);
      }
      return el;
    }
    function textOf(node) {
      if (typeof node === 'string') return node;
      return (node.textContent || '') + (node.children || []).map(textOf).join(' ');
    }
    const detail = {
      experiment_id: 'exp-1',
      question: 'Test',
      purpose: 'confirmation',
      run_mode: 'decide',
      method_declaration: { mode: 'decide', badge: 'ENTSCHEIDEN', summary: 'Sequentiell' },
      status_text: 'abgeschlossen',
      provenance: {},
      run_manifest: { manifest_sha256: 'abc12345', code_version: { git_commit: 'deadbeef' } },
      verification: { status: 'ABWEICHUNG', label: 'ABWEICHUNG (1/3 Seeds)', mismatched_seeds: [102] },
      arms: [],
      experiment: {},
      result: {}
    };
    const view = exp.experimentDetailView(h, detail, { h, api: async () => ({}), labels: new Map(), zahlen: {} });
    const txt = textOf(view);
    if (!txt.includes('Reproduzierbarkeit prüfen')) throw new Error('missing button');
    if (!txt.includes('ABWEICHUNG (1/3 Seeds)')) throw new Error('missing verification label');
    console.log('OK');
    """
    proc = subprocess.run(
        [node, "-e", script], cwd=REPO_ROOT, capture_output=True, text=True, check=False
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
