"""Tiny fake cases exercise the protocol only. No authentic registration or data."""

from __future__ import annotations

import gzip
import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from scripts.analysis import qualification_kit_2108 as qk
from scripts.analysis import qualification_prospective_2108 as runner

from commander_lab.studio import rating_release_gate
from tests.unit.test_qualification_kit_2108 import _write_balanced_nonland_pair

# The fixture stubs the exclusion proof; keep the real one for the unstubbed negative controls.
REAL_EXCLUSION_UNION = runner.scope._checked_exclusion_union


def oid(n: int) -> str:
    return f"{n:08x}-0000-4000-8000-000000000000"


def write(path: Path, payload: dict) -> str:
    path.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")
    return qk._sha256_file(path)


@pytest.fixture
def fake(tmp_path, monkeypatch):
    class TestClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromisoformat("2026-12-18T10:02:30+00:00").astimezone(tz)

    monkeypatch.setattr(qk, "datetime", TestClock)
    root = tmp_path / "test-only-evidence"
    root.mkdir(mode=0o700)
    cards, rosters = {}, {}
    for i, deck in enumerate(runner.DECKS):
        roster = []
        for n in range(24):
            guid = oid(1_000 + i * 100 + n)
            row = {
                "oracle_id": guid,
                "name": f"Test fake {i} {n}",
                "type_line": "Creature",
                "mana_cost": "{G}",
                "color_identity": ["G"],
                "legalities": {"commander": "legal"},
                "games": ["paper"],
                "layout": "normal",
                "set_type": "expansion",
                "oracle_text": ("Flying", "Whenever you draw, draw a card.", "{T}: Add {G}.")[
                    n // 8
                ],
            }
            cards[guid] = row
            roster.append(guid)
        rosters[deck] = sorted(roster)
    oracle = root / "test-only.jsonl.gz"
    with gzip.open(oracle, "wt", encoding="utf-8") as handle:
        handle.write("".join(json.dumps(obj) + "\n" for obj in cards.values()))
    monkeypatch.setattr(
        runner.scope,
        "CATALOG",
        {
            "size": oracle.stat().st_size,
            "sha256": qk._sha256_file(oracle),
            "updated_at": "2026-12-18T10:00:00Z",
        },
    )
    monkeypatch.setattr(runner.scope, "_catalog", qk.cpf.load_oracle_cards)
    # The previously checked private scope parser is not bypassed in the production CLI.
    # This fixture supplies small in-memory stand-ins for that separately tested authority.
    monkeypatch.setattr(
        runner.scope, "_scopes", lambda *a: ({d: set(ids) for d, ids in rosters.items()}, {})
    )
    monkeypatch.setattr(runner.scope, "_checked_exclusion_union", lambda *_: set())
    monkeypatch.setattr(
        qk.qr,
        "collect_exposed_oracle_ids",
        lambda **_: SimpleNamespace(all_ids=set(), breakdown=runner.scope.PUBLIC_BASELINE),
    )
    result = SimpleNamespace(root=root, oracle=oracle, rosters=rosters)
    result.run_id = "cpl-2108-prospective-20261218-" + "a" * 24
    result.reserve = {
        "schema": runner.SCHEMA + "reservations.v1",
        "run_id": result.run_id,
        "scope": runner.L3,
        "reserved_at": "2026-12-18T10:01:00Z",
        "exclusive_verified": True,
        "regular_work_blocked": True,
        "reservation_ref": "test-only-reservation",
        "commander_cases": rosters,
    }
    reservation_sha = write(root / runner.RESERVATIONS, result.reserve)
    result.reg = {
        "schema": runner.SCHEMA + "registration.v1",
        "run_id": result.run_id,
        "scope": runner.L3,
        "registered_at": "2026-12-18T10:02:00Z",
        "custodian_id": "test-only-custodian",
        "owner_decision_ref": "test-only-owner",
        "prior_approval_ref": "test-only-approval",
        "catalog_sha256": qk._sha256_file(oracle),
        "intake_sha256": "0" * 64,
        "reservation_sha256": reservation_sha,
    }
    result.reg_sha = write(root / runner.REGISTRATION, result.reg)
    result.kit = root / "kit"
    return result


def cli(f, command, capsys, *opts, expected=0, pin=None):
    args = [
        command,
        "--private-root",
        str(f.root),
        "--oracle",
        str(f.oracle),
        "--registration-sha256",
        pin or f.reg_sha,
        "--expected-run-id",
        f.run_id,
        "--kit-dir",
        str(f.kit),
        *opts,
    ]
    actual = runner.main(args)
    out = capsys.readouterr()
    report = json.loads(out.out)
    assert actual == expected, report
    assert not out.err
    assert report["release_authorized"] is False
    assert "Test fake " not in out.out and not any(
        g in out.out for ids in f.rosters.values() for g in ids
    )
    return report


def attest_dispatch(f, build, **override):
    f.dis = {
        "schema": runner.SCHEMA + "dispatch.v1",
        "run_id": f.run_id,
        "scope": runner.L3,
        "registration_sha256": f.reg_sha,
        "kit_manifest_sha256": build["kit_manifest_sha256"],
        "sealed_at": "2026-12-18T10:03:00Z",
        "custodian_id": f.reg["custodian_id"],
        "prior_exposure_exclusions_verified": True,
        "reservation_verified": True,
        "isolation_verified": True,
        "custodian_verified": True,
        "channels": {
            r: {
                "family_id": f"test-{r}",
                "environment_ref": f"test-env-{r}",
                "delivery_ref": f"test-delivery-{r}",
                "prompt_sha256": qk._sha256_file(f.kit / runner.PROMPTS[r]),
                "packet_sha256": qk._sha256_file(f.kit / f"rater_{r}_nonland_packet.jsonl"),
            }
            for r in runner.SLOTS
        },
        **override,
    }
    f.dis_sha = write(f.root / runner.DISPATCH, f.dis)
    return f.dis_sha


def attest_return(f, **override):
    f.ret = {
        "schema": runner.SCHEMA + "return.v1",
        "run_id": f.run_id,
        "scope": runner.L3,
        "registration_sha256": f.reg_sha,
        "kit_manifest_sha256": f.dis["kit_manifest_sha256"],
        "dispatch_sha256": f.dis_sha,
        "verified_at": "2026-12-18T10:04:00Z",
        "custodian_id": f.reg["custodian_id"],
        "isolation_verified": True,
        "custodian_verified": True,
        "prior_exposure_exclusions_verified": True,
        "c3_c4_counted_as_fresh": False,
        "checks": dict.fromkeys(runner.first.CHECKS, True),
        "option_a_followup_status": "PASS",
        "channels": {
            r: {**f.dis["channels"][r], "response_sha256": qk._sha256_file(f.responses[r])}
            for r in runner.SLOTS
        },
        **override,
    }
    f.ret_sha = write(f.root / runner.RETURNS, f.ret)
    return f.ret_sha


@pytest.fixture
def completed(fake, capsys):
    built = cli(fake, "build", capsys)
    attest_dispatch(fake, built)
    fake.responses = {r: fake.root / f"test-return-{r}.jsonl" for r in runner.SLOTS}
    _write_balanced_nonland_pair(fake.kit, fake.responses["a"], fake.responses["b"])
    attest_return(fake)
    return fake


def adjudicate(f, capsys, deck="chulane", expected=0, swap=False):
    a, b = ("b", "a") if swap else ("a", "b")
    return cli(
        f,
        "adjudicate",
        capsys,
        "--dispatch-sha256",
        f.dis_sha,
        "--return-sha256",
        f.ret_sha,
        "--deck",
        deck,
        "--rater-a-responses",
        str(f.responses[a]),
        "--rater-b-responses",
        str(f.responses[b]),
        expected=expected,
    )


@pytest.mark.parametrize("deck", runner.DECKS)
def test_success_is_l3_only_never_a_release_receipt(completed, capsys, deck):
    f = completed
    assert cli(f, "check-dispatch", capsys, "--dispatch-sha256", f.dis_sha)["status"].endswith(
        "NOT_SENT"
    )
    result = adjudicate(f, capsys, deck)
    assert result["schema"] == runner.REVIEW_SCHEMA
    assert result["deck"] == deck and result["land_lane_hold"] is True
    assert set(result["panel_counts"]) == {f"{deck}_p1", f"{deck}_p2"}
    assert result["qualified_calibration_rows"] == 24 and result["regular_rating_rows"] == 0
    assert "dataset_sha256" not in result and not (f.root / "receipt.json").exists()
    gate = rating_release_gate.evaluate_release_gate(deck, 6, receipt=result)
    assert not gate["nonland_sf_tiers_enabled"] and not gate["land_sf_tiers_enabled"]
    assert result == adjudicate(f, capsys, deck)
    snapshot = qk._verify_kit_snapshot(f.kit)
    assert snapshot.sealed["qualification_profile"] == qk.PROSPECTIVE_PROFILE
    assert "qualification_run" not in snapshot.sealed
    assert not list(f.kit.glob("*land_l[24]*"))


def test_original_adjudicate_rejects_prospective_kit(completed):
    f = completed
    with pytest.raises(ValueError, match="historical adjudicator output path"):
        qk.adjudicate(
            kit_dir=f.kit,
            rater_a_responses=f.responses["a"],
            rater_b_responses=f.responses["b"],
            custodian_attestation=f.root / runner.RETURNS,
            out_receipt=f.root / "receipt.json",
        )
    assert not (f.root / "receipt.json").exists()


def test_no_registration_or_changed_pinned_reservation_cannot_build(fake, capsys):
    assert cli(fake, "build", capsys, expected=2, pin="0" * 64)["status"] == "STOP"
    write(fake.root / runner.RESERVATIONS, {**fake.reserve, "regular_work_blocked": False})
    assert cli(fake, "build", capsys, expected=2)["status"] == "STOP"
    assert not fake.kit.exists()


def test_resealed_cross_commander_registration_cannot_build(fake, capsys):
    roster = {"tam": fake.rosters["chulane"], "chulane": fake.rosters["tam"]}
    fake.reg["reservation_sha256"] = write(
        fake.root / runner.RESERVATIONS, {**fake.reserve, "commander_cases": roster}
    )
    fake.reg_sha = write(fake.root / runner.REGISTRATION, fake.reg)
    result = cli(fake, "build", capsys, expected=2)
    assert "approved cases per commander" in result["reason"] and not fake.kit.exists()


def test_old_manifest_substitution_fails_even_with_recomputed_file_hash(completed, capsys):
    f = completed
    path = f.kit / "custodian_sealed_manifest.json"
    legacy = json.loads(path.read_text(encoding="utf-8"))
    del legacy["qualification_profile"], legacy["prospective_binding"]
    write(path, legacy)
    table = "".join(
        f"{qk._sha256_file(p)}  {p.name}\n"
        for p in sorted(f.kit.iterdir())
        if p.name != "MANIFEST.sha256"
    )
    (f.kit / "MANIFEST.sha256").write_text(table, encoding="utf-8")
    assert adjudicate(f, capsys, expected=2)["status"] == "STOP"


@pytest.mark.parametrize(
    "tamper", ["another_run", "only_old_dispatch", "swap_role", "silently_relax_followup"]
)
def test_replayed_or_mutated_return_cannot_pass(completed, capsys, tamper):
    f = completed
    if tamper == "another_run":
        attest_return(f, run_id="cpl-2108-prospective-20261218-" + "b" * 24)
    elif tamper == "only_old_dispatch":
        attest_return(f, dispatch_sha256="f" * 64)
    elif tamper == "silently_relax_followup":
        attest_return(f, option_a_followup_status="NOT_RUN")
    assert adjudicate(f, capsys, expected=2, swap=tamper == "swap_role")["status"] == "STOP"


def test_resealed_distinct_families_in_same_environment_cannot_dispatch(completed, capsys):
    f = completed
    f.dis["channels"]["b"]["environment_ref"] = "TEST-ENV-A"
    f.dis_sha = write(f.root / runner.DISPATCH, f.dis)
    result = cli(f, "check-dispatch", capsys, "--dispatch-sha256", f.dis_sha, expected=2)
    assert "environments must be distinct" in result["reason"]


def test_other_commanders_panel_failure_cannot_clear_requested_deck(completed, capsys):
    f = completed
    sealed = qk._verify_kit_snapshot(f.kit).sealed
    bad_aliases = {
        r["alias_b"]
        for r in sealed["records"]
        if r["commander"] == "chulane" and r["panel_number"] == 1
    }
    rows = [json.loads(line) for line in f.responses["b"].read_text().splitlines()]
    for row in rows:
        if row["alias_id"] in bad_aliases:
            row["h_base"] = 0
    f.responses["b"].write_text("".join(json.dumps(row) + "\n" for row in rows))
    attest_return(f)
    report = adjudicate(f, capsys, deck="tam", expected=2)
    assert "four nonland panel gates" in report["reason"]


def test_prompt_must_be_in_manifest_and_bound_to_dispatch(completed, capsys):
    f = completed
    f.dis["channels"]["a"]["prompt_sha256"] = "0" * 64
    f.dis_sha = write(f.root / runner.DISPATCH, f.dis)
    result = cli(f, "check-dispatch", capsys, "--dispatch-sha256", f.dis_sha, expected=2)
    assert "packet and prompt" in result["reason"]
    manifest = f.kit / "MANIFEST.sha256"
    lines = manifest.read_text(encoding="utf-8").splitlines()
    manifest.write_text(
        "\n".join(line for line in lines if not line.endswith(runner.PROMPTS["a"])) + "\n"
    )
    result = cli(f, "check-dispatch", capsys, "--dispatch-sha256", f.dis_sha, expected=2)
    assert "entire kit including prompts" in result["reason"]


def test_predated_dispatch_rejected_by_exact_manifest_generation_time(completed, capsys):
    f = completed
    f.dis["sealed_at"] = "2026-12-18T10:02:15Z"
    f.dis_sha = write(f.root / runner.DISPATCH, f.dis)
    result = cli(f, "check-dispatch", capsys, "--dispatch-sha256", f.dis_sha, expected=2)
    assert "chronological" in result["reason"]


def test_legacy_reseal_cannot_strip_prospective_identity_and_reuse_original_aliases(completed):
    f = completed
    path = f.kit / "custodian_sealed_manifest.json"
    legacy = json.loads(path.read_text(encoding="utf-8"))
    del legacy["qualification_profile"], legacy["prospective_binding"]
    legacy["seed"] = "legacy-looking-seed"
    write(path, legacy)
    (f.kit / "PROSPECTIVE_PRIVATE.md").unlink()
    table = "".join(
        f"{qk._sha256_file(p)}  {p.name}\n"
        for p in sorted(f.kit.iterdir())
        if p.name != "MANIFEST.sha256"
    )
    (f.kit / "MANIFEST.sha256").write_text(table, encoding="utf-8")
    with pytest.raises(ValueError, match="historical adjudicator output path"):
        qk.adjudicate(
            kit_dir=f.kit,
            rater_a_responses=f.responses["a"],
            rater_b_responses=f.responses["b"],
            custodian_attestation=f.root / runner.RETURNS,
            out_receipt=f.root / "receipt.json",
        )
    assert not (f.root / "receipt.json").exists()


def test_coherently_resealed_alternative_prompt_cannot_pass(completed, capsys):
    f = completed
    path = f.kit / runner.PROMPTS["a"]
    path.write_text("test altered rubric without fixed anchors\n", encoding="utf-8")
    table = "".join(
        f"{qk._sha256_file(p)}  {p.name}\n"
        for p in sorted(f.kit.iterdir())
        if p.name != "MANIFEST.sha256"
    )
    manifest = f.kit / "MANIFEST.sha256"
    manifest.write_text(table, encoding="utf-8")
    f.dis["kit_manifest_sha256"] = qk._sha256_file(manifest)
    f.dis["channels"]["a"]["prompt_sha256"] = qk._sha256_file(path)
    f.dis_sha = write(f.root / runner.DISPATCH, f.dis)
    result = cli(f, "check-dispatch", capsys, "--dispatch-sha256", f.dis_sha, expected=2)
    assert "canonical L3 rubric" in result["reason"]


def test_public_kit_and_original_return_paths_are_blocked(completed, capsys):
    f = completed
    f.kit.chmod(0o755)
    result = cli(f, "check-dispatch", capsys, "--dispatch-sha256", f.dis_sha, expected=2)
    assert "not access-restricted" in result["reason"]
    f.kit.chmod(0o700)
    public = f.root / "test-overexposed-return"
    public.mkdir(mode=0o755)
    copied = public / "copy.jsonl"
    copied.write_bytes(f.responses["a"].read_bytes())
    f.responses["a"] = copied
    result = adjudicate(f, capsys, expected=2)
    assert "not access-restricted" in result["reason"]
    public.chmod(0o700)
    (public / ".git").write_text("gitdir: fake-only\n", encoding="utf-8")
    result = adjudicate(f, capsys, expected=2)
    assert "outside Git worktrees" in result["reason"]


def test_unsupported_permission_platform_stops_before_any_registration_access(
    fake, capsys, monkeypatch
):
    monkeypatch.setattr(runner, "_POSIX_PRIVATE_PATHS", False)
    result = cli(fake, "build", capsys, expected=2)
    assert "POSIX private-directory" in result["reason"] and not fake.kit.exists()


def use_real_exclusion_union(monkeypatch, f, reserved_id=None):
    """Run the unstubbed exclusion proof on synthetic history; one rostered id may be reserved."""
    hist = {oid(2_000_000 + n) for n in range(3_299)}
    groups = {
        "historic_working_before_run1": hist,
        "run1": {oid(3_000_000 + n) for n in range(63)},
        "run2": {oid(4_000_000 + n) for n in range(48)},
        "other_preexisting": set(),
        "current_reservations": {reserved_id} if reserved_id else set(),
    }
    public = frozenset(oid(5_000_000 + n) for n in range(9_111 - len(hist)))
    monkeypatch.setattr(
        runner.scope, "_scopes", lambda *a: ({d: set(i) for d, i in f.rosters.items()}, groups)
    )
    monkeypatch.setattr(runner.scope, "_checked_exclusion_union", REAL_EXCLUSION_UNION)
    monkeypatch.setattr(
        qk.qr,
        "collect_exposed_oracle_ids",
        lambda **_: SimpleNamespace(
            all_ids=set(), public_ids=public, breakdown=runner.scope.PUBLIC_BASELINE
        ),
    )


def test_unreserved_synthetic_history_still_builds_through_the_real_exclusion_proof(
    fake, capsys, monkeypatch
):
    use_real_exclusion_union(monkeypatch, fake)
    assert cli(fake, "build", capsys)["status"] == "PROSPECTIVE_KIT_PREPARED_NOT_DISPATCHED"


@pytest.mark.parametrize("deck", runner.DECKS)
def test_reserved_case_inside_the_excluded_set_stops_as_already_exposed(
    fake, capsys, monkeypatch, deck
):
    use_real_exclusion_union(monkeypatch, fake, reserved_id=fake.rosters[deck][5])
    result = cli(fake, "build", capsys, expected=2)
    assert result["reason"] == "a reserved case is already exposed or in another reservation"
    assert not fake.kit.exists()
