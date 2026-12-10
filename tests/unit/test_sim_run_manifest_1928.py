"""Tests for SIMULATE run manifest and verification replay (#1928)."""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Mapping
from pathlib import Path
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

from commander_lab.studio import (
    deck_series,
    decks,
    experiments,
    paired_series,
    play,
    run_manifest,
    series_record,
    simulate_export,
    web,
)
from commander_lab.studio.store import DataClass, StudioStore
from commander_lab.studio.table_spec import TableSpec, sha256_of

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

    def _stub_start(settings: dict[str, object]) -> SimpleNamespace:
        assert settings["base_revision_id"] == base_rev
        assert settings["variant_revision_id"] == var_rev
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
                "schema": paired_series.SCHEMA_PAIRED_JOB,
                "series_id": series_id,
                "base_ref": base_rev,
                "variant_ref": var_rev,
                "status": "completed",
                "experiment": {"experiment_id": exp_id, "plan_sha": rec["plan_sha"]},
                "budget_pairs": 12,
                "result": {
                    "pairs_completed": 3,
                    "difference_pp": 5.0,
                    "decision_policies": ["recorded-policy-z", "recorded-policy-a"],
                },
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


def _foreign_git_head(path: Path) -> str:
    path.mkdir()
    subprocess.run(["git", "init", "-q", "--template=", str(path)], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(path),
            "-c",
            "user.name=Studio Test",
            "-c",
            "user.email=test@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-q",
            "--allow-empty",
            "-m",
            path.name,
        ],
        check=True,
    )
    return subprocess.check_output(
        ["git", "-C", str(path), "rev-parse", "--short=12", "HEAD"], text=True
    ).strip()


@pytest.mark.parametrize("legacy_sidecars", [False, True])
def test_saved_run_gets_do_not_substitute_the_current_checkout_or_policy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, legacy_sidecars: bool
) -> None:
    store, data_dir, exp_id, series_id = _setup_experiment(tmp_path, monkeypatch)
    store.close()
    folder = data_dir / "games" / "experiments" / exp_id
    old_manifest_path = folder / "run_manifest.json"
    old_verification_path = folder / "verification.json"
    if legacy_sidecars:
        old_manifest = {
            "schema": "studio-run-manifest-1",
            "experiment_id": exp_id,
            "code_version": {"git_commit": "old-reader-fake-head", "package_version": "2.bad"},
            "provenance": {"policy_version": "old-reader-fake-policy"},
        }
        old_digest = sha256_of(old_manifest)
        old_manifest_path.write_text(
            json.dumps({**old_manifest, "manifest_sha256": old_digest}, indent=4) + "\n\n",
            encoding="utf-8",
        )
        old_verification_path.write_text(
            json.dumps(
                {
                    "schema": run_manifest.SCHEMA_VERIFICATION,
                    "experiment_id": exp_id,
                    "status": "REPRODUZIERT",
                    "label": "REPRODUZIERT 3/3",
                    "manifest_sha256": old_digest,
                },
                indent=6,
            )
            + "\n\n",
            encoding="utf-8",
        )
    watched = [
        folder / "plan.json",
        folder / "run.json",
        old_manifest_path,
        old_verification_path,
        data_dir / "games" / f"{series_id}.paired.json",
        series_record.series_folder(data_dir, series_id) / "journal.jsonl",
    ]
    before = [path.read_bytes() if path.exists() else None for path in watched]
    path = f"/api/experiments/{exp_id}"
    client = TestClient(web.create_app(data_folder=data_dir))
    manifests = []
    for i in range(2):
        cwd = tmp_path / f"unrelated-{i}"
        foreign_head = _foreign_git_head(cwd)
        monkeypatch.chdir(cwd)
        monkeypatch.setattr(play, "POLICY_VERSION", f"irrelevant-today-{i}")
        detail = client.get(path, headers=HEADERS)
        exported = client.get(path + "/export?format=json", headers=HEADERS)
        assert detail.status_code == exported.status_code == 200
        detail_json = detail.json()
        report_json = exported.json()
        manifest = detail_json["run_manifest"]
        assert manifest == report_json["run_manifest"]
        assert foreign_head != manifest["code_version"]["git_commit"]
        assert manifest["code_version"] == {"git_commit": None, "package_version": None}
        assert manifest["provenance"]["policy_version"] is None
        assert manifest["provenance"]["recorded_decision_policies"] == [
            "recorded-policy-a",
            "recorded-policy-z",
        ]
        assert detail_json["verification"] is report_json["verification"] is None
        native_html = client.get(path + "/export?format=html", headers=HEADERS)
        assert native_html.status_code == 200
        assert (
            "<th>Studio-Code-Commit</th><td>nicht gespeichert (unbekannt)</td>" in native_html.text
        )
        assert "recorded-policy-a, recorded-policy-z" in native_html.text
        assert "old-reader-fake" not in native_html.text
        assert "REPRODUZIERT" not in native_html.text
        manifests.append(manifest)
    assert manifests[0] == manifests[1]
    assert manifests[0]["schema"] == "studio-run-manifest-2"
    assert [path.read_bytes() if path.exists() else None for path in watched] == before


@pytest.mark.parametrize(
    "bad_link",
    ["experiment_id", "index_plan", "base_ref", "variant_ref", "status", "missing_policy"],
)
def test_saved_run_gets_do_not_claim_policies_without_owned_counted_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bad_link: str
) -> None:
    store, data_dir, exp_id, series_id = _setup_experiment(tmp_path, monkeypatch)
    paired_file = data_dir / "games" / f"{series_id}.paired.json"
    paired = json.loads(paired_file.read_bytes())
    if bad_link == "experiment_id":
        paired["experiment"]["experiment_id"] = "exp-other"
    elif bad_link == "index_plan":
        store.connection.execute(
            "UPDATE experiment SET plan_sha = ? WHERE experiment_id = ?", ("f" * 64, exp_id)
        )
        store.connection.commit()
    elif bad_link == "status":
        paired["status"] = "running"
    elif bad_link == "missing_policy":
        del paired["result"]["decision_policies"]
    else:
        paired[bad_link] = "different-revision"
    paired_file.write_text(json.dumps(paired), encoding="utf-8")
    store.close()
    client = TestClient(web.create_app(data_folder=data_dir))
    path = f"/api/experiments/{exp_id}"
    for route in (path, path + "/export?format=json"):
        response = client.get(route, headers=HEADERS)
        assert response.status_code == 200
        assert response.json()["run_manifest"]["provenance"]["recorded_decision_policies"] is None


@pytest.mark.parametrize(
    "sidecar",
    [
        "match",
        "different-digest",
        "other-experiment",
        "wrong-schema",
        "tampered",
        "unreadable",
        "absent",
    ],
)
def test_saved_run_gets_only_attach_verification_bound_to_the_projected_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sidecar: str
) -> None:
    store, data_dir, exp_id, _series_id = _setup_experiment(tmp_path, monkeypatch)
    store.close()
    client = TestClient(web.create_app(data_folder=data_dir))
    path = f"/api/experiments/{exp_id}"
    manifest = client.get(path, headers=HEADERS).json()["run_manifest"]
    assert manifest["schema"] == "studio-run-manifest-2"
    archive_path = None
    if sidecar != "absent":
        archive = {**manifest, "run_mode": "explore"} if sidecar == "tampered" else manifest
        archive_path = run_manifest.save_run_manifest(data_dir, exp_id, archive)
        if sidecar == "unreadable":
            archive_path.write_text("[" * 10_000, encoding="utf-8")
    receipt = run_manifest.verify_manifest_replay(
        manifest, k=1, replay_fn=lambda _manifest, sample: str(sample["semantic_transcript_sha256"])
    )
    if sidecar == "different-digest":
        receipt["manifest_sha256"] = "f" * 64
    elif sidecar == "other-experiment":
        receipt["experiment_id"] = "exp-other"
    elif sidecar == "wrong-schema":
        receipt["schema"] = "verification-other"
    receipt_path = run_manifest.save_verification(data_dir, exp_id, receipt)
    watched = [receipt_path] if archive_path is None else [receipt_path, archive_path]
    before = [file.read_bytes() for file in watched]
    for route in (path, path + "/export?format=json"):
        response = client.get(route, headers=HEADERS)
        assert response.status_code == 200
        assert response.json()["run_manifest"] == manifest
        assert response.json()["verification"] == (receipt if sidecar == "match" else None)
    assert [file.read_bytes() for file in watched] == before


@pytest.mark.parametrize(
    "change",
    [
        {"matched": 0, "total": 0, "label": "REPRODUZIERT 3/3"},
        {"matched": 0, "total": 0, "label": "REPRODUZIERT 0/0"},
        {"matched": True},
        {"total": 1.0},
        {"total": "1"},
        {"matched": -1},
        {"matched": 2},
        {"matched": 5, "total": 5, "label": "REPRODUZIERT 5/5"},
        {"status": "REPRODUZIERT", "label": "REPRODUZIERT 2/2"},
        {"data_class": "DIRECTLY_VERIFIED"},
        {"checked_at": "2026-02-31T00:00:00Z"},
        {"mismatched_seeds": [101]},
        {"deck_hash_mismatches": ["not-in-the-archived-arms"]},
        {"status": "UNKNOWN", "label": "UNBEKANNT (kein aktiver Replay-Runner)"},
        {"status": "ABWEICHUNG", "label": "ABWEICHUNG (0/1 Seeds)"},
        {
            "status": "ABWEICHUNG",
            "label": "ABWEICHUNG (1/1 Seeds)",
            "matched": 0,
            "mismatched_seeds": [102],  # known seed, not in this selected prefix
        },
        {"unexpected_metadata": float("nan")},
        {"mismatched_seeds": [float("inf")]},
    ],
)
def test_saved_run_reads_suppress_inconsistent_matching_receipts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: dict[str, object]
) -> None:
    store, data_dir, exp_id, _series_id = _setup_experiment(tmp_path, monkeypatch)
    store.close()
    client = TestClient(web.create_app(data_folder=data_dir))
    path = f"/api/experiments/{exp_id}"
    manifest = client.get(path, headers=HEADERS).json()["run_manifest"]
    archive_path = run_manifest.save_run_manifest(data_dir, exp_id, manifest)
    receipt = run_manifest.verify_manifest_replay(
        manifest, k=1, replay_fn=lambda _manifest, sample: str(sample["semantic_transcript_sha256"])
    )
    receipt_path = run_manifest.save_verification(data_dir, exp_id, {**receipt, **change})
    before = (archive_path.read_bytes(), receipt_path.read_bytes())
    for route in (path, path + "/export?format=json"):
        response = client.get(route, headers=HEADERS)
        assert response.status_code == 200
        assert response.json()["run_manifest"] == manifest
        assert response.json()["verification"] is None
        assert "NaN" not in response.text and "Infinity" not in response.text
    html = client.get(path + "/export?format=html", headers=HEADERS)
    assert html.status_code == 200
    assert "Verifikations-Replay" not in html.text
    assert (archive_path.read_bytes(), receipt_path.read_bytes()) == before


@pytest.mark.parametrize(
    ("with_samples", "with_runner", "different_deck", "status", "label", "matched", "total"),
    [
        (False, False, False, "UNKNOWN", "UNBEKANNT (keine Transkript-Stichproben)", 0, 0),
        (True, False, False, "UNKNOWN", "UNBEKANNT (kein aktiver Replay-Runner)", 0, 2),
        (False, False, True, "ABWEICHUNG", "ABWEICHUNG (Deck-Hash geändert)", 0, 0),
        (True, False, True, "ABWEICHUNG", "ABWEICHUNG (Deck-Hash geändert)", 0, 2),
        (True, True, True, "ABWEICHUNG", "ABWEICHUNG (0/2 Seeds)", 2, 2),
        (True, True, False, "REPRODUZIERT", "REPRODUZIERT 2/2", 2, 2),
    ],
)
def test_saved_run_bounds_preserve_receipts_actually_emitted_by_the_producer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    with_samples: bool,
    with_runner: bool,
    different_deck: bool,
    status: str,
    label: str,
    matched: int,
    total: int,
) -> None:
    store, data_dir, exp_id, series_id = _setup_experiment(tmp_path, monkeypatch)
    store.close()
    if not with_samples:
        (series_record.series_folder(data_dir, series_id) / "journal.jsonl").unlink()
    client = TestClient(web.create_app(data_folder=data_dir))
    path = f"/api/experiments/{exp_id}"
    manifest = client.get(path, headers=HEADERS).json()["run_manifest"]
    run_manifest.save_run_manifest(data_dir, exp_id, manifest)

    def recorded_sha(_manifest: object, sample: Mapping[str, object]) -> str:
        return str(sample["semantic_transcript_sha256"])

    arm = manifest["arms"][0]
    receipt = run_manifest.verify_manifest_replay(
        manifest,
        k=2,
        replay_fn=recorded_sha if with_runner else None,
        current_deck_hashes={arm["revision_id"]: "different"} if different_deck else None,
    )
    assert (receipt["status"], receipt["label"], receipt["matched"], receipt["total"]) == (
        status,
        label,
        matched,
        total,
    )
    run_manifest.save_verification(data_dir, exp_id, receipt)
    for route in (path, path + "/export?format=json"):
        response = client.get(route, headers=HEADERS)
        assert response.status_code == 200
        assert response.json()["verification"] == receipt
    html = client.get(path + "/export?format=html", headers=HEADERS)
    assert html.status_code == 200
    assert label in html.text


def test_manifest_and_verify_replay_match_and_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, data_dir, exp_id, series_id = _setup_experiment(tmp_path, monkeypatch)
    try:
        detail = deck_series.experiment_detail(store, data_dir, exp_id)
        manifest = detail["run_manifest"]
        assert isinstance(manifest, dict)
        assert manifest["schema"] == run_manifest.SCHEMA_HISTORICAL_MANIFEST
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
