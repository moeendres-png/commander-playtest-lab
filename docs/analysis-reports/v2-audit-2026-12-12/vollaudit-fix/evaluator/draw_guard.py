#!/usr/bin/env python3
"""Evidence-bound draw guard v2 (Lane B, 2026-12-12; F16).

V2-Verschaerfung gegenueber Lane TECH: subject_path+subject_sha256 sind
fuer ALLE sechs Blocker Pflicht und werden gegen echte Dateibytes
verifiziert (kein Detail-Hash ohne Datei); Detail-Schluessel exakt
allowlistet; Subjekt-Hashes muessen, wo das einheitliche Freeze-Manifest
sie als Komponente bindet, exakt dieser Komponenten-SHA entsprechen;
Audit-Aussteller von allen anderen Ausstellern verschieden.

Replaces the boolean draw guard of the freeze pipeline: a blocker is only
cleared by a hashed evidence file whose content, issuer, timestamp and
binding to the *current* freeze manifest are verified against the actual
file bytes.  A bare ``true`` -- in a state dict, in the evidence manifest
or anywhere else -- clears nothing.

This module never draws a sample, never reads a seed and never changes a
score.  It only answers: are all six freeze blockers backed by verifiable
evidence bound to this exact freeze manifest?

Honest limit: the guard verifies form, integrity (SHA-256 over file
bytes), binding, freshness and internal consistency of evidence files.
It cannot verify that an issuer's statement is true in the real world
(e.g. that an external recording really happened).  Anyone who can write
evidence files can fabricate formally valid ones; the external audit and
the externally recorded freeze-manifest SHA are the counterweights, which
is why they are blockers themselves.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
from datetime import datetime, timedelta, timezone

DRAW_BLOCKERS = (
    "owner_pilot_fresh_acceptance",
    "tasks_attested",
    "registry_recount_hashed",
    "anchor_criteria_hashed",
    "external_audit_phase_a_pass",
    "freeze_manifest_sha_recorded_externally",
)

# The only verdict that clears each blocker (allowlist, no free text).
EXPECTED_VERDICT = {
    "owner_pilot_fresh_acceptance": "ACCEPTED",
    "tasks_attested": "ATTESTED",
    "registry_recount_hashed": "RECOUNT_HASHED",
    "anchor_criteria_hashed": "HASHED",
    "external_audit_phase_a_pass": "PASS",
    "freeze_manifest_sha_recorded_externally": "RECORDED_EXTERNALLY",
}

EVIDENCE_MANIFEST_SCHEMA = "DRAW_EVIDENCE_MANIFEST_V1"
EVIDENCE_SCHEMA = "DRAW_EVIDENCE_V1"
HEX64 = re.compile(r"^[a-f0-9]{64}$")
MAX_EVIDENCE_BYTES = 10 * 1024 * 1024
DEFAULT_MAX_AGE_DAYS = 30
CLOCK_SKEW = timedelta(minutes=5)

_MANIFEST_KEYS = {"schema", "freeze_manifest_sha256", "created_at", "evidence"}
_ENTRY_KEYS = {"path", "sha256", "freeze_manifest_sha256", "issued_at",
               "issuer", "verdict"}
_ENTRY_OPTIONAL_KEYS = {"expires_at"}
_EVIDENCE_KEYS = {"schema", "blocker", "verdict", "freeze_manifest_sha256",
                  "issued_at", "issuer", "details"}
_EVIDENCE_OPTIONAL_KEYS = {"expires_at"}

# Strings that mark a file as a template/fixture, never as evidence.
_PLACEHOLDER_MARKERS = (
    "synthetic", "placeholder", "platzhalter", "example", "beispiel",
    "todo", "tbd", "dummy", "fake", "lorem", "xxx", "<", ">",
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _is_hex64(value) -> bool:
    return isinstance(value, str) and bool(HEX64.match(value)) \
        and len(set(value)) > 1  # rejects 000...0 / fff...f placeholders


def _parse_ts(value):
    """ISO-8601 with explicit timezone -> aware datetime, else None."""
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return None
    return dt.astimezone(timezone.utc)


def _placeholder_hits(obj, path="") -> list[str]:
    hits = []
    if isinstance(obj, str):
        low = obj.lower()
        for marker in _PLACEHOLDER_MARKERS:
            if marker in low:
                hits.append(f"{path}:{marker}")
    elif isinstance(obj, dict):
        for k, v in obj.items():
            hits += _placeholder_hits(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            hits += _placeholder_hits(v, f"{path}[{i}]")
    return hits


def _check_details(blocker: str, details, freeze_sha: str,
                   evidence_root: pathlib.Path) -> list[str]:
    """Per-blocker required detail fields.  Optional ``subject_path``
    (relative to the evidence root) is hash-verified when present."""
    errs = []
    if not isinstance(details, dict) or not details:
        return [f"EVIDENCE_DETAILS_MISSING:{blocker}"]
    if details.get("synthetic") is True:
        errs.append(f"EVIDENCE_SYNTHETIC:{blocker}")
    _DETAIL_KEYS = {
        "owner_pilot_fresh_acceptance": {"scope", "production_release",
            "calibration_claim", "subject_path", "subject_sha256"},
        "tasks_attested": {"tasks_sha256", "task_counts",
            "subject_path", "subject_sha256"},
        "registry_recount_hashed": {"registry_sha256", "pool_counts",
            "subject_path", "subject_sha256"},
        "anchor_criteria_hashed": {"anchor_criteria_sha256",
            "subject_path", "subject_sha256"},
        "external_audit_phase_a_pass": {"report_sha256", "phase",
            "auditor", "subject_path", "subject_sha256"},
        "freeze_manifest_sha_recorded_externally": {"external_location",
            "recorded_sha256", "subject_path", "subject_sha256"},
    }
    if set(details) != _DETAIL_KEYS[blocker]:
        errs.append(f"EVIDENCE_DETAIL_KEYS:{blocker}:"
                    + ",".join(sorted(set(details) ^ _DETAIL_KEYS[blocker])))

    def need_hex(key):
        if not _is_hex64(details.get(key)):
            errs.append(f"EVIDENCE_DETAIL_BAD_HASH:{blocker}:{key}")

    if blocker == "owner_pilot_fresh_acceptance":
        # Pilot-fresh acceptance only; production/calibration stay excluded.
        if not str(details.get("scope") or "").strip():
            errs.append(f"EVIDENCE_DETAIL_MISSING:{blocker}:scope")
        if details.get("production_release") is not False:
            errs.append(f"EVIDENCE_PRODUCTION_NOT_EXCLUDED:{blocker}")
        if details.get("calibration_claim") is not False:
            errs.append(f"EVIDENCE_CALIBRATION_NOT_EXCLUDED:{blocker}")
    elif blocker == "tasks_attested":
        need_hex("tasks_sha256")
        counts = details.get("task_counts")
        if not isinstance(counts, dict) or not counts or not all(
                type(v) is int and v > 0 for v in counts.values()):
            errs.append(f"EVIDENCE_DETAIL_BAD:{blocker}:task_counts")
    elif blocker == "registry_recount_hashed":
        need_hex("registry_sha256")
        pools = details.get("pool_counts")
        if not isinstance(pools, dict) or set(pools) != {"tam", "chulane"} \
                or not all(type(v) is int and v > 0 for v in pools.values()):
            errs.append(f"EVIDENCE_DETAIL_BAD:{blocker}:pool_counts")
    elif blocker == "anchor_criteria_hashed":
        need_hex("anchor_criteria_sha256")
    elif blocker == "external_audit_phase_a_pass":
        need_hex("report_sha256")
        if details.get("phase") != "A":
            errs.append(f"EVIDENCE_DETAIL_BAD:{blocker}:phase")
        if not str(details.get("auditor") or "").strip():
            errs.append(f"EVIDENCE_DETAIL_MISSING:{blocker}:auditor")
    elif blocker == "freeze_manifest_sha_recorded_externally":
        if not str(details.get("external_location") or "").strip():
            errs.append(f"EVIDENCE_DETAIL_MISSING:{blocker}:external_location")
        if details.get("recorded_sha256") != freeze_sha:
            errs.append(f"EVIDENCE_RECORDED_SHA_MISMATCH:{blocker}")

    # Mandatory subject file (F16 v2): every blocker is bound to real
    # bytes; a declared detail hash without its file clears nothing.
    subject_path = details.get("subject_path")
    subject_sha = details.get("subject_sha256")
    if not _is_hex64(subject_sha):
        errs.append(f"EVIDENCE_SUBJECT_SHA_INVALID:{blocker}")
    declared = next((details[k] for k in
                     ("tasks_sha256", "registry_sha256",
                      "anchor_criteria_sha256", "report_sha256")
                     if k in details), None)
    if declared is not None and declared != subject_sha:
        errs.append(f"EVIDENCE_SUBJECT_DECLARED_MISMATCH:{blocker}")
    if blocker == "freeze_manifest_sha_recorded_externally" \
            and subject_sha == freeze_sha:
        errs.append(f"EVIDENCE_SUBJECT_IS_FREEZE_MANIFEST:{blocker}")
    resolved, path_err = _resolve_inside(evidence_root, subject_path)
    if path_err:
        errs.append(f"EVIDENCE_SUBJECT_{path_err}:{blocker}")
    elif not resolved.is_file():
        errs.append(f"EVIDENCE_SUBJECT_MISSING:{blocker}")
    elif sha256_bytes(resolved.read_bytes()) != subject_sha:
        errs.append(f"EVIDENCE_SUBJECT_HASH_MISMATCH:{blocker}")
    return errs


def _resolve_inside(root: pathlib.Path, rel):
    """Resolve a relative evidence path; reject absolute/escaping/symlink-out."""
    if not isinstance(rel, str) or not rel.strip():
        return None, "PATH_INVALID"
    p = pathlib.PurePosixPath(rel)
    if p.is_absolute() or ".." in p.parts:
        return None, "PATH_ESCAPES_ROOT"
    root_resolved = root.resolve()
    resolved = (root_resolved / rel).resolve()
    if resolved != root_resolved and root_resolved not in resolved.parents:
        return None, "PATH_ESCAPES_ROOT"
    return resolved, None


def verify_evidence(evidence_manifest_path, freeze_manifest_path,
                    now: datetime | None = None,
                    max_age_days: int = DEFAULT_MAX_AGE_DAYS) -> list[str]:
    """Return a list of blocker/error codes; empty = all blockers cleared
    by verified evidence.  Never raises on bad input -- bad input blocks."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    errs: list[str] = []

    # --- freeze manifest: the binding target -------------------------------
    freeze_path = pathlib.Path(freeze_manifest_path) \
        if freeze_manifest_path else None
    if freeze_path is None or not freeze_path.is_file():
        return ["FREEZE_MANIFEST_MISSING"] + list(DRAW_BLOCKERS)
    freeze_bytes = freeze_path.read_bytes()
    freeze_sha = sha256_bytes(freeze_bytes)
    try:
        freeze_obj = json.loads(freeze_bytes.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return ["FREEZE_MANIFEST_NOT_JSON"] + list(DRAW_BLOCKERS)
    if not isinstance(freeze_obj, dict) \
            or not str(freeze_obj.get("schema") or "").strip():
        errs.append("FREEZE_MANIFEST_SCHEMA_MISSING")
    if isinstance(freeze_obj, dict):
        if freeze_obj.get("sample_state") not in (None, "NOT_DRAWN"):
            errs.append("FREEZE_MANIFEST_ALREADY_DRAWN")
        if freeze_obj.get("seed_read") is True:
            errs.append("FREEZE_MANIFEST_SEED_ALREADY_READ")

    # --- evidence manifest --------------------------------------------------
    manifest_path = pathlib.Path(evidence_manifest_path) \
        if evidence_manifest_path else None
    if manifest_path is None or not manifest_path.is_file():
        return errs + ["EVIDENCE_MANIFEST_MISSING"] + list(DRAW_BLOCKERS)
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError):
        return errs + ["EVIDENCE_MANIFEST_NOT_JSON"] + list(DRAW_BLOCKERS)
    if not isinstance(manifest, dict):
        return errs + ["EVIDENCE_MANIFEST_NOT_OBJECT"] + list(DRAW_BLOCKERS)
    if set(manifest) != _MANIFEST_KEYS:
        errs.append("EVIDENCE_MANIFEST_KEYS:" +
                    ",".join(sorted(set(manifest) ^ _MANIFEST_KEYS)))
    if manifest.get("schema") != EVIDENCE_MANIFEST_SCHEMA:
        errs.append("EVIDENCE_MANIFEST_SCHEMA_MISMATCH")
    if manifest.get("freeze_manifest_sha256") != freeze_sha:
        errs.append("EVIDENCE_MANIFEST_FREEZE_BINDING_MISMATCH")
    created_at = _parse_ts(manifest.get("created_at"))
    if created_at is None:
        errs.append("EVIDENCE_MANIFEST_CREATED_AT_INVALID")
    elif created_at > now + CLOCK_SKEW:
        errs.append("EVIDENCE_MANIFEST_CREATED_IN_FUTURE")
    elif now - created_at > timedelta(days=max_age_days):
        errs.append("EVIDENCE_MANIFEST_STALE")

    evidence = manifest.get("evidence")
    if not isinstance(evidence, dict):
        return errs + ["EVIDENCE_NOT_OBJECT"] + list(DRAW_BLOCKERS)
    if set(evidence) != set(DRAW_BLOCKERS):
        errs.append("EVIDENCE_BLOCKER_SET_MISMATCH:missing=" +
                    ",".join(sorted(set(DRAW_BLOCKERS) - set(evidence))) +
                    ":extra=" +
                    ",".join(sorted(set(evidence) - set(DRAW_BLOCKERS))))

    root = manifest_path.resolve().parent
    seen_paths, seen_hashes, issuers = {}, {}, {}
    for blocker in DRAW_BLOCKERS:
        entry = evidence.get(blocker)
        if entry is None:
            errs.append(f"BLOCKER_OPEN:{blocker}")
            continue
        if isinstance(entry, bool) or not isinstance(entry, dict):
            # The old boolean guard's input shape: hard stop, never clears.
            errs.append(f"EVIDENCE_BOOLEAN_ONLY:{blocker}")
            continue
        keys = set(entry)
        if not _ENTRY_KEYS <= keys <= _ENTRY_KEYS | _ENTRY_OPTIONAL_KEYS:
            errs.append(f"EVIDENCE_ENTRY_KEYS:{blocker}:" +
                        ",".join(sorted(keys ^ _ENTRY_KEYS)))
            continue
        if entry.get("verdict") != EXPECTED_VERDICT[blocker]:
            errs.append(f"EVIDENCE_VERDICT_MISMATCH:{blocker}:"
                        f"{entry.get('verdict')!r}")
        if entry.get("freeze_manifest_sha256") != freeze_sha:
            errs.append(f"EVIDENCE_FREEZE_BINDING_MISMATCH:{blocker}")
        if not _is_hex64(entry.get("sha256")):
            errs.append(f"EVIDENCE_SHA_INVALID:{blocker}")
        issuer = entry.get("issuer")
        if not isinstance(issuer, str) or not issuer.strip():
            errs.append(f"EVIDENCE_ISSUER_MISSING:{blocker}")
        else:
            issuers[blocker] = issuer.strip()
        issued_at = _parse_ts(entry.get("issued_at"))
        if issued_at is None:
            errs.append(f"EVIDENCE_ISSUED_AT_INVALID:{blocker}")
        else:
            if issued_at > now + CLOCK_SKEW:
                errs.append(f"EVIDENCE_ISSUED_IN_FUTURE:{blocker}")
            if now - issued_at > timedelta(days=max_age_days):
                errs.append(f"EVIDENCE_STALE:{blocker}")
            if created_at is not None and issued_at > created_at + CLOCK_SKEW:
                errs.append(f"EVIDENCE_ISSUED_AFTER_MANIFEST:{blocker}")
        if "expires_at" in entry:
            expires = _parse_ts(entry.get("expires_at"))
            if expires is None or expires <= now:
                errs.append(f"EVIDENCE_EXPIRED:{blocker}")

        resolved, path_err = _resolve_inside(root, entry.get("path"))
        if path_err:
            errs.append(f"EVIDENCE_{path_err}:{blocker}")
            continue
        if str(resolved) in seen_paths:
            errs.append(f"EVIDENCE_FILE_REUSED:{blocker}:"
                        f"also={seen_paths[str(resolved)]}")
        seen_paths[str(resolved)] = blocker
        if not resolved.is_file():
            errs.append(f"EVIDENCE_FILE_MISSING:{blocker}:{entry.get('path')}")
            continue
        data = resolved.read_bytes()
        if not data or len(data) > MAX_EVIDENCE_BYTES:
            errs.append(f"EVIDENCE_FILE_SIZE:{blocker}:{len(data)}")
            continue
        actual_sha = sha256_bytes(data)
        if actual_sha != entry.get("sha256"):
            errs.append(f"EVIDENCE_HASH_MISMATCH:{blocker}")
            continue
        if actual_sha in seen_hashes:
            errs.append(f"EVIDENCE_CONTENT_REUSED:{blocker}:"
                        f"also={seen_hashes[actual_sha]}")
        seen_hashes[actual_sha] = blocker

        # Evidence file content must agree with the manifest entry.
        try:
            doc = json.loads(data.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            errs.append(f"EVIDENCE_NOT_JSON:{blocker}")
            continue
        if not isinstance(doc, dict):
            errs.append(f"EVIDENCE_NOT_OBJECT:{blocker}")
            continue
        dkeys = set(doc)
        if not _EVIDENCE_KEYS <= dkeys <= _EVIDENCE_KEYS | _EVIDENCE_OPTIONAL_KEYS:
            errs.append(f"EVIDENCE_DOC_KEYS:{blocker}:" +
                        ",".join(sorted(dkeys ^ _EVIDENCE_KEYS)))
        if doc.get("schema") != EVIDENCE_SCHEMA:
            errs.append(f"EVIDENCE_DOC_SCHEMA_MISMATCH:{blocker}")
        if doc.get("blocker") != blocker:
            errs.append(f"EVIDENCE_DOC_BLOCKER_MISMATCH:{blocker}")
        if doc.get("verdict") != EXPECTED_VERDICT[blocker]:
            errs.append(f"EVIDENCE_DOC_VERDICT_MISMATCH:{blocker}")
        if doc.get("freeze_manifest_sha256") != freeze_sha:
            errs.append(f"EVIDENCE_DOC_FREEZE_BINDING_MISMATCH:{blocker}")
        if doc.get("issuer") != entry.get("issuer"):
            errs.append(f"EVIDENCE_DOC_ISSUER_MISMATCH:{blocker}")
        if doc.get("issued_at") != entry.get("issued_at"):
            errs.append(f"EVIDENCE_DOC_ISSUED_AT_MISMATCH:{blocker}")
        if doc.get("expires_at") != entry.get("expires_at"):
            errs.append(f"EVIDENCE_DOC_EXPIRES_AT_MISMATCH:{blocker}")
        for hit in _placeholder_hits(doc):
            errs.append(f"EVIDENCE_PLACEHOLDER:{blocker}:{hit}")
        errs += _check_details(blocker, doc.get("details"), freeze_sha, root)

    # Component binding: if the freeze manifest is the unified manifest,
    # subject hashes for bound components must equal the component SHA.
    comps = freeze_obj.get("components") if isinstance(freeze_obj, dict) else None
    if isinstance(comps, dict):
        comp_for = {"tasks_attested": "evidence_tasks",
                    "registry_recount_hashed": "evidence_registry",
                    "anchor_criteria_hashed": "evidence_anchor_criteria",
                    "external_audit_phase_a_pass": "evidence_external_audit",
                    "owner_pilot_fresh_acceptance": "evidence_owner"}
        for blocker, role in comp_for.items():
            entry = evidence.get(blocker) if isinstance(evidence, dict) else None
            comp = comps.get(role)
            if isinstance(entry, dict) and isinstance(comp, dict):
                doc_path, perr = _resolve_inside(root, entry.get("path"))
                if not perr and doc_path.is_file():
                    try:
                        doc = json.loads(doc_path.read_bytes().decode())
                        subj = (doc.get("details") or {}).get("subject_sha256")
                    except (ValueError, UnicodeDecodeError):
                        subj = None
                    if subj != comp.get("sha256"):
                        errs.append(
                            f"EVIDENCE_SUBJECT_NOT_FREEZE_COMPONENT:{blocker}")
    # Independence: audit issuer distinct from every other issuer, and
    # owner distinct from audit/tasks (self-attestation clears nothing).
    audit_issuer = issuers.get("external_audit_phase_a_pass")
    others = {v for k, v in issuers.items()
              if k != "external_audit_phase_a_pass"}
    if audit_issuer and audit_issuer in others:
        errs.append("EVIDENCE_AUDIT_NOT_INDEPENDENT")
    if len(set(issuers.values())) != len(issuers):
        errs.append("EVIDENCE_ISSUERS_NOT_DISTINCT")
    return errs


def draw_guard(state_or_manifest_path, freeze_manifest_path=None,
               now: datetime | None = None,
               max_age_days: int = DEFAULT_MAX_AGE_DAYS) -> list[str]:
    """Drop-in replacement for the old boolean ``draw_guard(state)``.

    A dict (the old boolean state) is a hard stop.  Only an evidence
    manifest path plus the freeze manifest it must bind to can clear the
    blockers; empty return = evidence verified (this module still does
    not draw anything)."""
    if isinstance(state_or_manifest_path, dict) or \
            isinstance(state_or_manifest_path, bool) or \
            state_or_manifest_path is None:
        return (["BOOLEAN_STATE_REJECTED:evidence manifest required"]
                + [f"BLOCKER_OPEN:{b}" for b in DRAW_BLOCKERS])
    if not freeze_manifest_path:
        return (["FREEZE_MANIFEST_REQUIRED"]
                + [f"BLOCKER_OPEN:{b}" for b in DRAW_BLOCKERS])
    return verify_evidence(state_or_manifest_path, freeze_manifest_path,
                           now=now, max_age_days=max_age_days)


def build_evidence_manifest(evidence_root, freeze_manifest_path,
                            evidence_paths: dict,
                            created_at: datetime | None = None) -> dict:
    """Assemble an evidence manifest from existing evidence files.

    Hashes are computed from file bytes and issuer/verdict/timestamps are
    copied from the evidence documents themselves, so the manifest matches
    the files by construction.  ``verify_evidence`` still re-checks
    everything independently; building is not clearing."""
    root = pathlib.Path(evidence_root).resolve()
    freeze_sha = sha256_bytes(pathlib.Path(freeze_manifest_path).read_bytes())
    if set(evidence_paths) != set(DRAW_BLOCKERS):
        raise ValueError(f"evidence_paths must cover exactly {DRAW_BLOCKERS}")
    evidence = {}
    for blocker in DRAW_BLOCKERS:
        rel = evidence_paths[blocker]
        resolved, path_err = _resolve_inside(root, rel)
        if path_err or not resolved.is_file():
            raise ValueError(f"evidence file missing/escaping: {blocker}:{rel}")
        data = resolved.read_bytes()
        doc = json.loads(data.decode("utf-8"))
        entry = {
            "path": rel,
            "sha256": sha256_bytes(data),
            "freeze_manifest_sha256": freeze_sha,
            "issued_at": doc["issued_at"],
            "issuer": doc["issuer"],
            "verdict": doc["verdict"],
        }
        if "expires_at" in doc:
            entry["expires_at"] = doc["expires_at"]
        evidence[blocker] = entry
    created = (created_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    return {
        "schema": EVIDENCE_MANIFEST_SCHEMA,
        "freeze_manifest_sha256": freeze_sha,
        "created_at": created.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "evidence": evidence,
    }
