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
    result = cli(fake, "build", capsys, expected=2, pin="0" * 64)
    assert result["reason"] == "same-byte proof failed: prospective-registration.json"
    write(fake.root / runner.RESERVATIONS, {**fake.reserve, "regular_work_blocked": False})
    result = cli(fake, "build", capsys, expected=2)
    assert result["reason"] == "same-byte proof failed: prospective-reservations.json"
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
    reason = adjudicate(f, capsys, expected=2)["reason"]
    assert reason == "historical or different prospective kit cannot be substituted"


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
    result = adjudicate(f, capsys, expected=2, swap=tamper == "swap_role")
    assert result["reason"] == (
        "returned bytes do not match independently confirmed response pin"
        if tamper == "swap_role"
        else RETURN_STOP
    )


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


# --- G2: one tampered field at a time, each with its specific STOP reason -------------------

CHANNEL_BOUND = "delivery channel is not bound to its exact blind packet and prompt"
REG_STOP = "reservation is not exclusive and pre-registered for this run"
DISPATCH_STOP = "independent pre-dispatch custody, reservations, or run bindings are missing"
RETURN_STOP = "independent return attestation is missing, unbound, or replayed"
CHECKS_STOP = "the unchanged six checks are required"
NOT_TRUE = (False, 1, "true", None)


def reseal_registration(f, reserve=None, reg=None):
    """Re-pin the reservation and registration the way an attacker with file access could."""
    f.reserve = {**f.reserve, **(reserve or {})}
    f.reg = {**f.reg, **(reg or {})}
    f.reg["reservation_sha256"] = write(f.root / runner.RESERVATIONS, f.reserve)
    f.reg_sha = write(f.root / runner.REGISTRATION, f.reg)


def reseal_dispatch(f, **override):
    f.dis = {**f.dis, **override}
    f.dis_sha = write(f.root / runner.DISPATCH, f.dis)


def stop_dispatch(f, capsys, reason):
    result = cli(f, "check-dispatch", capsys, "--dispatch-sha256", f.dis_sha, expected=2)
    assert result["reason"] == reason
    return result


def stop_return(f, capsys, reason, **kw):
    observed = adjudicate(f, capsys, expected=2, **kw)["reason"]
    assert observed == reason
    return observed


@pytest.mark.parametrize(
    ("reserve", "reg", "reason"),
    [
        *[
            ({k: v}, {}, REG_STOP)
            for k in ("exclusive_verified", "regular_work_blocked")
            for v in NOT_TRUE
        ],
        ({"reserved_at": "2026-12-18T10:02:01Z"}, {}, REG_STOP),
        ({"run_id": "cpl-2108-prospective-20261218-" + "b" * 24}, {}, REG_STOP),
        ({"scope": "full"}, {}, REG_STOP),
        ({}, {"run_id": "cpl-2108-prospective-20261218-" + "b" * 24}, "registration is not for"),
        ({}, {"scope": "full"}, "registration is not for"),
        ({}, {"catalog_sha256": "0" * 64}, "registration is not for"),
        ({}, {"registered_at": "2026-12-18T09:59:00Z"}, "predates the pinned Oracle source"),
        ({}, {"registered_at": "2026-12-18T10:02:00"}, "UTC custody time is required"),
        ({}, {"custodian_id": " "}, "missing custody or delivery reference"),
        ({}, {"owner_decision_ref": None}, "missing custody or delivery reference"),
        ({}, {"prior_approval_ref": ""}, "missing custody or delivery reference"),
        ({"reservation_ref": ""}, {}, "missing custody or delivery reference"),
    ],
)
def test_each_tampered_registration_or_reservation_field_stops_with_its_reason(
    fake, capsys, reserve, reg, reason
):
    reseal_registration(fake, reserve, reg)
    result = cli(fake, "build", capsys, expected=2)
    assert reason in result["reason"] and not fake.kit.exists()


def test_reservation_at_the_registration_instant_is_still_pre_registered(fake, capsys):
    reseal_registration(fake, {"reserved_at": fake.reg["registered_at"]})
    assert cli(fake, "build", capsys)["status"] == "PROSPECTIVE_KIT_PREPARED_NOT_DISPATCHED"


def test_reservation_must_fix_exactly_both_rosters(fake, capsys):
    reseal_registration(fake, {"commander_cases": {"chulane": fake.rosters["chulane"]}})
    assert "fix both commander rosters" in cli(fake, "build", capsys, expected=2)["reason"]
    reseal_registration(
        fake, {"commander_cases": {**fake.rosters, "chulane": fake.rosters["chulane"][:-1]}}
    )
    assert "24 distinct approved cases" in cli(fake, "build", capsys, expected=2)["reason"]


def swap_across_decks(f, monkeypatch):
    """Swap one card of a different stratum between the commanders; approve both for both."""
    cards = runner.scope._catalog(f.oracle)
    by_stratum = {
        d: {qk._classify_nonland_stratum(cards[o]): o for o in reversed(ids)}
        for d, ids in f.rosters.items()
    }
    strata = sorted(set(by_stratum["chulane"]))
    a, b = by_stratum["chulane"][strata[0]], by_stratum["tam"][strata[1]]
    both = {oid_ for ids in f.rosters.values() for oid_ in ids}
    monkeypatch.setattr(
        runner.scope, "_scopes", lambda *args: ({d: set(both) for d in runner.DECKS}, {})
    )
    swapped = {
        "chulane": sorted({*f.rosters["chulane"], b} - {a}),
        "tam": sorted({*f.rosters["tam"], a} - {b}),
    }
    reseal_registration(f, {"commander_cases": swapped})


def test_roster_that_misses_the_fixed_strata_cannot_build(fake, capsys, monkeypatch):
    swap_across_decks(fake, monkeypatch)
    result = cli(fake, "build", capsys, expected=2)
    assert result["reason"] == "reserved cases do not meet the fixed strata"
    assert not fake.kit.exists()


def test_rosters_sharing_one_case_cannot_build_even_if_both_are_approved(fake, capsys, monkeypatch):
    both = {i for ids in fake.rosters.values() for i in ids}
    monkeypatch.setattr(
        runner.scope, "_scopes", lambda *args: ({d: set(both) for d in runner.DECKS}, {})
    )
    shared = {**fake.rosters, "tam": sorted({*fake.rosters["tam"][1:], fake.rosters["chulane"][0]})}
    reseal_registration(fake, {"commander_cases": shared})
    result = cli(fake, "build", capsys, expected=2)
    assert "24 distinct approved cases per commander" in result["reason"]
    assert not fake.kit.exists()


def test_reserved_case_must_be_a_catalogued_legal_nonland(fake, capsys, monkeypatch):
    ghost = oid(9_999)
    rosters = {**fake.rosters, "chulane": sorted({*fake.rosters["chulane"][1:], ghost})}
    monkeypatch.setattr(
        runner.scope, "_scopes", lambda *a: ({d: {*i, ghost} for d, i in rosters.items()}, {})
    )
    reseal_registration(fake, {"commander_cases": rosters})
    result = cli(fake, "build", capsys, expected=2)
    assert result["reason"] == "reserved case is not a legal nonland for its approved commander"


@pytest.mark.parametrize(
    "key",
    [
        "prior_exposure_exclusions_verified",
        "reservation_verified",
        "isolation_verified",
        "custodian_verified",
    ],
)
@pytest.mark.parametrize("value", NOT_TRUE)
def test_each_dispatch_attestation_flag_must_be_exactly_true(completed, capsys, key, value):
    reseal_dispatch(completed, **{key: value})
    assert stop_dispatch(completed, capsys, DISPATCH_STOP)["reason"] == DISPATCH_STOP


@pytest.mark.parametrize(
    "override",
    [
        {"run_id": "cpl-2108-prospective-20261218-" + "b" * 24},
        {"registration_sha256": "f" * 64},
        {"scope": "full"},
        {"kit_manifest_sha256": "f" * 64},
        {"custodian_id": "someone-else"},
        {"sealed_at": "2026-12-18T10:01:59Z"},
    ],
)
def test_each_dispatch_binding_field_stops_with_the_custody_reason(completed, capsys, override):
    reseal_dispatch(completed, **override)
    assert stop_dispatch(completed, capsys, DISPATCH_STOP)["reason"] == DISPATCH_STOP


def test_dispatch_custodian_comparison_ignores_case_only(completed, capsys):
    reseal_dispatch(completed, custodian_id="  TEST-ONLY-CUSTODIAN ")
    assert cli(completed, "check-dispatch", capsys, "--dispatch-sha256", completed.dis_sha)


def test_dispatch_at_the_exact_kit_creation_instant_is_chronological(completed, capsys):
    made = qk._verify_kit_snapshot(completed.kit).sealed["generated_at_utc"]
    reseal_dispatch(completed, sealed_at=made)
    status = cli(completed, "check-dispatch", capsys, "--dispatch-sha256", completed.dis_sha)
    assert status["status"] == "PROSPECTIVE_DISPATCH_PROOF_CHECKED_NOT_SENT"


@pytest.mark.parametrize("key", ["family_id", "environment_ref", "delivery_ref"])
def test_dispatch_channels_must_differ_in_every_reference(completed, capsys, key):
    channels = json.loads(json.dumps(completed.dis["channels"]))
    channels["b"][key] = channels["a"][key].upper()
    reseal_dispatch(completed, channels=channels)
    result = stop_dispatch(
        completed, capsys, "families, delivery references and environments must be distinct"
    )
    assert result["status"] == "STOP"


@pytest.mark.parametrize(
    ("mutate", "reason"),
    [
        (lambda c: c.pop("b"), "both independent delivery channels are required"),
        (lambda c: c.update(c="x"), "both independent delivery channels are required"),
        (lambda c: c["a"].update(extra="x"), "invalid independent delivery channel"),
        (lambda c: c["b"].pop("family_id"), "invalid independent delivery channel"),
        (lambda c: c["a"].update(packet_sha256="0" * 64), CHANNEL_BOUND),
        (lambda c: c["b"].update(prompt_sha256="0" * 64), CHANNEL_BOUND),
        (
            lambda c: c["b"].update(packet_sha256=c["a"]["packet_sha256"]),
            CHANNEL_BOUND,
        ),
    ],
)
def test_dispatch_channel_shape_and_bindings_are_enforced(completed, capsys, mutate, reason):
    channels = json.loads(json.dumps(completed.dis["channels"]))
    mutate(channels)
    reseal_dispatch(completed, channels=channels)
    assert stop_dispatch(completed, capsys, reason)["reason"] == reason


@pytest.mark.parametrize(
    "key", ["custodian_verified", "isolation_verified", "prior_exposure_exclusions_verified"]
)
@pytest.mark.parametrize("value", NOT_TRUE)
def test_each_return_attestation_flag_must_be_exactly_true(completed, capsys, key, value):
    attest_return(completed, **{key: value})
    assert stop_return(completed, capsys, RETURN_STOP) == RETURN_STOP


@pytest.mark.parametrize("value", [True, 0, None, "false"])
def test_return_must_not_count_the_public_controls_as_fresh(completed, capsys, value):
    attest_return(completed, c3_c4_counted_as_fresh=value)
    assert stop_return(completed, capsys, RETURN_STOP) == RETURN_STOP


@pytest.mark.parametrize("value", ["NOT_RUN", "FAIL", "pass", "PASS ", True, None])
def test_return_requires_the_followup_status_to_be_exactly_pass(completed, capsys, value):
    attest_return(completed, option_a_followup_status=value)
    assert stop_return(completed, capsys, RETURN_STOP) == RETURN_STOP


@pytest.mark.parametrize(
    "override",
    [
        {"custodian_id": "someone-else"},
        {"verified_at": "2026-12-18T10:03:00Z"},  # equal to dispatch.sealed_at: not after
        {"verified_at": "2026-12-18T10:02:00Z"},
        {"verified_at": "2026-12-18T10:04:00"},
        {"registration_sha256": "f" * 64},
        {"kit_manifest_sha256": "f" * 64},
        {"scope": "full"},
    ],
)
def test_each_return_binding_field_stops_with_the_replay_reason(completed, capsys, override):
    key = next(iter(override))
    if key == "verified_at" and not override[key].endswith("Z"):
        attest_return(completed, **override)
        assert (
            stop_return(completed, capsys, "UTC custody time is required")
            == "UTC custody time is required"
        )
        return
    attest_return(completed, **override)
    assert stop_return(completed, capsys, RETURN_STOP) == RETURN_STOP


def test_return_verified_one_second_after_dispatch_is_accepted(completed, capsys):
    attest_return(completed, verified_at="2026-12-18T10:03:01Z")
    assert adjudicate(completed, capsys)["status"].endswith("NO_RELEASE")


@pytest.mark.parametrize("check", sorted(runner.first.CHECKS))
@pytest.mark.parametrize("value", [False, "true", 1, None])
def test_each_of_the_six_checks_must_be_exactly_true(completed, capsys, check, value):
    attest_return(completed, checks={**dict.fromkeys(runner.first.CHECKS, True), check: value})
    assert stop_return(completed, capsys, CHECKS_STOP) == CHECKS_STOP


@pytest.mark.parametrize("shape", ["missing", "extra", "list", "none"])
def test_checks_must_be_exactly_the_six_unchanged_names(completed, capsys, shape):
    checks = dict.fromkeys(runner.first.CHECKS, True)
    if shape == "missing":
        checks.pop(sorted(checks)[0])
    elif shape == "extra":
        checks["silently_added_check"] = True
    attest_return(completed, checks={"list": [True] * 6, "none": None}.get(shape, checks))
    assert stop_return(completed, capsys, CHECKS_STOP) == CHECKS_STOP


def test_return_channels_must_cover_both_slots_and_stay_bound_to_dispatch(completed, capsys):
    f = completed
    good = json.loads(json.dumps(f.ret["channels"]))
    attest_return(f, channels={"a": good["a"]})
    assert (
        stop_return(f, capsys, "both independently confirmed responses are required")
        == "both independently confirmed responses are required"
    )
    for mutate in (
        lambda c: c["b"].update(family_id="other-family"),
        lambda c: c["a"].update(packet_sha256="0" * 64),
        lambda c: c["a"].update(extra="x"),
        lambda c: c["b"].pop("response_sha256"),
    ):
        channels = json.loads(json.dumps(good))
        mutate(channels)
        attest_return(f, channels=channels)
        assert (
            stop_return(f, capsys, "returned response is not bound to its original delivery slot")
            == "returned response is not bound to its original delivery slot"
        )


def test_response_bytes_must_match_the_confirmed_pin(completed, capsys):
    f = completed
    f.responses["a"].write_text(f.responses["a"].read_text() + "\n")
    assert (
        stop_return(f, capsys, "returned bytes do not match independently confirmed response pin")
        == "returned bytes do not match independently confirmed response pin"
    )


def test_identical_response_files_cannot_establish_two_observations(completed, capsys):
    f = completed
    f.responses["b"].write_bytes(f.responses["a"].read_bytes())
    attest_return(f)
    assert f.ret["channels"]["a"]["response_sha256"] == f.ret["channels"]["b"]["response_sha256"]
    stop_return(f, capsys, "identical return files cannot establish two observations")


# --- G3: kit identity, seed and alias bindings -----------------------------------------------

SEALED = "custodian_sealed_manifest.json"
MALFORMED = "malformed prospective L3 kit profile"
KIT_IDENTITY = "historical or different prospective kit cannot be substituted"


def reseal_manifest(kit):
    table = "".join(
        f"{qk._sha256_file(p)}  {p.name}\n"
        for p in sorted(kit.iterdir())
        if p.name != "MANIFEST.sha256"
    )
    (kit / "MANIFEST.sha256").write_text(table, encoding="utf-8")


def tamper_sealed(kit, mutate):
    """Rewrite the custodian manifest and recompute the manifest hashes: a coherent reseal."""
    path = kit / SEALED
    sealed = json.loads(path.read_text(encoding="utf-8"))
    mutate(sealed)
    write(path, sealed)
    reseal_manifest(kit)


def test_untampered_prospective_snapshot_verifies(completed):
    sealed = qk._verify_kit_snapshot(completed.kit).sealed
    assert sealed["seed"] == qk._prospective_seed(sealed["prospective_binding"])


@pytest.mark.parametrize(
    "mutate",
    [
        lambda s: s.update(seed="legacy-looking-seed"),
        lambda s: s.update(seed=s["seed"] + "x"),
        lambda s: s["prospective_binding"].update(registration_sha256="f" * 64),
        lambda s: s["prospective_binding"].update(
            run_id="cpl-2108-prospective-20261218-" + "b" * 24
        ),
        lambda s: s.update(qualification_profile="prospective_nonland_l3_v2"),
        lambda s: s.pop("qualification_profile"),
        lambda s: s.update(qualification_run=2),
        lambda s: s.update(kit_scope="full"),
    ],
)
def test_snapshot_rejects_a_resealed_prospective_profile_seed_or_scope(completed, mutate):
    tamper_sealed(completed.kit, mutate)
    with pytest.raises(ValueError, match=MALFORMED):
        qk._verify_kit_snapshot(completed.kit)


def test_snapshot_rejects_an_invalid_binding_shape(completed):
    tamper_sealed(completed.kit, lambda s: s["prospective_binding"].update(extra="x"))
    with pytest.raises(ValueError, match="invalid sealed prospective binding"):
        qk._verify_kit_snapshot(completed.kit)


def test_snapshot_rejects_a_manifest_that_does_not_seal_the_kit_files(completed):
    f = completed
    packet = f.kit / "rater_a_nonland_packet.jsonl"
    packet.write_bytes(packet.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="sha256 mismatch for kit file"):
        qk._verify_kit_snapshot(f.kit)
    (f.kit / "MANIFEST.sha256").unlink()
    with pytest.raises(ValueError, match=r"missing MANIFEST\.sha256"):
        qk._verify_kit_snapshot(f.kit)


def test_snapshot_rejects_packet_hash_disagreement_with_the_manifest(completed):
    def mutate(sealed):
        sealed["packet_hashes"]["rater_a_nonland_packet.jsonl"] = "0" * 64

    tamper_sealed(completed.kit, mutate)
    with pytest.raises(ValueError, match=r"packet hash mismatch between MANIFEST\.sha256"):
        qk._verify_kit_snapshot(completed.kit)


def test_snapshot_rejects_aliases_derived_with_the_historical_prefix(completed):
    """A fully self-consistent kit using 'r' aliases instead of 'rp' fails only the binding."""
    f = completed
    sealed = json.loads((f.kit / SEALED).read_text(encoding="utf-8"))
    swaps = {}
    for rec in sealed["records"]:
        if rec.get("track") != "track1_nonland":
            continue
        for suffix in ("a", "b"):
            wrong = qk._make_alias(
                f"r{suffix}-nl", suffix.upper(), rec["oracle_id"], sealed["seed"]
            )
            assert rec[f"alias_{suffix}"] != wrong
            swaps[rec[f"alias_{suffix}"]] = wrong
    for path in f.kit.iterdir():
        if path.name == "MANIFEST.sha256":
            continue
        text = path.read_text(encoding="utf-8")
        for old, new in swaps.items():
            text = text.replace(old, new)
        path.write_text(text, encoding="utf-8")
    sealed = json.loads((f.kit / SEALED).read_text(encoding="utf-8"))
    sealed["packet_hashes"] = {n: qk._sha256_file(f.kit / n) for n in sealed["packet_hashes"]}
    write(f.kit / SEALED, sealed)
    reseal_manifest(f.kit)
    with pytest.raises(ValueError, match="sealed Run-2 aliases do not match the real-card rows"):
        qk._verify_kit_snapshot(f.kit)


def test_real_alias_binding_uses_the_prospective_prefix_and_the_sealed_seed(completed):
    sealed = qk._verify_kit_snapshot(completed.kit).sealed
    qk._verify_run2_real_alias_bindings(sealed)
    mismatch = "do not match the real-card rows"

    def first_nonland(copy):
        return next(r for r in copy["records"] if r["track"] == "track1_nonland")

    cases = (
        (lambda c: c.update(seed="another-seed"), mismatch),
        (lambda c: c.pop("seed"), "requires a seed"),
        (lambda c: c.update(qualification_profile="historical"), mismatch),
        (lambda c: first_nonland(c).update(alias_a=first_nonland(c)["alias_b"]), mismatch),
        (lambda c: first_nonland(c).update(alias_b="x" + first_nonland(c)["alias_b"]), mismatch),
        (lambda c: first_nonland(c).update(oracle_id=""), "missing or duplicate Oracle ID"),
    )
    for mutate, reason in cases:
        copy = json.loads(json.dumps(sealed))
        mutate(copy)
        with pytest.raises(ValueError, match=reason):
            qk._verify_run2_real_alias_bindings(copy)


def test_build_kit_refuses_a_prospective_binding_that_is_not_the_sealed_seed(completed, tmp_path):
    f = completed
    binding = qk._verify_kit_snapshot(f.kit).sealed["prospective_binding"]
    base = {
        "chulane_relevant_jsonl": tmp_path / "unused-a.jsonl",
        "tam_relevant_jsonl": tmp_path / "unused-b.jsonl",
        "oracle_path": f.oracle,
        "out_dir": tmp_path / "unused-kit",
        "prospective_binding": binding,
    }
    good = {"seed": qk._prospective_seed(binding), "kit_scope": runner.L3}
    for override in (
        {"seed": "cpl-2108-kit-20261217"},
        {"seed": good["seed"] + "x"},
        {"kit_scope": "full"},
        {"qualification_run": 2},
    ):
        with pytest.raises(ValueError, match="prospective profile is separate from historical"):
            qk.build_kit(**base, **{**good, **override})
    with pytest.raises(ValueError, match="invalid sealed prospective binding"):
        qk.build_kit(**{**base, "prospective_binding": {"run_id": "x"}}, **good)
    assert not (tmp_path / "unused-kit").exists()


def test_build_kit_into_an_existing_nonempty_prospective_directory_is_refused(completed, tmp_path):
    f = completed
    binding = qk._verify_kit_snapshot(f.kit).sealed["prospective_binding"]
    with pytest.raises(ValueError, match="new or empty kit directory"):
        qk.build_kit(
            chulane_relevant_jsonl=tmp_path / "unused-a.jsonl",
            tam_relevant_jsonl=tmp_path / "unused-b.jsonl",
            oracle_path=f.oracle,
            out_dir=f.kit,
            seed=qk._prospective_seed(binding),
            kit_scope=runner.L3,
            prospective_binding=binding,
        )


def test_snapshot_rejects_a_prospective_kit_that_claims_track_two(completed):
    tamper_sealed(completed.kit, lambda s: s.update(track2_included=True))
    with pytest.raises(ValueError, match="kit scope and Track 2 metadata disagree"):
        qk._verify_kit_snapshot(completed.kit)


def test_runner_rejects_a_valid_kit_bound_to_another_run(completed, capsys):
    """A genuine, self-consistent kit for a different run identity cannot be substituted."""
    f = completed
    f.kit.rename(f.root / "original-kit")
    binding = {
        "run_id": "cpl-2108-prospective-20261218-" + "b" * 24,
        "registration_sha256": f.reg_sha,
    }
    inputs = {}
    for deck, ids in f.rosters.items():
        inputs[deck] = f.root / f"other-{deck}.jsonl"
        inputs[deck].write_text(
            "".join(
                json.dumps({"oracle_id": i, "color_identity": "G"}) + "\n" for i in sorted(ids)
            ),
            encoding="utf-8",
        )
    f.kit.mkdir(mode=0o700)
    qk.build_kit(
        chulane_relevant_jsonl=inputs["chulane"],
        tam_relevant_jsonl=inputs["tam"],
        oracle_path=f.oracle,
        out_dir=f.kit,
        seed=qk._prospective_seed(binding),
        kit_scope=runner.L3,
        prospective_binding=binding,
    )
    assert qk._verify_kit_snapshot(f.kit).sealed["prospective_binding"] == binding
    result = cli(f, "check-dispatch", capsys, "--dispatch-sha256", f.dis_sha, expected=2)
    assert result["reason"] == KIT_IDENTITY


@pytest.mark.parametrize("extra", ["notes.txt", "rater_c_nonland_packet.jsonl"])
def test_runner_rejects_an_unsealed_extra_file_in_the_kit(completed, capsys, extra):
    (completed.kit / extra).write_text("not sealed\n", encoding="utf-8")
    result = cli(
        completed, "check-dispatch", capsys, "--dispatch-sha256", completed.dis_sha, expected=2
    )
    assert result["reason"] == "historical or incomplete prospective kit inventory"


def test_runner_rejects_a_kit_symlink_and_a_missing_prompt(completed, capsys):
    f = completed
    (f.kit / "link").symlink_to(f.kit / runner.PROMPTS["a"])
    result = cli(f, "check-dispatch", capsys, "--dispatch-sha256", f.dis_sha, expected=2)
    assert result["reason"] == "unavailable kit or unsafe kit entry"
    (f.kit / "link").unlink()
    (f.kit / runner.PROMPTS["b"]).unlink()
    result = cli(f, "check-dispatch", capsys, "--dispatch-sha256", f.dis_sha, expected=2)
    assert result["reason"] == "historical or incomplete prospective kit inventory"
