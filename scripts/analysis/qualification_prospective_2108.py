"""Bind a separate prospective #2108 L3 run; never release ratings or dispatch."""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from scripts.analysis import first_read_2108 as first
from scripts.analysis import qualification_kit_2108 as qk
from scripts.analysis import qualification_prospective_scope_2108 as scope
from scripts.analysis import qualification_readiness_2108 as qr

L3 = "nonland_only_l3"
DECKS = ("chulane", "tam")
SLOTS = ("a", "b")
PROMPTS = qk._RATER_PROMPT_FILES
REGISTRATION = "prospective-registration.json"
RESERVATIONS = "prospective-reservations.json"
DISPATCH = "prospective-dispatch.json"
RETURNS = "prospective-return.json"
SCHEMA = "cpl.qualification.prospective_"
REVIEW_SCHEMA = SCHEMA + "review.v1"
PANEL_ROWS = qk.TRACK1_TOTAL_REQUIRED // len(DECKS)
REPO_ROOT = Path(__file__).resolve().parents[2]
_POSIX_PRIVATE_PATHS = os.name == "posix"


class Stop(ValueError):
    """Use static reasons: do not copy private error payloads to stdout or stderr."""


@dataclass(frozen=True)
class _Binding:
    registration: dict[str, Any]
    identity: dict[str, str]
    cards: dict[str, Any]
    roster: dict[str, set[str]]
    excluded: set[str]


def _reference(value: Any) -> str:
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 250:
        raise Stop("missing custody or delivery reference")
    return value.strip().casefold()


def _instant(value: Any) -> datetime:
    if not isinstance(value, str) or not value.endswith(("Z", "+00:00")):
        raise Stop("UTC custody time is required")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.utcoffset() != timedelta(0):
            raise Stop("UTC custody time is required")
        return parsed
    except ValueError:
        raise Stop("invalid custody time") from None


def _pinned(root: Path, name: str, pin: str, keys: set[str], kind: str) -> dict:
    obj = scope._object(scope._trusted_bytes(root, name, pin), keys | {"schema"}, kind)
    if obj["schema"] != f"{SCHEMA}{kind}.v1":
        raise Stop("incorrect prospective evidence schema")
    return obj


def _private_directory(path: Path) -> Path:
    if path.is_symlink() or not path.is_dir() or path.stat().st_mode & 0o077:
        raise Stop("private artifact directory is unavailable or not access-restricted")
    resolved = path.resolve()

    def git_marker(parent: Path) -> bool:
        marker = parent / ".git"
        return (
            marker.is_file()
            or marker.is_symlink()
            or (marker / "HEAD").is_file()
            or ((parent / "HEAD").is_file() and (parent / "objects").is_dir())
        )

    if resolved.is_relative_to(REPO_ROOT) or any(
        git_marker(parent) for parent in (resolved, *resolved.parents)
    ):
        raise Stop("private qualification artifacts must stay outside Git worktrees")
    return resolved


def _private_file(file: Path, limit: int) -> bytes:
    if file.is_symlink() or not file.is_file() or file.stat().st_size > limit:
        raise Stop("artifact missing, unsafe, or oversized")
    with file.open("rb") as handle:
        raw = handle.read(limit + 1)
    if not raw or len(raw) > limit:
        raise Stop("artifact empty or oversized")
    return raw


def _bind_registration(
    root: Path,
    oracle: Path,
    staged_oracle: Path,
    pin: str,
    run_id: str,
) -> _Binding:
    root = _private_directory(root)
    identity = {"run_id": run_id, "registration_sha256": scope._pin(pin)}
    qk._prospective_seed(identity)
    registration = _pinned(
        root,
        REGISTRATION,
        pin,
        {
            "run_id",
            "scope",
            "registered_at",
            "custodian_id",
            "owner_decision_ref",
            "prior_approval_ref",
            "catalog_sha256",
            "intake_sha256",
            "reservation_sha256",
        },
        "registration",
    )
    if (
        registration["run_id"] != run_id
        or registration["scope"] != L3
        or registration["catalog_sha256"] != scope.CATALOG["sha256"]
    ):
        raise Stop("registration is not for this run, Oracle snapshot, and L3 scope")
    registered = _instant(registration["registered_at"])
    if registered < _instant(scope.CATALOG["updated_at"]):
        raise Stop("registration predates the pinned Oracle source")
    for key in ("custodian_id", "owner_decision_ref", "prior_approval_ref"):
        _reference(registration[key])
    scopes, exposure = scope._scopes(root, registration["intake_sha256"], run_id)
    reservation = _pinned(
        root,
        RESERVATIONS,
        registration["reservation_sha256"],
        {
            "run_id",
            "scope",
            "reserved_at",
            "exclusive_verified",
            "regular_work_blocked",
            "reservation_ref",
            "commander_cases",
        },
        "reservations",
    )
    if (
        reservation["run_id"] != run_id
        or reservation["scope"] != L3
        or reservation["exclusive_verified"] is not True
        or reservation["regular_work_blocked"] is not True
        or _instant(reservation["reserved_at"]) > registered
    ):
        raise Stop("reservation is not exclusive and pre-registered for this run")
    _reference(reservation["reservation_ref"])
    cases = reservation["commander_cases"]
    if not isinstance(cases, Mapping) or set(cases) != set(DECKS):
        raise Stop("a reservation must fix both commander rosters")
    roster = {deck: scope._canonical_ids(cases[deck], "reservation") for deck in DECKS}
    if (
        any(len(ids) != PANEL_ROWS or not ids <= scopes[deck] for deck, ids in roster.items())
        or roster["chulane"] & roster["tam"]
    ):
        raise Stop("roster must contain 24 distinct approved cases per commander")

    if oracle.suffix != ".gz":
        raise Stop("Oracle input must be the pinned gzip")
    raw_oracle = _private_file(oracle, scope.CATALOG["size"])
    if (
        len(raw_oracle) != scope.CATALOG["size"]
        or scope._digest(raw_oracle) != scope.CATALOG["sha256"]
    ):
        raise Stop("Oracle pin does not match the exact snapshot bytes")
    # Only the verified private copy is subsequently reopened by the unchanged kit loader.
    staged_oracle.write_bytes(raw_oracle)
    cards = scope._catalog(staged_oracle)
    known = qr.collect_exposed_oracle_ids(oracle_cards=cards)
    if any(known.breakdown.get(key) != value for key, value in scope.PUBLIC_BASELINE.items()):
        raise Stop("known public exclusions differ from the approved public baseline")
    excluded = scope._checked_exclusion_union(known, exposure)
    for deck, ids in roster.items():
        if ids & excluded:
            raise Stop("a reserved case is already exposed or in another reservation")
        if any(oid not in cards or scope._eligible(cards[oid], deck) != "nonland" for oid in ids):
            raise Stop("reserved case is not a legal nonland for its approved commander")
        strata = Counter(qk._classify_nonland_stratum(cards[oid]) for oid in ids)
        if strata != dict.fromkeys(first.CLASSES, PANEL_ROWS // len(first.CLASSES)):
            raise Stop("reserved cases do not meet the fixed strata")
    return _Binding(registration, identity, cards, roster, excluded)


def _input_row(card: Mapping[str, Any], oid: str) -> dict[str, str]:
    return {"oracle_id": oid, "color_identity": "".join(card["color_identity"])}


def _verify_kit(kit_dir: Path, binding: _Binding) -> qk._KitSnapshot:
    kit_dir = _private_directory(kit_dir)
    if any(p.is_symlink() for p in kit_dir.iterdir()):
        raise Stop("unavailable kit or unsafe kit entry")
    packet_files = {qk._FOLLOWUP_TEMPLATE, *(f"rater_{r}_nonland_packet.jsonl" for r in SLOTS)}
    inventory = {
        "MANIFEST.sha256",
        "custodian_sealed_manifest.json",
        "PROSPECTIVE_PRIVATE.md",
        *PROMPTS.values(),
        *packet_files,
    }
    if {p.name for p in kit_dir.iterdir()} != inventory or any(
        not p.is_file() or p.stat().st_size > scope.MAX_PRIVATE_BYTES for p in kit_dir.iterdir()
    ):
        raise Stop("historical or incomplete prospective kit inventory")
    kit = qk._verify_kit_snapshot(kit_dir)
    if set(kit.file_pins) != inventory - {"MANIFEST.sha256"}:
        raise Stop("the prospective manifest must seal the entire kit including prompts")
    for filename, expected in qk._render_rater_prompt_files(include_track2=False).items():
        if kit.file_pins[filename] != scope._digest(expected.encode("utf-8")):
            raise Stop("the sealed prompt is not the unchanged canonical L3 rubric")
    sealed = kit.sealed
    if (
        sealed.get("qualification_profile") != qk.PROSPECTIVE_PROFILE
        or sealed.get("prospective_binding") != binding.identity
        or sealed.get("kit_scope") != L3
        or sealed.get("track2_included") is not False
    ):
        raise Stop("historical or different prospective kit cannot be substituted")
    if set(kit.packets) != packet_files:
        raise Stop("prospective packet inventory may only contain L3 nonland inputs")
    seen: dict[str, set[str]] = {d: set() for d in DECKS}
    panels: Counter = Counter()
    for row in sealed["records"]:
        oid, deck, panel = row["oracle_id"], row["commander"], row["panel_number"]
        if (
            deck not in seen
            or oid not in binding.roster[deck]
            or oid in seen[deck]
            or type(panel) is not int
            or panel not in (1, 2)
        ):
            raise Stop("sealed case crossed its registered commander or panel")
        seen[deck].add(oid)
        card = binding.cards[oid]
        stratum = qk._classify_nonland_stratum(card)
        facts = qk._card_facts_payload(
            card, _input_row(card, oid), commander=deck, stratum=stratum, panel_number=panel
        )
        if row.get("stratum") != stratum or row.get("facts_sha256") != qk._facts_sha256(facts):
            raise Stop("sealed packet facts differ from the pinned Oracle source")
        panels[deck, panel, stratum] += 1
    expected_panels = {
        (d, p, c): qk.TRACK1_PANEL_SIZE // len(first.CLASSES)
        for d in DECKS
        for p in (1, 2)
        for c in first.CLASSES
    }
    if seen != binding.roster or panels != expected_panels:
        raise Stop("sealed case set or strata differs from the exact registration")
    return kit


def _build(staging: Path, oracle: Path, out: Path, binding: _Binding) -> dict:
    parent = _private_directory(out.parent)
    if out.exists() or out.is_symlink():
        raise Stop(
            "kit destination must be absent in an existing private directory outside the checkout"
        )
    inputs = {}
    for deck, ids in binding.roster.items():
        target = staging / f"{deck}.jsonl"
        target.write_text(
            "".join(json.dumps(_input_row(binding.cards[oid], oid)) + "\n" for oid in sorted(ids)),
            encoding="utf-8",
        )
        inputs[deck] = target
    with tempfile.TemporaryDirectory(prefix=".prospective-", dir=parent) as tmp:
        candidate = Path(tmp) / "kit"
        candidate.mkdir(mode=0o700)
        qk.build_kit(
            chulane_relevant_jsonl=inputs["chulane"],
            tam_relevant_jsonl=inputs["tam"],
            oracle_path=oracle,
            out_dir=candidate,
            seed=qk._prospective_seed(binding.identity),
            extra_exclude_ids=sorted(binding.excluded),
            kit_scope=L3,
            prospective_binding=binding.identity,
        )
        kit = _verify_kit(candidate, binding)
        if out.exists() or out.is_symlink():
            raise Stop("the kit destination already exists")
        # Same private parent filesystem; only a verified candidate can become visible.
        candidate.rename(out)
    return {
        "status": "PROSPECTIVE_KIT_PREPARED_NOT_DISPATCHED",
        "scope": L3,
        "run_id": binding.identity["run_id"],
        "kit_manifest_sha256": kit.manifest_sha256,
        "nonland_cases": qk.TRACK1_TOTAL_REQUIRED,
        "release_authorized": False,
    }


def _dispatch(root: Path, pin: str, kit: qk._KitSnapshot, binding: _Binding) -> dict:
    dispatch = _pinned(
        root,
        DISPATCH,
        pin,
        {
            "run_id",
            "scope",
            "registration_sha256",
            "kit_manifest_sha256",
            "sealed_at",
            "custodian_id",
            "prior_exposure_exclusions_verified",
            "reservation_verified",
            "isolation_verified",
            "custodian_verified",
            "channels",
        },
        "dispatch",
    )
    if (
        any(dispatch[k] != v for k, v in binding.identity.items())
        or dispatch["scope"] != L3
        or dispatch["kit_manifest_sha256"] != kit.manifest_sha256
        or _reference(dispatch["custodian_id"]) != _reference(binding.registration["custodian_id"])
        or _instant(dispatch["sealed_at"]) < _instant(binding.registration["registered_at"])
        or any(
            dispatch[k] is not True
            for k in (
                "prior_exposure_exclusions_verified",
                "reservation_verified",
                "isolation_verified",
                "custodian_verified",
            )
        )
    ):
        raise Stop("independent pre-dispatch custody, reservations, or run bindings are missing")
    made, registered = (
        _instant(kit.sealed.get("generated_at_utc")),
        _instant(binding.registration["registered_at"]),
    )
    if made < registered or _instant(dispatch["sealed_at"]) < made:
        raise Stop("registration, kit creation and custody confirmation must be chronological")
    ch = dispatch["channels"]
    if not isinstance(ch, Mapping) or set(ch) != set(SLOTS):
        raise Stop("both independent delivery channels are required")
    fields = {"family_id", "environment_ref", "delivery_ref", "packet_sha256", "prompt_sha256"}
    for role in SLOTS:
        row = ch[role]
        if not isinstance(row, Mapping) or set(row) != fields:
            raise Stop("invalid independent delivery channel")
        if (
            row["packet_sha256"] != scope._digest(kit.packets[f"rater_{role}_nonland_packet.jsonl"])
            or row["prompt_sha256"] != kit.file_pins[PROMPTS[role]]
        ):
            raise Stop("delivery channel is not bound to its exact blind packet and prompt")
    for key in fields - {"packet_sha256", "prompt_sha256"}:
        if _reference(ch["a"][key]) == _reference(ch["b"][key]):
            raise Stop("families, delivery references and environments must be distinct")
    return dispatch


def _review(
    root: Path,
    staging: Path,
    return_pin: str,
    dispatch_pin: str,
    a_path: Path,
    b_path: Path,
    kit: qk._KitSnapshot,
    dispatch: dict,
    binding: _Binding,
    deck: Literal["chulane", "tam"],
) -> dict:
    returned = _pinned(
        root,
        RETURNS,
        return_pin,
        {
            "run_id",
            "scope",
            "registration_sha256",
            "kit_manifest_sha256",
            "dispatch_sha256",
            "verified_at",
            "custodian_id",
            "isolation_verified",
            "custodian_verified",
            "prior_exposure_exclusions_verified",
            "c3_c4_counted_as_fresh",
            "checks",
            "option_a_followup_status",
            "channels",
        },
        "return",
    )
    if (
        any(returned[k] != v for k, v in binding.identity.items())
        or returned["scope"] != L3
        or returned["kit_manifest_sha256"] != kit.manifest_sha256
        or returned["dispatch_sha256"] != dispatch_pin
        or _reference(returned["custodian_id"]) != _reference(dispatch["custodian_id"])
        or _instant(returned["verified_at"]) <= _instant(dispatch["sealed_at"])
        or any(
            returned[k] is not True
            for k in (
                "custodian_verified",
                "isolation_verified",
                "prior_exposure_exclusions_verified",
            )
        )
        or returned["c3_c4_counted_as_fresh"] is not False
        or returned["option_a_followup_status"] != "PASS"
    ):
        raise Stop("independent return attestation is missing, unbound, or replayed")
    checks = returned["checks"]
    if (
        not isinstance(checks, Mapping)
        or set(checks) != first.CHECKS
        or any(v is not True for v in checks.values())
    ):
        raise Stop("the unchanged six checks are required")
    channels = returned["channels"]
    if not isinstance(channels, Mapping) or set(channels) != set(SLOTS):
        raise Stop("both independently confirmed responses are required")
    response_inputs = {}
    for role, src in zip(SLOTS, (a_path, b_path), strict=True):
        claim, sent = channels[role], dispatch["channels"][role]
        if (
            not isinstance(claim, Mapping)
            or set(claim) != set(sent) | {"response_sha256"}
            or any(claim[k] != v for k, v in sent.items())
        ):
            raise Stop("returned response is not bound to its original delivery slot")
        _private_directory(src.parent)
        raw = _private_file(src, scope.MAX_PRIVATE_BYTES)
        if scope._digest(raw) != scope._pin(claim["response_sha256"]):
            raise Stop("returned bytes do not match independently confirmed response pin")
        target = staging / f"bound-response-{role}.jsonl"
        target.write_bytes(raw)
        response_inputs[role] = target
    if channels["a"]["response_sha256"] == channels["b"]["response_sha256"]:
        raise Stop("identical return files cannot establish two observations")
    try:
        metrics, rows, qualified, holds = qk._adjudicate_nonland_panels(
            kit.sealed["records"], response_inputs["a"], response_inputs["b"], deck
        )
    except ValueError:
        raise Stop("the unchanged four nonland panel gates did not pass") from None
    if (
        len(rows) != PANEL_ROWS
        or qualified + holds != PANEL_ROWS
        or any(r.get("deck") != deck or r.get("land") is not False for r in rows)
    ):
        raise Stop("adjudication rows are not exactly the requested commander and nonland scope")
    # This schema is deliberately rejected by production_import_dataset and queue clearance.
    # Never emit rows, a receipt, a dataset digest usable at the live gate, or private logs.
    return {
        "schema": REVIEW_SCHEMA,
        "status": "PROSPECTIVE_L3_PANELS_PASSED_NO_RELEASE",
        "run_id": binding.identity["run_id"],
        "scope": L3,
        "deck": deck,
        "land_lane_hold": True,
        "release_authorized": False,
        "kit_manifest_sha256": kit.manifest_sha256,
        "registration_sha256": binding.identity["registration_sha256"],
        "dispatch_sha256": dispatch_pin,
        "return_sha256": return_pin,
        "panel_counts": {k: v for k, v in metrics.items() if k.startswith(f"{deck}_")},
        "qualified_calibration_rows": qualified,
        "held_calibration_rows": holds,
        "regular_rating_rows": 0,
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    for name in ("build", "check-dispatch", "adjudicate"):
        sub = subs.add_parser(name)
        sub.add_argument("--private-root", type=Path, required=True)
        sub.add_argument("--oracle", type=Path, required=True)
        sub.add_argument(
            "--registration-sha256", required=True, help="Independent registration pin"
        )
        sub.add_argument("--expected-run-id", required=True)
        sub.add_argument("--kit-dir", type=Path, required=True)
        if name != "build":
            sub.add_argument(
                "--dispatch-sha256", required=True, help="Independent pre-dispatch pin"
            )
        if name == "adjudicate":
            sub.add_argument("--return-sha256", required=True, help="Independent return pin")
            sub.add_argument("--rater-a-responses", type=Path, required=True)
            sub.add_argument("--rater-b-responses", type=Path, required=True)
            sub.add_argument("--deck", choices=DECKS, required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if not _POSIX_PRIVATE_PATHS:
            raise Stop("prospective artifacts require POSIX private-directory protection")
        with tempfile.TemporaryDirectory(prefix="cpl-prospective-private-") as temp:
            staging = Path(temp)
            oracle = staging / "oracle.jsonl.gz"
            binding = _bind_registration(
                args.private_root,
                args.oracle,
                oracle,
                args.registration_sha256,
                args.expected_run_id,
            )
            if args.command == "build":
                result = _build(staging, oracle, args.kit_dir, binding)
            else:
                kit = _verify_kit(args.kit_dir, binding)
                dispatch = _dispatch(args.private_root, args.dispatch_sha256, kit, binding)
                if args.command == "check-dispatch":
                    result = {
                        "status": "PROSPECTIVE_DISPATCH_PROOF_CHECKED_NOT_SENT",
                        "scope": L3,
                        "run_id": binding.identity["run_id"],
                        "release_authorized": False,
                    }
                else:
                    result = _review(
                        args.private_root,
                        staging,
                        args.return_sha256,
                        args.dispatch_sha256,
                        args.rater_a_responses,
                        args.rater_b_responses,
                        kit,
                        dispatch,
                        binding,
                        args.deck,
                    )
    except (Stop, scope.Stop) as exc:
        result = {"status": "STOP", "reason": str(exc), "release_authorized": False}
    except (ValueError, KeyError, TypeError, OSError, RecursionError, AttributeError):
        result = {
            "status": "STOP",
            "reason": "invalid or unreadable qualification evidence",
            "release_authorized": False,
        }
    print(json.dumps(result, indent=2, sort_keys=True))
    return 2 if result["status"] == "STOP" else 0


if __name__ == "__main__":
    raise SystemExit(main())
