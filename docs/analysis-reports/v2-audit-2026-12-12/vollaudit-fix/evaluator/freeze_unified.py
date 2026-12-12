#!/usr/bin/env python3
"""Einheitliches Freeze-Manifest (Lane B, 2026-12-12): bindet Validator,
Evaluator, Draw-Guard/Builder, Regeln, Vertrag und Evidence-Komponenten
in EINEM Manifest mit SHA-256 je Datei. Jede Aenderung an einer Komponente
(z. B. Gate-Schwelle im Vertrag) aendert deren Hash -> Manifest-Verifikation
schlaegt fehl und der Manifest-Hash selbst aendert sich; ein neuer Freeze
mit neuer externer Aufzeichnung ist noetig (F19/H01). Kein Draw, kein Seed.
"""
from __future__ import annotations
import hashlib, json, pathlib, re

SCHEMA = "UNIFIED_FREEZE_MANIFEST_V1"
HEX64 = re.compile(r"^[a-f0-9]{64}$")
# role -> (relative path, status). Status ehrlich: Evidence-Komponenten
# existieren als Dateien, loeschen aber keinen Blocker (keine Receipts).
COMPONENTS = {
    "validator": ("validator/validate_v2.py", "BOUND"),
    "validator_core": ("validator/v2core.py", "BOUND"),
    "validator_freeze": ("validator/freeze_v2.py", "BOUND"),
    "validator_schema": ("validator/SCHEMA.md", "BOUND"),
    "evaluator": ("evaluate_v2.py", "BOUND"),
    "draw_guard": ("draw_guard.py", "BOUND"),
    "draw_builder": ("draw_builder.py", "BOUND_SYNTHETIC_ONLY"),
    "freeze_unified": ("freeze_unified.py", "BOUND"),
    "contract": ("contract/05-evaluation-contract.frozen.json", "BOUND"),
    "rules": ("rules/rule-facts-semantik.json", "BOUND_AS_IS_S_A_CORRECTIONS_OTHER_LANE"),
    "evidence_index": ("evidence/evidence-index.json", "PRESENT_NOT_A_RECEIPT"),
    "evidence_owner": ("evidence/owner-acceptance.md", "PRESENT_NOT_A_RECEIPT"),
    "evidence_tasks": ("evidence/tasks-key.json", "PRESENT_NOT_A_RECEIPT"),
    "evidence_registry": ("evidence/registry-recount.json", "PRESENT_NOT_A_RECEIPT"),
    "evidence_anchor_criteria": ("evidence/anchor-criteria.md", "PRESENT_NOT_A_RECEIPT"),
    "evidence_external_audit": ("evidence/external-audit-phase-a.md", "PRESENT_NOT_A_RECEIPT_FAIL"),
    "evidence_external_record": ("evidence/freeze-manifest-external-comment.md", "PRESENT_NOT_A_RECEIPT_NOT_POSTED"),
}
DRAW_BLOCKERS = ("owner_pilot_fresh_acceptance", "tasks_attested",
                 "registry_recount_hashed", "anchor_criteria_hashed",
                 "external_audit_phase_a_pass",
                 "freeze_manifest_sha_recorded_externally")

def sha256_bytes(b): return hashlib.sha256(b).hexdigest()

def build_manifest(root, *, components=COMPONENTS, schema=SCHEMA,
                   version="2026-12-12-lane-b") -> dict:
    root = pathlib.Path(root)
    comps = {}
    for role, (rel, status) in sorted(components.items()):
        data = (root / rel).read_bytes()
        comps[role] = {"path": rel, "sha256": sha256_bytes(data),
                       "bytes": len(data), "status": status}
    m = {"schema": schema, "version": version,
         "sample_state": "NOT_DRAWN", "seed_read": False,
         "draw_blockers_open": list(DRAW_BLOCKERS),
         "classification_cap": "PILOT_RELIABILITY_DIAGNOSTIC_PILOT_FRESH_WAVE_EXPOSED_NO_FULL_RELEASE_G12_NOT_ESTABLISHED",
         "human_holdout": "NOT_ESTABLISHED", "components": comps}
    m["manifest_digest"] = sha256_bytes(json.dumps(
        {k: v for k, v in m.items()}, sort_keys=True,
        separators=(",", ":")).encode())
    return m

def verify_manifest(root, manifest, *, components=COMPONENTS,
                    schema=SCHEMA) -> list[str]:
    """[] nur wenn jede Komponente bytegenau dem Manifest entspricht."""
    root = pathlib.Path(root); errs = []
    if not isinstance(manifest, dict) or manifest.get("schema") != schema:
        return ["UNIFIED_FREEZE_SCHEMA_MISMATCH"]
    if manifest.get("sample_state") != "NOT_DRAWN":
        errs.append("UNIFIED_FREEZE_ALREADY_DRAWN")
    if manifest.get("seed_read") is not False:
        errs.append("UNIFIED_FREEZE_SEED_READ")
    comps = manifest.get("components")
    if not isinstance(comps, dict) or set(comps) != set(components):
        return errs + ["UNIFIED_FREEZE_COMPONENT_SET_MISMATCH"]
    for role, (rel, status) in sorted(components.items()):
        e = comps[role]
        if not isinstance(e, dict) or set(e) != {"path", "sha256", "bytes", "status"} \
                or e.get("path") != rel or e.get("status") != status \
                or type(e.get("bytes")) is not int or e["bytes"] <= 0 \
                or not HEX64.match(str(e.get("sha256", ""))):
            errs.append(f"UNIFIED_FREEZE_ENTRY_BAD:{role}"); continue
        p = root / rel
        if not p.is_file():
            errs.append(f"UNIFIED_FREEZE_COMPONENT_MISSING:{role}"); continue
        data = p.read_bytes()
        if sha256_bytes(data) != e["sha256"] or len(data) != e.get("bytes"):
            errs.append(f"UNIFIED_FREEZE_COMPONENT_HASH_MISMATCH:{role}")
    digest = sha256_bytes(json.dumps(
        {k: v for k, v in manifest.items() if k != "manifest_digest"},
        sort_keys=True, separators=(",", ":")).encode())
    if manifest.get("manifest_digest") != digest:
        errs.append("UNIFIED_FREEZE_DIGEST_MISMATCH")
    return errs

if __name__ == "__main__":
    import sys
    root = pathlib.Path(__file__).resolve().parent
    if len(sys.argv) > 1 and sys.argv[1] == "build":
        m = build_manifest(root)
        (root / "freeze-manifest.unified.json").write_text(
            json.dumps(m, indent=2, ensure_ascii=False) + "\n")
        print(sha256_bytes((root / "freeze-manifest.unified.json").read_bytes()))
    else:
        m = json.loads((root / "freeze-manifest.unified.json").read_text())
        errs = verify_manifest(root, m)
        print(json.dumps({"errors": errs,
                          "manifest_sha256": sha256_bytes(
                              (root / "freeze-manifest.unified.json").read_bytes())}))
        sys.exit(1 if errs else 0)
