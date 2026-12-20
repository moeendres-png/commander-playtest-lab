from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from scripts.analysis import qualification_kit_2108 as qk

from tests.unit.test_qualification_kit_2108 import (
    _copy_and_reseal_kit,
    _scaling_for_direction,
    _valid_attestation_payload,
    _write_balanced_nonland_pair,
    _write_blind_responses,
)


def _oid(n: int) -> str:
    return f"{n:08x}-0000-4000-8000-000000000000"


@pytest.fixture
def prepared(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    paths = {name: tmp_path / f"{name}.jsonl" for name in ("chulane", "tam")}
    cards: dict[str, dict[str, Any]] = {}
    for deck, first in (("chulane", 1_000), ("tam", 2_000)):
        rows = []
        groups = [("Creature", "Flying", 60)]
        if deck == "tam":
            groups += [("Land", "{T}: Add {C}.", 30)]
        for type_line, rules, count in groups:
            for n in range(first + len(rows), first + len(rows) + count):
                oid = _oid(n)
                row = dict(oracle_id=oid, name=f"Synthetic {n:05d}", type_line=type_line)
                rows.append(row)
                cards[oid] = {**row, "oracle_text": rules}
        paths[deck].write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    monkeypatch.setattr(qk.cpf, "load_oracle_cards", lambda _: cards)
    monkeypatch.setattr(
        qk.qr, "collect_exposed_oracle_ids", lambda **_: SimpleNamespace(all_ids=set())
    )
    kwargs = dict(
        chulane_relevant_jsonl=paths["chulane"],
        tam_relevant_jsonl=paths["tam"],
        oracle_path=tmp_path / "synthetic-only",
        seed="same-synthetic-seed",
    )
    prev_dir = tmp_path / "previous"
    qk.build_kit(**kwargs, out_dir=prev_dir)
    previous = qk._verify_kit_manifest(prev_dir)
    ids = {
        str(r["oracle_id"]).casefold()
        for r in previous["records"]
        if r["track"] in {"track1_nonland", "track2_holdout"}
    }
    assert len(ids) == 63
    register = tmp_path / "run1.json"
    register.write_text(
        json.dumps({"schema": qk.SCHEMA_RUN1_EXCLUSIONS, "oracle_ids": sorted(ids)}),
        encoding="utf-8",
    )
    return dict(
        kw=kwargs,
        previous=prev_dir,
        ids=ids,
        register=register,
        digest=qk._sha256_file(register),
    )


def _build(prepared: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    return qk.build_kit(
        **prepared["kw"],
        out_dir=out_dir,
        qualification_run=2,
        run1_exclusions=prepared["register"],
        run1_exclusions_sha256=prepared["digest"],
    )


def _adjudicate(kit_dir: Path, tmp_path: Path, **opts: Any) -> dict[str, Any]:
    return qk.adjudicate(
        kit_dir=kit_dir,
        rater_a_responses=tmp_path / "a.jsonl",
        rater_b_responses=tmp_path / "b.jsonl",
        custodian_attestation=tmp_path / "att.json",
        out_receipt=tmp_path / "receipt.json",
        **opts,
    )


def test_run2_requires_private_pinned_complete_register(
    tmp_path: Path, prepared: dict[str, Any]
) -> None:
    out_dir = tmp_path / "new"
    kw = dict(prepared["kw"], out_dir=out_dir, qualification_run=2)
    with pytest.raises(ValueError, match="requires the private Run-1 register"):
        qk.build_kit(**kw)
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        qk.build_kit(**kw, run1_exclusions=prepared["register"], run1_exclusions_sha256="a" * 64)
    with pytest.raises(ValueError, match="outside the packet directory"):
        qk.build_kit(
            **kw, run1_exclusions=out_dir / "private.json", run1_exclusions_sha256="a" * 64
        )
    ids = sorted(prepared["ids"])
    register = prepared["register"]
    register.write_text(
        json.dumps({"schema": qk.SCHEMA_RUN1_EXCLUSIONS, "oracle_ids": ids[:-1]}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="all 63"):
        qk.build_kit(
            **kw, run1_exclusions=register, run1_exclusions_sha256=qk._sha256_file(register)
        )
    register.write_text(
        json.dumps(
            {"schema": qk.SCHEMA_RUN1_EXCLUSIONS, "oracle_ids": [*ids[:-1], ids[0].upper()]}
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="duplicate Oracle ID"):
        qk.build_kit(
            **kw, run1_exclusions=register, run1_exclusions_sha256=qk._sha256_file(register)
        )
    assert not out_dir.exists()


@pytest.mark.parametrize("track", ["track1_nonland", "track2_holdout"])
def test_run2_rechecks_actual_records_even_if_counters_zero(
    tmp_path: Path, prepared: dict[str, Any], track: str
) -> None:
    out_dir = tmp_path / "new"
    _build(prepared, out_dir)
    old = qk._verify_kit_manifest(prepared["previous"])
    old_id = next(r["oracle_id"] for r in old["records"] if r["track"] == track)
    tampered = _copy_and_reseal_kit(
        out_dir,
        tmp_path / "tampered",
        lambda seal: next(r for r in seal["records"] if r["track"] == track).update(
            oracle_id=old_id.upper()
        ),
    )
    with pytest.raises(ValueError, match="Run-1 exposure overlap") as exc:
        _adjudicate(
            tampered,
            tmp_path,
            run1_exclusions=prepared["register"],
            run1_exclusions_sha256=prepared["digest"],
        )
    assert old_id not in str(exc.value).lower()
    assert not (tmp_path / "receipt.json").exists()


def test_run2_different_register_pin_manifest_scope_and_attestation(
    tmp_path: Path, prepared: dict[str, Any]
) -> None:
    out_dir = tmp_path / "new"
    _build(prepared, out_dir)
    with pytest.raises(ValueError, match="does not match the sealed kit"):
        _adjudicate(prepared["previous"], tmp_path, qualification_run=2)
    with pytest.raises(ValueError, match="requires the private Run-1 register"):
        _adjudicate(out_dir, tmp_path)
    register = prepared["register"]
    pinned = prepared["digest"]
    # Same IDs but different bytes: valid independent digest does not match the kit's seal.
    different = tmp_path / "different.json"
    different.write_bytes(register.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="sealed Run-1 exclusions SHA-256"):
        _adjudicate(
            out_dir,
            tmp_path,
            run1_exclusions=different,
            run1_exclusions_sha256=qk._sha256_file(different),
        )
    (tmp_path / "att.json").write_text(json.dumps(_valid_attestation_payload()), encoding="utf-8")
    with pytest.raises(ValueError, match="custodian attestation must bind"):
        _adjudicate(out_dir, tmp_path, run1_exclusions=register, run1_exclusions_sha256=pinned)
    assert not (tmp_path / "receipt.json").exists()


def test_run2_zero_overlap_reaches_unchanged_gate_and_binds_receipt(
    tmp_path: Path, prepared: dict[str, Any]
) -> None:
    out_dir = tmp_path / "new"
    summary = _build(prepared, out_dir)
    assert summary["qualification_run"] == 2
    assert summary["run1_overlap_by_track"] == {"track1_nonland": 0, "track2_holdout": 0}
    assert summary["track1_nonland_count"] == 48
    assert summary["track2_holdout_count"] == 15
    sealed = qk._verify_kit_manifest(out_dir)
    ids = {
        r["oracle_id"] for r in sealed["records"] if r["track"] in summary["run1_overlap_by_track"]
    }
    assert len(ids) == 63 and prepared["ids"].isdisjoint(ids)
    assert prepared["register"].name not in {p.name for p in out_dir.iterdir()}
    attest = {
        **_valid_attestation_payload(),
        "run1_exclusions_sha256": prepared["digest"],
        "run2_kit_manifest_sha256": qk._sha256_file(out_dir / "MANIFEST.sha256"),
    }
    (tmp_path / "att.json").write_text(json.dumps(attest), encoding="utf-8")
    _write_balanced_nonland_pair(out_dir, tmp_path / "a.jsonl", tmp_path / "b.jsonl")
    opts = dict(run1_exclusions=prepared["register"], run1_exclusions_sha256=prepared["digest"])
    receipt = _adjudicate(out_dir, tmp_path, qualification_run=2, **opts)
    assert receipt["qualification_scope"] == "nonland_only_l3"
    assert receipt["run1_overlap_by_track"] == summary["run1_overlap_by_track"]
    assert receipt["run1_exclusions_sha256"] == prepared["digest"]
    assert receipt["land_lane_hold"] is True


def test_run2_requires_attestation_for_exact_kit_and_canonical_aliases(
    tmp_path: Path, prepared: dict[str, Any]
) -> None:
    kit = tmp_path / "new"
    _build(prepared, kit)
    opts = dict(
        run1_exclusions=prepared["register"],
        run1_exclusions_sha256=prepared["digest"],
    )
    attest = {
        **_valid_attestation_payload(),
        "run1_exclusions_sha256": prepared["digest"],
        "run2_kit_manifest_sha256": "0" * 64,
    }
    (tmp_path / "att.json").write_text(json.dumps(attest), encoding="utf-8")
    with pytest.raises(ValueError, match="bind the sealed Run-2 kit manifest"):
        _adjudicate(kit, tmp_path, **opts)

    # Re-sealing a selected row under an invented, non-excluded Oracle ID is not a valid remedy.
    fake_id = "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee"
    changed = _copy_and_reseal_kit(
        kit,
        tmp_path / "changed",
        lambda seal: next(
            row for row in seal["records"] if row["track"] == "track1_nonland"
        ).update(oracle_id=fake_id),
    )
    with pytest.raises(ValueError, match="aliases do not match the real-card rows") as exc:
        _adjudicate(changed, tmp_path, **opts)
    assert fake_id not in str(exc.value)
    assert not (tmp_path / "receipt.json").exists()


def test_run2_rejects_nonempty_kit_directory_without_touching_files(
    tmp_path: Path, prepared: dict[str, Any]
) -> None:
    kit = tmp_path / "new"
    kit.mkdir()
    existing = kit / "unrelated.json"
    existing.write_text("unchanged", encoding="utf-8")
    with pytest.raises(ValueError, match="new or empty kit directory"):
        _build(prepared, kit)
    assert list(kit.iterdir()) == [existing]
    assert existing.read_text(encoding="utf-8") == "unchanged"


def test_run2_deduplicates_holdout_input_before_sealing(
    tmp_path: Path, prepared: dict[str, Any]
) -> None:
    source = prepared["kw"]["tam_relevant_jsonl"]
    raw = source.read_text(encoding="utf-8").splitlines()
    land = next(
        line
        for line in raw
        if (row := json.loads(line))["type_line"] == "Land"
        and row["oracle_id"] not in prepared["ids"]
    )
    source.write_text("\n".join(raw + [land] * 16) + "\n", encoding="utf-8")
    kit = tmp_path / "new"
    _build(prepared, kit)
    records = qk._verify_kit_manifest(kit)["records"]
    ids = [row["oracle_id"] for row in records if row["track"] == "track2_holdout"]
    assert len(ids) == len(set(ids)) == 15


def test_run2_refuses_a_register_link_placed_inside_kit(
    tmp_path: Path, prepared: dict[str, Any]
) -> None:
    kit = tmp_path / "new"
    _build(prepared, kit)
    internal_link = kit / "private-register.json"
    try:
        internal_link.symlink_to(prepared["register"])
    except OSError:
        pytest.skip("symlinks are unavailable on this platform")
    with pytest.raises(ValueError, match="outside the packet directory"):
        _adjudicate(
            kit,
            tmp_path,
            run1_exclusions=internal_link,
            run1_exclusions_sha256=prepared["digest"],
        )
    assert not (tmp_path / "receipt.json").exists()


def test_run2_l3_cli_excludes_land_lane_and_rejects_cross_kit_attestation_replay(
    tmp_path: Path, prepared: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    options = [
        "--qualification-run",
        "2",
        "--run1-exclusions",
        str(prepared["register"]),
        "--run1-exclusions-sha256",
        prepared["digest"],
    ]

    def build(kit: Path) -> dict[str, Any]:
        inputs = prepared["kw"]
        assert (
            qk.main(
                [
                    "build-kit",
                    "--chulane-relevant",
                    str(inputs["chulane_relevant_jsonl"]),
                    "--tam-relevant",
                    str(inputs["tam_relevant_jsonl"]),
                    "--oracle",
                    str(inputs["oracle_path"]),
                    "--seed",
                    inputs["seed"],
                    "--scope",
                    "nonland_only_l3",
                    "--out-dir",
                    str(kit),
                    *options,
                ]
            )
            == 0
        )
        return json.loads(capsys.readouterr().out)

    first = tmp_path / "first-l3"
    second = tmp_path / "second-l3"
    summary = build(first)
    build(second)
    assert summary["track1_nonland_count"] == 48
    assert summary["track2_included"] is False
    assert summary["track2_holdout_count"] == 0
    assert not list(first.glob("rater_*_land_*"))
    assert all(
        oid.encode() not in item.read_bytes() for item in first.iterdir() for oid in prepared["ids"]
    )
    for suffix in ("a", "b"):
        packet = f"rater_{suffix}_nonland_packet.jsonl"
        assert (first / packet).read_bytes() == (second / packet).read_bytes()
    first_sha = qk._sha256_file(first / "MANIFEST.sha256")
    assert first_sha != qk._sha256_file(second / "MANIFEST.sha256")
    att = tmp_path / "att.json"
    att.write_text(
        json.dumps(
            {
                **_valid_attestation_payload(),
                "holdout_eligibility_verified": False,
                "run1_exclusions_sha256": prepared["digest"],
                "run2_kit_manifest_sha256": first_sha,
            }
        ),
        encoding="utf-8",
    )
    _write_balanced_nonland_pair(first, tmp_path / "a.jsonl", tmp_path / "b.jsonl")

    def adjudicate(kit: Path, receipt: Path) -> int:
        return qk.main(
            [
                "adjudicate",
                "--kit-dir",
                str(kit),
                "--rater-a-responses",
                str(tmp_path / "a.jsonl"),
                "--rater-b-responses",
                str(tmp_path / "b.jsonl"),
                "--custodian-attestation",
                str(att),
                "--out-receipt",
                str(receipt),
                *options,
            ]
        )

    assert adjudicate(first, tmp_path / "l3.json") == 0
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["qualification_scope"] == "nonland_only_l3"
    assert receipt["land_lane_hold"] is True
    assert receipt["track2_land_summary"]["status"] == "NOT_RUN"
    assert receipt["gates"]["fresh_land_panels_qualified"]["status"] == "NOT_RUN"
    rejected = tmp_path / "replayed.json"
    with pytest.raises(ValueError, match="bind the sealed Run-2 kit manifest"):
        adjudicate(second, rejected)
    assert not rejected.exists()


def test_run2_full_rejects_pre_revision_l4_response_alias(
    tmp_path: Path, prepared: dict[str, Any]
) -> None:
    kit = tmp_path / "full"
    _build(prepared, kit)
    seal = qk._verify_kit_manifest(kit)
    (tmp_path / "att.json").write_text(
        json.dumps(
            {
                **_valid_attestation_payload(),
                "run1_exclusions_sha256": prepared["digest"],
                "run2_kit_manifest_sha256": qk._sha256_file(kit / "MANIFEST.sha256"),
            }
        ),
        encoding="utf-8",
    )
    _write_balanced_nonland_pair(kit, tmp_path / "a.jsonl", tmp_path / "b.jsonl")
    opts = dict(
        qualification_run=2,
        run1_exclusions=prepared["register"],
        run1_exclusions_sha256=prepared["digest"],
        deck="tam",
    )
    for suffix in ("a", "b"):
        for panel in ("l2", "l4", "holdout"):
            out = tmp_path / f"{panel}_{suffix}.jsonl"
            opts[f"{panel}_{suffix}_responses"] = out
            response_params: dict[str, Any] = {}
            if panel == "l2":
                alias_key = f"alias_{suffix}"
                l2 = [r for r in seal["records"] if r["track"] == "track2_l2"]
                response_params = {
                    "h_map": {r[alias_key]: r["min_h"] for r in l2},
                    "scaling_map": {
                        r[alias_key]: _scaling_for_direction(r["expected_direction"]) for r in l2
                    },
                }
            _write_blind_responses(
                kit / f"rater_{suffix}_land_{panel}_packet.jsonl", out, **response_params
            )
    receipt = _adjudicate(kit, tmp_path, **opts)
    assert receipt["qualification_scope"] == "full"
    assert receipt["track2_land_summary"] == {
        "status": "PASS",
        "commander": "tam",
        "l2_passed": 12,
        "l4_panel1_passed": 12,
        "l4_panel2_passed": 12,
        "holdout_passed": 15,
    }

    (tmp_path / "receipt.json").unlink()
    response = tmp_path / "l4_b.jsonl"
    new_alias = qk._make_alias("rb-l4", "B", "SYN-L4-08-R2", seal["seed"]).encode()
    old_alias = qk._make_alias("rb-l4", "B", "SYN-L4-08", seal["seed"]).encode()
    lines = response.read_bytes()
    assert lines.count(new_alias) == 1
    response.write_bytes(lines.replace(new_alias, old_alias))
    with pytest.raises(ValueError, match="unknown or missing alias_id"):
        _adjudicate(kit, tmp_path, **opts)
    assert not (tmp_path / "receipt.json").exists()


@pytest.mark.parametrize(
    "change", ["missing", "extra_registered", "extra_unregistered", "extra_unsealed"]
)
def test_run2_rejects_resealed_packet_inventory_changes(
    tmp_path: Path, prepared: dict[str, Any], change: str
) -> None:
    source = tmp_path / "correct"
    _build(prepared, source)
    target = tmp_path / "resealed"

    def alter(seal: dict[str, Any]) -> None:
        if change == "missing":
            name = "rater_b_land_holdout_packet.jsonl"
            (target / name).unlink()
            del seal["packet_hashes"][name]
        elif change != "extra_unsealed":
            packet = target / "rater_c_nonland_packet.jsonl"
            packet.write_bytes((target / "rater_b_nonland_packet.jsonl").read_bytes())
            if change == "extra_registered":
                seal["packet_hashes"][packet.name] = qk._sha256_file(packet)

    _copy_and_reseal_kit(source, target, alter)
    if change == "extra_unsealed":
        extra = target / "rater_c_nonland_packet.jsonl"
        extra.write_bytes((target / "rater_b_nonland_packet.jsonl").read_bytes())
    attest = {
        **_valid_attestation_payload(),
        "run1_exclusions_sha256": prepared["digest"],
        "run2_kit_manifest_sha256": qk._sha256_file(target / "MANIFEST.sha256"),
    }
    (tmp_path / "att.json").write_text(json.dumps(attest), encoding="utf-8")
    _write_balanced_nonland_pair(source, tmp_path / "a.jsonl", tmp_path / "b.jsonl")
    with pytest.raises(ValueError, match="packet inventory does not match"):
        _adjudicate(
            target,
            tmp_path,
            qualification_run=2,
            run1_exclusions=prepared["register"],
            run1_exclusions_sha256=prepared["digest"],
        )
    assert not (tmp_path / "receipt.json").exists()


def test_run2_l3_rejects_full_scope_blind_packet(tmp_path: Path, prepared: dict[str, Any]) -> None:
    source = tmp_path / "l3"
    qk.build_kit(
        **prepared["kw"],
        out_dir=source,
        kit_scope="nonland_only_l3",
        qualification_run=2,
        run1_exclusions=prepared["register"],
        run1_exclusions_sha256=prepared["digest"],
    )
    target = tmp_path / "l3_with_land_packet"

    def alter(seal: dict[str, Any]) -> None:
        name = "rater_a_land_l2_packet.jsonl"
        packet = target / name
        packet.write_bytes((prepared["previous"] / name).read_bytes())
        seal["packet_hashes"][name] = qk._sha256_file(packet)

    _copy_and_reseal_kit(source, target, alter)
    with pytest.raises(ValueError, match="packet inventory does not match"):
        _adjudicate(
            target,
            tmp_path,
            qualification_run=2,
            run1_exclusions=prepared["register"],
            run1_exclusions_sha256=prepared["digest"],
        )
    assert not (tmp_path / "receipt.json").exists()


@pytest.mark.parametrize(
    ("filename", "wrong_key", "message"),
    [
        ("rater_b_nonland_packet.jsonl", "oracle_text", "packet facts differ from crosswalk"),
        ("rater_a_land_holdout_packet.jsonl", "oracle_text", "packet facts differ from crosswalk"),
        ("rater_b_land_l2_packet.jsonl", "oracle_text", "packet facts differ from crosswalk"),
        ("rater_a_land_l4_packet.jsonl", "oracle_text", "differs from canonical rules"),
        ("option_a_followup_template.jsonl", "stratum", "template differs from nonland crosswalk"),
    ],
)
def test_run2_rejects_resealed_blind_packet_substitution_with_same_aliases(
    tmp_path: Path, prepared: dict[str, Any], filename: str, wrong_key: str, message: str
) -> None:
    source = tmp_path / "correct"
    _build(prepared, source)
    target = tmp_path / "resealed"

    def alter(seal: dict[str, Any]) -> None:
        packet = target / filename
        rows = list(qk._iter_jsonl_strict(packet))
        rows[0][wrong_key] = "Different synthetic card or scenario, unchanged response aliases."
        packet.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        seal["packet_hashes"][filename] = qk._sha256_file(packet)

    _copy_and_reseal_kit(source, target, alter)
    attest = {
        **_valid_attestation_payload(),
        "run1_exclusions_sha256": prepared["digest"],
        "run2_kit_manifest_sha256": qk._sha256_file(target / "MANIFEST.sha256"),
    }
    (tmp_path / "att.json").write_text(json.dumps(attest), encoding="utf-8")
    _write_balanced_nonland_pair(source, tmp_path / "a.jsonl", tmp_path / "b.jsonl")
    with pytest.raises(ValueError, match=message):
        _adjudicate(
            target,
            tmp_path,
            qualification_run=2,
            run1_exclusions=prepared["register"],
            run1_exclusions_sha256=prepared["digest"],
        )
    assert not (tmp_path / "receipt.json").exists()


@pytest.mark.parametrize("attest_unchecked_bytes", [True, False])
def test_run2_attestation_and_receipt_use_the_verified_manifest_snapshot(
    tmp_path: Path,
    prepared: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    attest_unchecked_bytes: bool,
) -> None:
    kit = tmp_path / "new"
    _build(prepared, kit)
    manifest = kit / "MANIFEST.sha256"
    original = manifest.read_bytes()
    unchecked = original + b"\n"
    verified_sha = qk._sha256_bytes(original)
    provided_sha = qk._sha256_bytes(unchecked) if attest_unchecked_bytes else verified_sha
    attest = {
        **_valid_attestation_payload(),
        "run1_exclusions_sha256": prepared["digest"],
        "run2_kit_manifest_sha256": provided_sha,
    }
    (tmp_path / "att.json").write_text(json.dumps(attest), encoding="utf-8")
    _write_balanced_nonland_pair(kit, tmp_path / "a.jsonl", tmp_path / "b.jsonl")
    opts = dict(
        qualification_run=2,
        run1_exclusions=prepared["register"],
        run1_exclusions_sha256=prepared["digest"],
    )
    reads = 0
    read_bytes = Path.read_bytes

    def replace_after_read(path: Path) -> bytes:
        nonlocal reads
        raw = read_bytes(path)
        if path == manifest:
            reads += 1
            if reads == 1:
                # The verified snapshot has already been returned by the underlying read.
                manifest.write_bytes(unchecked)
        return raw

    monkeypatch.setattr(Path, "read_bytes", replace_after_read)
    if attest_unchecked_bytes:
        with pytest.raises(ValueError, match="bind the sealed Run-2 kit manifest"):
            _adjudicate(kit, tmp_path, **opts)
        assert not (tmp_path / "receipt.json").exists()
    else:
        result = _adjudicate(kit, tmp_path, **opts)
        assert result["manifest_sha256"] == verified_sha
        assert result["manifest_sha256"] != qk._sha256_bytes(unchecked)
    assert reads == 1
    assert read_bytes(manifest) == unchecked


def test_historical_seal_is_readable_but_not_run2_release_evidence(
    tmp_path: Path, prepared: dict[str, Any]
) -> None:
    def legacy_shape(seal: dict[str, Any]) -> None:
        for row in seal["records"]:
            if row["track"] == "track2_holdout":
                row.pop("facts_sha256", None)
            if row.get("synthetic_id", "").endswith("-R2"):
                row["synthetic_id"] = row["synthetic_id"].removesuffix("-R2")

    old = _copy_and_reseal_kit(prepared["previous"], tmp_path / "old_kit", legacy_shape)
    historical = qk._verify_kit_manifest(old)
    assert "qualification_run" not in historical
    assert any(row.get("synthetic_id") == "SYN-L4-08" for row in historical["records"])
    with pytest.raises(ValueError, match="requested qualification run does not match"):
        _adjudicate(
            old,
            tmp_path,
            qualification_run=2,
            run1_exclusions=prepared["register"],
            run1_exclusions_sha256=prepared["digest"],
        )
    assert not (tmp_path / "receipt.json").exists()


def test_synthetic_run2_l3_round_trip_through_queue_and_studio(
    tmp_path: Path, prepared: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Connect the real release producer and both consumers using synthetic custody only."""
    from fastapi.testclient import TestClient
    from scripts.analysis import rating_batch_queue_2108 as queue

    from commander_lab.studio import card_assessments, rating_release_gate, web
    from commander_lab.studio.store import StudioStore
    from tests.unit.test_finder_pool_filter_2108 import (
        CARPET_OID,
        DYRAD_ARBOR_OID,
        OID_UNKNOWN_PRICE,
        _seed_synthetic_studio,
    )

    kit_dir = tmp_path / "synthetic-qualification-kit"
    run_options = {
        "qualification_run": 2,
        "run1_exclusions": prepared["register"],
        "run1_exclusions_sha256": prepared["digest"],
    }
    qk.build_kit(
        **prepared["kw"],
        out_dir=kit_dir,
        kit_scope=rating_release_gate.SCOPE_NONLAND_L3,
        **run_options,
    )
    manifest_digest = qk._sha256_file(kit_dir / "MANIFEST.sha256")
    att = tmp_path / "synthetic-attestation.json"
    att.write_text(
        json.dumps(
            {
                **_valid_attestation_payload(),
                "holdout_eligibility_verified": False,
                "run1_exclusions_sha256": prepared["digest"],
                "run2_kit_manifest_sha256": manifest_digest,
            }
        ),
        encoding="utf-8",
    )
    a = tmp_path / "synthetic-a.jsonl"
    b = tmp_path / "synthetic-b.jsonl"
    _write_balanced_nonland_pair(kit_dir, a, b)
    # Derive known fake IDs from this test's own packet only; no owner packet or data is read.
    sealed = qk._verify_kit_manifest(kit_dir)
    chulane = [r for r in sealed["records"] if r["commander"] == "chulane"]
    live, unclear = chulane[:2]
    for suffix, path in (("a", a), ("b", b)):
        rows = list(qk._iter_jsonl_strict(path))
        next(r for r in rows if r["alias_id"] == live[f"alias_{suffix}"])["player_scaling"] = (
            _scaling_for_direction("positive")
        )
        if suffix == "b":
            next(r for r in rows if r["alias_id"] == unclear["alias_b"])["player_scaling"] = (
                _scaling_for_direction("negative")
            )
        path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    monkeypatch.setattr(card_assessments, "land_controls", lambda *_: {})
    synthetic_pool = tmp_path / "synthetic-pool"
    synthetic_pool.mkdir()
    for deck in queue.CONTEXT_COMMANDERS:
        pending = [
            {"oracle_id": _oid(n), "name": label, "type_line": face, "rating_status": "unrated"}
            for n, label, face in (
                (30_000 if deck == "chulane" else 31_000, "Synthetic pending spell", "Instant"),
                (30_001 if deck == "chulane" else 31_001, "Synthetic pending land", "Land"),
            )
        ]
        for file in (
            f"relevante_karten_{deck}.jsonl",
            f"bewertete_karten_ausserhalb_budget_{deck}.jsonl",
            f"datenprobleme_und_ungeklaerte_preise_{deck}.jsonl",
        ):
            rows_to_write = pending if file.startswith("relevante") else []
            (synthetic_pool / file).write_text(
                "".join(json.dumps(row) + "\n" for row in rows_to_write), encoding="utf-8"
            )
    queue_dir = tmp_path / "synthetic-queue"
    manifest = queue.build_queue(pool_dir=synthetic_pool, out_dir=queue_dir, calibration_dir=None)
    assert queue.verify_queue(queue_dir)["verified"]
    batches = {(r["commander"], r["lane"]): r["batch_id"] for r in manifest["batches"]}

    working_oid = _oid(32_000)

    def fake_working_snapshot(deck: str, *_: object) -> dict[str, Any]:
        if deck != "chulane":
            return {}
        return {
            oid: {
                "name": name,
                "land": land,
                "role": "",
                "reason": "Synthetic working record.",
                "limit": "",
                "h": h,
                "status": "reviewed",
                "version": "fixture",
            }
            for oid, name, land, h in (
                (working_oid, "Synthetic retained spell", False, 95),
                (unclear["oracle_id"], unclear["name"], False, 85),
                (DYRAD_ARBOR_OID, "Dryad Arbor", True, 75),
                (CARPET_OID, "Carpet of Flowers", False, 95),
            )
        }

    monkeypatch.setattr(card_assessments, "snapshot", fake_working_snapshot)
    studio = _seed_synthetic_studio(tmp_path / "synthetic-studio-store")
    store = StudioStore.open(studio)
    try:
        conn = store.connection
        source_id = conn.execute("SELECT source_id FROM source LIMIT 1").fetchone()[0]
        card_id = "card:synthetic-qualification-live"
        conn.execute(
            "INSERT INTO card(card_id, oracle_id, oracle_name, color_identity, type_line, "
            "is_basic_land, commander_legal, source_id) VALUES (?, ?, ?, 'G', 'Creature', 0, 1, ?)",
            (card_id, live["oracle_id"], live["name"], source_id),
        )
        conn.execute(
            "INSERT INTO inventory(card_id, observed, owned_lower_bound, reserved, "
            "available_lower_bound, quantity_exact, source_id) VALUES (?, 1, 1, 0, 1, 1, ?)",
            (card_id, source_id),
        )
        conn.commit()
    finally:
        store.close()

    receipts: dict[str, Path] = {}
    receipt_pins: dict[str, str] = {}
    for deck in queue.CONTEXT_COMMANDERS:
        rp = tmp_path / f"{deck}-receipt.json"
        dp = tmp_path / f"{deck}-dataset.jsonl"
        released = qk.adjudicate(
            **run_options,
            kit_dir=kit_dir,
            rater_a_responses=a,
            rater_b_responses=b,
            custodian_attestation=att,
            out_receipt=rp,
            out_dataset=dp,
            deck=deck,
            owner_l3_decision_ref="fixture-only-l3",
        )
        assert released["manifest_sha256"] == manifest_digest
        assert released["dataset_sha256"] == qk._sha256_file(dp)
        assert released["qualification_scope"] == rating_release_gate.SCOPE_NONLAND_L3
        assert released["track2_land_summary"]["status"] == "NOT_RUN"
        assert released["land_lane_hold"] is True
        receipts[deck] = rp
        receipt_pins[deck] = qk._sha256_file(rp)
        # Import routine is run against a pure fixture, outside the repository.
        imported = rating_release_gate.production_import_dataset(
            studio, deck, dataset_path=dp, receipt_path=rp
        )
        assert imported["nonland_sf_tiers_enabled"] is True
        assert imported["land_sf_tiers_enabled"] is False

    before = (queue_dir / "MANIFEST.sha256").read_bytes()
    with pytest.raises(queue.QualificationBlockedError, match="commander_mismatch"):
        queue.dispatch_batch(
            queue_dir,
            batches["tam", "nonland"],
            clearance_path=receipts["chulane"],
            expected_clearance_sha256=receipt_pins["chulane"],
        )
    for deck in queue.CONTEXT_COMMANDERS:
        with pytest.raises(queue.QualificationBlockedError, match="land_lane locked"):
            queue.dispatch_batch(
                queue_dir,
                batches[deck, "land_lane"],
                clearance_path=receipts[deck],
                expected_clearance_sha256=receipt_pins[deck],
            )
    with pytest.raises(queue.QualificationBlockedError, match="sha256 mismatch"):
        queue.dispatch_batch(
            queue_dir,
            batches["chulane", "nonland"],
            clearance_path=receipts["chulane"],
            expected_clearance_sha256="0" * 64,
        )
    assert (queue_dir / "MANIFEST.sha256").read_bytes() == before
    for deck in queue.CONTEXT_COMMANDERS:
        pinned = {
            "clearance_path": receipts[deck],
            "expected_clearance_sha256": receipt_pins[deck],
        }
        batch_id = batches[deck, "nonland"]
        assert queue.dispatch_batch(queue_dir, batch_id, **pinned)["status"] == "dispatched"
        # This is only metadata on a temporary queue; no scoring or external dispatch.
        assert (
            queue.record_batch_completion(queue_dir, batch_id, result_sha256="1" * 64, **pinned)[
                "status"
            ]
            == "completed"
        )
    assert queue.verify_queue(queue_dir)["verified"]

    with TestClient(web.create_app(studio)) as client:
        for deck in queue.CONTEXT_COMMANDERS:
            gate = client.get(f"/api/rating-release-gate/{deck}?players=8").json()
            assert gate["receipt_sha256"] == receipt_pins[deck]
            assert gate["release_status"] == "RELEASED_NONLAND_L3_LAND_HOLD"
        before_rows = {
            r["oracle_id"]: r
            for r in client.get("/api/finder-pool/chulane?players=6&include_hidden=true").json()[
                "rows"
            ]
        }
        after_rows = {
            r["oracle_id"]: r
            for r in client.get("/api/finder-pool/chulane?players=8&include_hidden=true").json()[
                "rows"
            ]
        }
        assert before_rows[live["oracle_id"]]["owned"] is True
        assert before_rows[live["oracle_id"]]["h"] == before_rows[live["oracle_id"]]["h_base"]
        assert after_rows[live["oracle_id"]]["h"] > before_rows[live["oracle_id"]]["h"]
        assert after_rows[live["oracle_id"]]["tier"] is not None
        for oid, h in ((working_oid, 95), (unclear["oracle_id"], 85), (DYRAD_ARBOR_OID, 75)):
            assert after_rows[oid]["h_base"] == h
            assert after_rows[oid]["tier"] is None
        assert after_rows[CARPET_OID]["h"] is None and after_rows[CARPET_OID]["status"] == "hold"
        assert after_rows[OID_UNKNOWN_PRICE]["in_budget"] is None
        endpoint = "/api/pool?commander=Chulane%2C+Teller+of+Tales&players=8"
        builder = client.get(endpoint).json()
        row = next(r for r in builder["cards"] if r["oracle_id"] == live["oracle_id"])
        assert row["rating_tier"] == after_rows[live["oracle_id"]]["tier"]

        # A stale receipt cannot restore a discarded dataset; don't invalidate the other deck.
        (studio / "qualified_ratings" / "chulane.jsonl").unlink()
        assert client.get("/api/rating-release-gate/chulane").json()["release_status"] == "STOP"
        assert client.get(endpoint).json()["rating_release_status"] == "STOP"
        tam = client.get("/api/rating-release-gate/tam").json()
        assert tam["release_status"] == "RELEASED_NONLAND_L3_LAND_HOLD"
