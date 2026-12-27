"""Tests for the SIMULATE run manifest (#1928)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

from commander_lab.studio import (
    decks,
    experiments,
    paired_series,
    play,
    series_record,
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
                    "schema": "studio-run-verification-1",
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
        assert "verification" not in detail_json and "verification" not in report_json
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
