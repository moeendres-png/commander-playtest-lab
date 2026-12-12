#!/usr/bin/env python3
"""Freeze-manifest and evaluation-receipt creation/verification (V2).

The freeze manifest binds every toolchain/contract/packet/key/test file by
relative POSIX path + SHA-256 + size, plus a digest over the entry list, so
adding, removing or editing any frozen file is detected. Paths are always
relative to the manifest root — nothing depends on the original machine.

A receipt binds one evaluation outcome to the exact freeze manifest, contract,
key, packet, raw-answer and audit hashes that produced it. Verifying a
receipt recomputes those bindings; any drift is collected as an issue.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v2core import (HEX64, TOOLCHAIN_VERSION, Issues, check_exact_keys,
                    digest_obj, is_int, is_str, parse_json_strict,
                    sha256_bytes)

MANIFEST_SCHEMA = "FREEZE_MANIFEST_V2"
RECEIPT_SCHEMA = "EVALUATION_RECEIPT_V2"
MANIFEST_NAME = "freeze-manifest.json"
EXCLUDED_DIRS = {"__pycache__", ".git"}
EXCLUDED_SUFFIXES = {".pyc", ".zip"}


def _iter_files(root: pathlib.Path):
    root = root.resolve()
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(root)
        if any(part in EXCLUDED_DIRS for part in rel.parts):
            continue
        if rel.suffix in EXCLUDED_SUFFIXES or rel.name == MANIFEST_NAME:
            continue
        yield rel.as_posix(), path


def manifest_digest(entries):
    return digest_obj({"schema": MANIFEST_SCHEMA, "entries": entries})


def create_manifest(root):
    root = pathlib.Path(root)
    entries = []
    for rel, path in _iter_files(root):
        data = path.read_bytes()
        entries.append({"path": rel, "sha256": sha256_bytes(data),
                        "bytes": len(data)})
    entries.sort(key=lambda e: e["path"])
    return {"schema": MANIFEST_SCHEMA, "toolchain_version": TOOLCHAIN_VERSION,
            "entries": entries, "manifest_digest": manifest_digest(entries)}


def _safe_rel(path):
    return (is_str(path) and path and not path.startswith("/")
            and "\\" not in path
            and all(part not in ("", ".", "..") for part in path.split("/")))


def verify_manifest(root, manifest):
    """Returns Issues; empty means the tree matches the freeze exactly."""
    issues = Issues()
    root = pathlib.Path(root).resolve()
    if not check_exact_keys(manifest, {"schema", "toolchain_version",
                                       "entries", "manifest_digest"},
                            issues, "<manifest>"):
        return issues
    if manifest["schema"] != MANIFEST_SCHEMA:
        issues.add("MANIFEST_SCHEMA", "MANIFEST", "<manifest>", "schema",
                   f"expected {MANIFEST_SCHEMA}")
    entries = manifest["entries"]
    if not isinstance(entries, list) or not entries:
        issues.add("MANIFEST_EMPTY", "MANIFEST", "<manifest>", "entries",
                   "freeze manifest has no entries")
        return issues
    if manifest["manifest_digest"] != manifest_digest(entries):
        issues.add("MANIFEST_DIGEST", "MANIFEST", "<manifest>",
                   "manifest_digest",
                   "entry list does not match manifest_digest (tampered list)")
    listed = {}
    for entry in entries:
        path = entry.get("path") if isinstance(entry, dict) else None
        ident = path if is_str(path) else "<entry>"
        if not check_exact_keys(entry, {"path", "sha256", "bytes"}, issues,
                                ident, "entries"):
            continue
        if not _safe_rel(path):
            issues.add("MANIFEST_PATH", "MANIFEST", ident, "path",
                       "manifest path must be a safe relative POSIX path")
            continue
        if path in listed:
            issues.add("MANIFEST_DUPLICATE", "MANIFEST", path, "path",
                       "duplicate manifest entry")
            continue
        listed[path] = entry
        if not (is_str(entry["sha256"]) and HEX64.fullmatch(entry["sha256"])):
            issues.add("MANIFEST_HASH", "MANIFEST", path, "sha256",
                       "entry sha256 malformed")
        if not is_int(entry["bytes"]) or entry["bytes"] < 0:
            issues.add("MANIFEST_SIZE", "MANIFEST", path, "bytes",
                       "entry bytes must be a non-negative int")
        target = (root / path).resolve()
        if not target.is_relative_to(root):
            issues.add("MANIFEST_PATH", "MANIFEST", path, "path",
                       "manifest path escapes freeze root")
            continue
        if not target.is_file():
            issues.add("MANIFEST_MISSING", "MANIFEST", path, "path",
                       "frozen file missing")
            continue
        data = target.read_bytes()
        if sha256_bytes(data) != entry["sha256"] or len(data) != entry["bytes"]:
            issues.add("MANIFEST_CHANGED", "MANIFEST", path, "sha256",
                       "frozen file content changed since freeze")
    for rel, _ in _iter_files(root):
        if rel not in listed:
            issues.add("MANIFEST_EXTRA", "MANIFEST", rel, "path",
                       "file present but not in freeze manifest")
    return issues


# ----------------------------------------------------------------- receipt --
RECEIPT_FIELDS = {"schema", "toolchain_version", "run_id", "issued_utc",
                  "freeze_manifest_sha256", "contract_sha256", "key_sha256",
                  "bindings", "result", "receipt_digest"}


def receipt_digest(receipt):
    body = {k: v for k, v in receipt.items() if k != "receipt_digest"}
    return digest_obj(body)


def create_receipt(*, run_id, issued_utc, freeze_manifest_sha256,
                   contract_sha256, key_sha256, bindings, result):
    receipt = {"schema": RECEIPT_SCHEMA,
               "toolchain_version": TOOLCHAIN_VERSION,
               "run_id": run_id, "issued_utc": issued_utc,
               "freeze_manifest_sha256": freeze_manifest_sha256,
               "contract_sha256": contract_sha256,
               "key_sha256": key_sha256,
               "bindings": bindings, "result": result}
    receipt["receipt_digest"] = receipt_digest(receipt)
    return receipt


def verify_receipt(receipt, *, run_id, freeze_manifest_sha256,
                   contract_sha256, key_sha256, bindings, result):
    """Compare a receipt against freshly recomputed bindings/result."""
    issues = Issues()
    if not check_exact_keys(receipt, RECEIPT_FIELDS, issues, "<receipt>"):
        return issues
    if receipt["schema"] != RECEIPT_SCHEMA:
        issues.add("RECEIPT_SCHEMA", "RECEIPT", "<receipt>", "schema",
                   f"expected {RECEIPT_SCHEMA}")
    if receipt["receipt_digest"] != receipt_digest(receipt):
        issues.add("RECEIPT_DIGEST", "RECEIPT", "<receipt>", "receipt_digest",
                   "receipt content does not match receipt_digest")
    expected = {"run_id": run_id,
                "freeze_manifest_sha256": freeze_manifest_sha256,
                "contract_sha256": contract_sha256,
                "key_sha256": key_sha256,
                "bindings": bindings, "result": result}
    for field_name, want in expected.items():
        if receipt.get(field_name) != want:
            issues.add("RECEIPT_BINDING", "RECEIPT", "<receipt>", field_name,
                       f"receipt {field_name} does not match recomputed "
                       "binding (run/freeze/contract/key/files/result drift)")
    return issues


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create")
    c.add_argument("root", type=pathlib.Path)
    c.add_argument("--out", type=pathlib.Path,
                   help="default: <root>/freeze-manifest.json")
    v = sub.add_parser("verify")
    v.add_argument("root", type=pathlib.Path)
    v.add_argument("--manifest", type=pathlib.Path,
                   help="default: <root>/freeze-manifest.json")
    v.add_argument("--expected-sha256",
                   help="expected SHA-256 of the manifest file bytes")
    args = ap.parse_args(argv)
    if args.cmd == "create":
        manifest = create_manifest(args.root)
        out = args.out or (args.root / MANIFEST_NAME)
        if out.exists():
            print(json.dumps({"state": "FAIL_CLOSED",
                              "reason": "refusing to overwrite manifest"}))
            return 1
        out.parent.mkdir(parents=True, exist_ok=True)
        data = (json.dumps(manifest, indent=2, ensure_ascii=False,
                           allow_nan=False) + "\n").encode("utf-8")
        with out.open("xb") as fh:
            fh.write(data)
        print(json.dumps({"state": "FROZEN", "entries": len(manifest["entries"]),
                          "manifest_sha256": sha256_bytes(data),
                          "manifest_digest": manifest["manifest_digest"]}))
        return 0
    manifest_path = args.manifest or (args.root / MANIFEST_NAME)
    try:
        raw = manifest_path.read_bytes()
        manifest = parse_json_strict(raw.decode("utf-8"), str(manifest_path))
    except (OSError, ValueError) as exc:
        print(json.dumps({"state": "FAIL_CLOSED", "reason": str(exc)}))
        return 1
    issues = verify_manifest(args.root, manifest)
    if args.expected_sha256 and sha256_bytes(raw) != args.expected_sha256:
        issues.add("MANIFEST_FILE_HASH", "MANIFEST", str(manifest_path),
                   "sha256", "manifest file hash != expected freeze hash")
    print(json.dumps({"state": "FREEZE_OK" if not issues else "FAIL",
                      "issues": issues.as_list()}, ensure_ascii=False))
    return 0 if not issues else 1


if __name__ == "__main__":
    sys.exit(main())
