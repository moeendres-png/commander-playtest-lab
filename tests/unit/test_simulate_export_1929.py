"""#1929 (SIMULATE B13): one-click result report (HTML + JSON) of a stored run.

The fixture builds a real stored run through the real constructors — a real
``StudioStore``, real deck revisions, a real ``experiments.start_experiment``
with its plan file and index rows, and a real paired series file written by
``paired_series``. The fake boundary is the game play itself (``play_override``
synthetic exposures, the variant wins every game), exactly as in
``test_studio_experiments``; real-engine behaviour is NOT_RUN here.

The export must carry only what the stored run holds: the same numbers in
JSON and HTML, the ``SIMULATED_RESULT`` framing and the stored validity
statement, and missing stored values shown as missing, never filled in.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from commander_lab.studio import (
    deck_series,
    experiments,
    launch,
    paired_comparison,
    paired_series,
    simulate_export,
)
from commander_lab.studio.paired_series import SCHEMA_PAIRED_JOB
from commander_lab.studio.store import DataClass, StudioStore
from commander_lab.studio.web import create_app

HEADERS = {"X-Studio": "1"}

pytestmark = pytest.mark.usefixtures("fixed_bridge_jar_for_the_experiment_start_gate")


def _seed(store: StudioStore) -> None:
    src = store.register_source(
        data_class=DataClass.NORMALIZED_SOURCE, title="b13_test_source", sha256="2" * 64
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
        ("chulane-b13", "chulane-b13", "2026-11-20T00:00:00Z"),
    )
    store.connection.commit()


def _cards(forests: int) -> list[dict[str, object]]:
    return [
        {"card_id": "c_chulane", "quantity": 1, "zone": "commander"},
        {"card_id": "c_sol_ring", "quantity": 1, "zone": "main"},
        {"card_id": "c_plains", "quantity": 20, "zone": "main"},
        {"card_id": "c_forest", "quantity": forests, "zone": "main"},
        {"card_id": "c_island", "quantity": 78 - forests, "zone": "main"},
    ]


def _player() -> paired_comparison.PairPlayer:
    def play(arm: str, seed: int, seat: int) -> paired_comparison.PlayedGame:
        deck_id = f"chulane-b13--{arm}"
        # the winner alternates by seed, so the two seed clusters differ and the
        # stored result carries a real (non-degenerate) cluster CI
        arm_wins = (seed % 2 == 0) if arm == "variant" else (seed % 2 == 1)
        winners = [seat] if arm_wins else [(seat + 1) % 4]
        order = [deck_id, *_precons()]  # the real planned pod (#2226)
        return {
            "exposure": {
                "game_id": f"b13-{arm}-{seed}-{seat}",
                "seed": seed,
                "engine_commit": "5bd29ab6f318",
                "pilot": "GenericCommanderPilot 1.0.0",
                "decision_policy": "xmage-full-game-policy-1.0.0",
                "winner_seats": winners,
                "seats": [
                    {
                        "seat": s,
                        "deck_id": order[(s - seat) % 4],
                        "win_credit": 1.0 if s in winners else 0.0,
                        "first_hand": [],
                        "seen_by_turn_3": [],
                    }
                    for s in range(4)
                ],
            },
            "failure_class": None,
        }

    return play


def _precons() -> list[str]:
    return [deck_id for deck_id, *_rest in launch._precons()[:3]]


@pytest.fixture
def lab(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    store = StudioStore.open(tmp_path)
    try:
        _seed(store)
    finally:
        store.close()
    monkeypatch.setattr(paired_series, "_preflight_snapshot_cards", lambda *a, **k: None)
    manager = paired_series.paired_series_manager
    original = manager.start_series

    def start(*args: object, **kwargs: object) -> paired_series.PairedSeriesJob:
        kwargs["play_override"] = _player()
        return original(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(manager, "start_series", start)
    client = TestClient(create_app(tmp_path))
    revs = {}
    for name, forests, parent in (("base", 40, None), ("variant", 38, "base")):
        res = client.post(
            "/api/decks/chulane-b13/revisions",
            headers=HEADERS,
            json={
                "cards": _cards(forests),
                "note": name,
                "branch": "main" if parent is None else name,
                **({"parent_revision_id": revs[parent]} if parent else {}),
            },
        )
        assert res.status_code == 200, res.text
        revs[name] = res.json()["revision_id"]
    return {"client": client, "folder": tmp_path, "revs": revs}


def _plan(revs: dict[str, str]) -> dict[str, object]:
    return {
        "schema": "studio-experiment-plan-1",
        "question": "38 statt 40 Wälder",
        "question_kind": "axis",
        "deck_id": "chulane-b13",
        "base": {"revision_id": revs["base"]},
        "variants": [{"revision_id": revs["variant"]}],
        "table": {"seats": 4, "opponents": _precons()},
        "purpose": "exploration",
        "budget_pairs": 8,
        "look_every_pairs": 4,
        "first_seed": 100,
    }


def _wait(folder: Path, series_id: str) -> dict[str, object]:
    path = folder / "games" / f"{series_id}.paired.json"
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if path.is_file():
            raw = json.loads(path.read_text(encoding="utf-8"))
            if raw.get("status") in {"completed", "failed", "cancelled"}:
                assert raw["status"] == "completed", raw.get("error")
                return raw
        time.sleep(0.05)
    pytest.fail(f"series {series_id} did not finish")


@pytest.fixture
def run(lab: dict[str, object]) -> dict[str, object]:
    client = lab["client"]
    assert isinstance(client, TestClient)
    revs = lab["revs"]
    assert isinstance(revs, dict)
    res = client.post("/api/experiments", headers=HEADERS, json={"plan": _plan(revs)})
    assert res.status_code == 200, res.text
    started = res.json()
    raw = _wait(Path(str(lab["folder"])), started["series_id"])
    return {"started": started, "raw": raw}


def _report(lab: dict[str, object], experiment_id: str) -> dict[str, object]:
    store = StudioStore.open(Path(str(lab["folder"])))
    try:
        return simulate_export.build_run_report(store, Path(str(lab["folder"])), experiment_id)
    finally:
        store.close()


def test_report_carries_the_stored_run(lab: dict[str, object], run: dict[str, object]) -> None:
    started, raw = run["started"], run["raw"]
    assert isinstance(started, dict) and isinstance(raw, dict)
    report = _report(lab, str(started["experiment_id"]))
    assert report["schema"] == "studio-simulate-export-1"
    assert report["data_class"] == "SIMULATED_RESULT"
    question = report["question"]
    assert isinstance(question, dict) and question["question"] == "38 statt 40 Wälder"
    assert question["purpose"] == "exploration"
    plan = report["plan"]
    assert isinstance(plan, dict) and plan["plan_sha"] == started["plan_sha"]
    assert plan["table_hash"] == started["table_hash"]
    # arms with the deck hashes the store itself holds for the revisions
    store = StudioStore.open(Path(str(lab["folder"])))
    try:
        hashes = deck_series.revision_hashes(
            store, [str(started["arms"][0]["revision_id"]), str(started["arms"][1]["revision_id"])]
        )
    finally:
        store.close()
    arms = report["arms"]
    assert isinstance(arms, list) and len(arms) == 2
    for arm in arms:
        assert isinstance(arm, dict)
        assert arm["deck_hash"] == hashes[str(arm["revision_id"])]
    # results are the stored series numbers, with their n/N
    stored_result = raw["result"]
    assert isinstance(stored_result, dict)
    results = report["results"]
    assert isinstance(results, dict)
    assert results["pairs_completed"] == stored_result["pairs_completed"]
    assert results["pairs_planned"] == raw["budget_pairs"]
    assert results["pairs_censored"] == stored_result["pairs_censored"]
    assert results["difference_pp"] == stored_result["difference_pp"]
    assert results["difference_ci95_pp"] == stored_result["difference_ci95_pp"]
    # the stored validity block, verbatim, with its fixed validity statement
    validity = report["validity_block"]
    assert isinstance(validity, dict)
    assert validity == stored_result["validity_block"]
    assert "keine Aussage über menschliches Spiel" in str(validity["validity_statement"])
    # policies: the fingerprint of the resolved plan
    policies = report["policies"]
    assert isinstance(policies, dict)
    record = deck_series.plan_record(Path(str(lab["folder"])), str(started["experiment_id"]))
    assert record is not None
    resolved = record["resolved"]
    assert isinstance(resolved, dict)
    table = resolved["table"]
    assert isinstance(table, dict)
    assert policies["pilot_fingerprint"] == table["pilot_fingerprint"]


def test_report_gives_the_copied_games_beside_the_completed_pairs(
    lab: dict[str, object], run: dict[str, object]
) -> None:
    """#2523: a copy is named as not played in the JSON, the conditions line and the HTML."""
    started, raw = run["started"], run["raw"]
    assert isinstance(started, dict) and isinstance(raw, dict)
    client = lab["client"]
    assert isinstance(client, TestClient)
    live = client.get(f"/api/simulations/paired/{started['series_id']}", headers=HEADERS)
    assert live.json()["games_derived"] == 0
    before = _report(lab, str(started["experiment_id"]))
    assert before["results"]["pairs_derived"] is None  # type: ignore[index]
    assert "abgeleitet" not in str(before["conditions_line"])
    path = Path(str(lab["folder"])) / "games" / f"{started['series_id']}.paired.json"
    stored = json.loads(path.read_text(encoding="utf-8"))
    stored["result"]["derived_games"] = {"derived_count": 3, "total_variant_games": 8}
    path.write_text(json.dumps(stored), encoding="utf-8")
    report = _report(lab, str(started["experiment_id"]))
    results = report["results"]
    assert isinstance(results, dict)
    assert results["pairs_derived"] == 3
    assert "3 mit abgeleiteter, nicht gespielter Variante" in str(report["conditions_line"])
    html_text = simulate_export.render_report_html(report)
    assert "davon 3 mit abgeleiteter, nicht gespielter Variante" in html_text


def test_controls_and_completeness_match_the_stored_state(
    lab: dict[str, object], run: dict[str, object]
) -> None:
    started = run["started"]
    assert isinstance(started, dict)
    folder = Path(str(lab["folder"]))
    report = _report(lab, str(started["experiment_id"]))
    controls = report["controls"]
    assert isinstance(controls, list)
    by_key = {c["key"]: c for c in controls if isinstance(c, dict)}
    assert by_key["plan_integrity"]["status"] == "PASS"  # intact plan, just played
    assert by_key["table_size_check"]["status"] == "PASS"  # the fake games show 4 seats
    for control in controls:
        assert isinstance(control, dict)
        assert control["status"] in {"PASS", "FAIL", "UNKNOWN", "NOT_SEALED"}
    # the manifest summary tells the truth of the file system, either way
    manifest = report["manifest"]
    assert isinstance(manifest, dict)
    manifest_path = folder / "games" / "series" / str(started["series_id"]) / "manifest.json"
    assert manifest["present"] == manifest_path.is_file()
    if manifest_path.is_file():
        stored_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert manifest["readable"] is True
        assert manifest["schema"] == stored_manifest["schema"]
        assert manifest["games_named"] == len(stored_manifest["games"])
    completeness = report["completeness"]
    assert isinstance(completeness, list)
    present = {
        str(item["field"]): bool(item["present"]) for item in completeness if isinstance(item, dict)
    }
    assert present["Frage"] and present["plan_sha"] and present["Arme mit Deck-Hashes"]
    assert present["Ergebnisse mit n/N"] and present["Ergebnisse mit CI"]
    assert present["Zensuren n/N"] and present["Gültigkeitsblock"]
    assert present["Manifest"] == bool(manifest["present"] and manifest["readable"])
    assert report["complete"] == all(present.values())


def test_json_and_html_carry_the_same_numbers(
    lab: dict[str, object], run: dict[str, object]
) -> None:
    started = run["started"]
    assert isinstance(started, dict)
    report = _report(lab, str(started["experiment_id"]))
    json_text = simulate_export.render_report_json(report)
    parsed = json.loads(json_text)
    assert parsed == report
    html_text = simulate_export.render_report_html(report)
    results = report["results"]
    assert isinstance(results, dict)
    for key in ("pairs_completed", "pairs_planned", "pairs_censored", "difference_pp"):
        assert json.dumps(results[key]) in html_text, key
    ci = results["difference_ci95_pp"]
    assert isinstance(ci, list)
    assert json.dumps(ci[0]) in html_text and json.dumps(ci[1]) in html_text
    plan = report["plan"]
    assert isinstance(plan, dict)
    assert str(plan["plan_sha"]) in html_text


def test_html_is_self_contained_and_framed(lab: dict[str, object], run: dict[str, object]) -> None:
    started = run["started"]
    assert isinstance(started, dict)
    report = _report(lab, str(started["experiment_id"]))
    html_text = simulate_export.render_report_html(report)
    assert "SIMULATED_RESULT" in html_text
    validity = report["validity_block"]
    assert isinstance(validity, dict)
    assert str(validity["validity_statement"]) in html_text
    # offline-readable: no script and no external reference of any kind
    assert "<script" not in html_text
    assert "http://" not in html_text and "https://" not in html_text
    assert "src=" not in html_text and "href=" not in html_text


def test_export_writes_two_local_files(lab: dict[str, object], run: dict[str, object]) -> None:
    started = run["started"]
    assert isinstance(started, dict)
    folder = Path(str(lab["folder"]))
    out_dir = folder / "export"
    store = StudioStore.open(folder)
    try:
        written = simulate_export.export_run_report(
            store, folder, str(started["experiment_id"]), out_dir
        )
    finally:
        store.close()
    html_path, json_path = Path(str(written["html_path"])), Path(str(written["json_path"]))
    assert html_path.is_file() and json_path.is_file()
    assert json.loads(json_path.read_text(encoding="utf-8")) == _report(
        lab, str(started["experiment_id"])
    )
    assert html_path.read_text(encoding="utf-8") == simulate_export.render_report_html(
        _report(lab, str(started["experiment_id"]))
    )
    assert written["data_class"] == "SIMULATED_RESULT"


def test_route_serves_html_and_json_downloads(
    lab: dict[str, object], run: dict[str, object]
) -> None:
    started = run["started"]
    assert isinstance(started, dict)
    client = lab["client"]
    assert isinstance(client, TestClient)
    experiment_id = str(started["experiment_id"])
    html_res = client.get(f"/api/experiments/{experiment_id}/export", headers=HEADERS)
    assert html_res.status_code == 200, html_res.text
    assert html_res.headers["content-type"].startswith("text/html")
    assert f'filename="{experiment_id}.report.html"' in html_res.headers["content-disposition"]
    assert "SIMULATED_RESULT" in html_res.text
    json_res = client.get(
        f"/api/experiments/{experiment_id}/export", headers=HEADERS, params={"format": "json"}
    )
    assert json_res.status_code == 200, json_res.text
    assert json.loads(json_res.text)["data_class"] == "SIMULATED_RESULT"
    bad = client.get(
        f"/api/experiments/{experiment_id}/export", headers=HEADERS, params={"format": "pdf"}
    )
    assert bad.status_code == 422
    unknown = client.get("/api/experiments/exp-nope/export", headers=HEADERS)
    assert unknown.status_code == 404


def test_unknown_and_invalid_ids_fail_closed(lab: dict[str, object]) -> None:
    folder = Path(str(lab["folder"]))
    store = StudioStore.open(folder)
    try:
        with pytest.raises(KeyError):
            simulate_export.build_run_report(store, folder, "exp-does-not-exist")
        with pytest.raises(ValueError):
            simulate_export.build_run_report(store, folder, "../escape")
    finally:
        store.close()


def test_unplayed_run_shows_missing_results_as_missing(lab: dict[str, object]) -> None:
    """A stored run without a result: numbers stay missing, never filled in."""
    revs = lab["revs"]
    assert isinstance(revs, dict)
    folder = Path(str(lab["folder"]))
    plan = experiments.ExperimentPlan.model_validate(_plan(revs))

    def cancelled_starter(settings: dict[str, object]) -> paired_series.PairedSeriesJob:
        series_id = "paired-unplayed-b13"
        series_path = folder / "games" / f"{series_id}.paired.json"
        series_path.parent.mkdir(parents=True, exist_ok=True)
        series_path.write_text(
            json.dumps(
                {
                    "schema": SCHEMA_PAIRED_JOB,
                    "series_id": series_id,
                    "status": "cancelled",
                    "base_ref": settings["base_revision_id"],
                    "variant_ref": settings["variant_revision_id"],
                    "budget_pairs": settings["budget_pairs"],
                    "pairs_attempted": 0,
                    "games_played": 0,
                    "result": None,
                    "created_at": "2026-11-24T00:00:00Z",
                    "experiment": settings["experiment"],
                }
            ),
            encoding="utf-8",
        )

        class _StubJob:
            series_id = "paired-unplayed-b13"
            bridge_jar_sha256 = None

        return _StubJob()  # type: ignore[return-value]

    store = StudioStore.open(folder)
    try:
        started = experiments.start_experiment(store, folder, plan, start_series=cancelled_starter)
        report = simulate_export.build_run_report(store, folder, str(started["experiment_id"]))
    finally:
        store.close()
    results = report["results"]
    assert isinstance(results, dict)
    assert results["pairs_completed"] is None
    assert results["difference_pp"] is None
    assert results["difference_ci95_pp"] is None
    assert results["pairs_censored"] is None
    completeness = report["completeness"]
    assert isinstance(completeness, list)
    present = {
        str(item["field"]): bool(item["present"]) for item in completeness if isinstance(item, dict)
    }
    assert present["Ergebnisse mit n/N"] is False
    assert present["Zensuren n/N"] is False
    assert present["Manifest"] is False  # no series folder was ever started
    assert report["complete"] is False
    manifest = report["manifest"]
    assert isinstance(manifest, dict) and manifest["present"] is False
    html_text = simulate_export.render_report_html(report)
    assert "nicht gespeichert (unbekannt)" in html_text
    assert "SIMULATED_RESULT" in html_text


def test_report_propagates_outside_qualified_seat_range_and_reason(
    lab: dict[str, object], run: dict[str, object]
) -> None:
    started = run["started"]
    assert isinstance(started, dict)
    folder = Path(str(lab["folder"]))
    path = folder / "games" / f"{started['series_id']}.paired.json"
    stored = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(stored.get("seed_plan"), dict):
        stored["seed_plan"]["player_count"] = 6
    else:
        stored["seed_plan"] = {"player_count": 6}
    for pod in stored["result"].get("pods") or []:
        if isinstance(pod, dict) and isinstance(pod.get("opponents"), list):
            while len(pod["opponents"]) < 5:
                pod["opponents"].append(f"extra-opp-{len(pod['opponents'])}")
    stored["result"]["covered_by_sealed_epoch"] = True
    path.write_text(json.dumps(stored), encoding="utf-8")

    report = _report(lab, str(started["experiment_id"]))
    provenance = report["provenance"]
    assert isinstance(provenance, dict)
    assert provenance["outside_qualified_seat_range"] is True
    assert isinstance(provenance["qualification_reason"], str)
    reason = provenance["qualification_reason"]
    controls = report["controls"]
    assert isinstance(controls, list)
    by_key = {c["key"]: c for c in controls if isinstance(c, dict)}
    assert by_key["bridge_qualification"]["status"] == "NOT_SEALED"
    assert reason in str(by_key["bridge_qualification"]["detail"])
    html_text = simulate_export.render_report_html(report)
    assert "Außerhalb der qualifizierten Sitzspanne" in html_text
    assert reason in html_text

    # Defensive check: _controls stays NOT_SEALED even if an entry carries covered=True & outside=True.
    defensive = simulate_export._controls(
        {"plan_state": "intact"},
        {
            "status": "completed",
            "covered_by_sealed_epoch": True,
            "outside_qualified_seat_range": True,
            "qualification_reason": "OUTSIDE_QUALIFIED_SEAT_RANGE",
            "bridge_qualification_states": ["ALIGNED_WITH_SEALED_EPOCH"],
            "table_size_check": "consistent",
            "table_size": 6,
            "table_size_source": "plan_and_games",
            "counts_as_result": False,
            "legacy_identity": True,
            "plan_units_match_result": False,
        },
        folder,
        str(started["series_id"]),
    )
    def_by_key = {c["key"]: c for c in defensive if isinstance(c, dict)}
    assert def_by_key["bridge_qualification"]["status"] == "NOT_SEALED"
    assert "OUTSIDE_QUALIFIED_SEAT_RANGE" in str(def_by_key["bridge_qualification"]["detail"])
