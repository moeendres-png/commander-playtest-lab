#!/usr/bin/env python3
"""Ausfuehrbare Freeze-Pipeline Pilot-V3 (Lane C, 2026-12-12).

Schliesst die technischen Freeze-Entscheidungen als Code, OHNE eine echte
Stichprobe zu ziehen: Dieses Modul enthaelt bewusst KEINE Draw-Funktion fuer
echte Pools und liest keinen Seed. Es bietet:
  - Sitzungsplan-Generator + Verifikation (57 statt 63),
  - kanonische Enums (land/fixing, HOLD_FACTS) ohne stille Konversion,
  - Envelope-Bindung (context_id/model/deck/kind/stage/rater/family),
  - strikte Rating-Validierung ueber der V2-Toolchain inkl. der zwei
    Restluecken aus strict-pipeline.md (Claim an fremde Karte; bare CLI
    ohne Erwartungswert bindet nichts -> hier sind Erwartungswerte Pflicht),
  - strikten G_hol-Validator (eigene Form ausserhalb des V2-Validators),
  - Tasks-Key-Validator (Zaehlungen/Design, synthetisch/Platzhalter = Stopp),
  - Registry-/Pool-Recount (nur Zaehlung, keine Auswahl),
  - Draw-Guard: verweigert, solange ein Freeze-Blocker offen ist; ein
    Blocker wird nur durch gehashte, an das aktuelle Freeze-Manifest
    gebundene Nachweise geloescht (draw_guard.py), nie durch Wahrheitswerte,
  - synthetischen Self-Test (nur synthetische IDs, kein echter Pool).

Portabler Import (Lane TECH, 2026-12-12): Die V2-Toolchain liegt als
gebuendelte Kopie relativ zu dieser Datei in ``validator/`` (Validator-
Stand mit geschlossenen Luecken, 87 Tests).  Es gibt KEINEN harten
~/workspace-Pfad mehr; das Paket laeuft aus einem frisch entpackten ZIP
an beliebiger Stelle.  Aufloesungsreihenfolge:
  1. Umgebungsvariable V2_VALIDATOR_DIR (explizit, muss vollstaendig sein),
  2. <Pipeline-Verzeichnis>/validator,
  3. <Pipeline-Verzeichnis>/validator/tech,
  4. <Pipeline-Verzeichnis>/../validator/tech,
  5. <Pipeline-Verzeichnis> selbst (Pipeline in den Tech-Root kopiert).
Die drei importierten Module sind per SHA-256 gepinnt (Stand des
Validator-Pakets v2-freeze-2026-12-12/validator/tech); Abweichung oder
fehlender Validator = harter Stopp mit Liste der gesuchten Pfade, keine
stille Ersatzversion (die aeltere Workspace-Toolchain wuerde abgelehnt).
"""
from __future__ import annotations

import argparse
import collections
import copy
import hashlib
import json
import os
import pathlib
import re
import sys
import uuid
from datetime import datetime, timedelta, timezone

# SHA-256 pins of the bundled validator modules (Vollaudit-fix
# stand 2026-12-12, F01-F14 closed; see REPORT.md).  Updating the
# validator requires deliberately updating these pins.
VALIDATOR_PINS = {
    "validate_v2.py":
        "28c6f12c742fd853711c04f9a021f9cac4ead67a3cdb3a4cf8396b358527460d",
    "v2core.py":
        "a99a9510707698907484e630ac7db6a6fd93990463b232f80fd1fd8ba0683645",
    "evaluate_v2.py":
        "e5cff61d46f2bccb8f3fefe5a3091ede1c14138c52f2c2e56f65526ffeee9fb7",
}


def _find_validator_dir() -> pathlib.Path:
    here = pathlib.Path(__file__).resolve().parent
    candidates = []
    env_dir = os.environ.get("V2_VALIDATOR_DIR")
    if env_dir:
        candidates.append(pathlib.Path(env_dir).expanduser())
    candidates += [here / "validator", here / "validator" / "tech",
                   here.parent / "validator" / "tech", here]
    searched = []
    for cand in candidates:
        searched.append(str(cand))
        if all((cand / name).is_file() for name in VALIDATOR_PINS):
            for name, pin in VALIDATOR_PINS.items():
                actual = hashlib.sha256((cand / name).read_bytes()).hexdigest()
                if actual != pin:
                    raise SystemExit(
                        f"Validator-Modul {name} in {cand} weicht vom "
                        f"gepinnten Stand ab (sha256={actual}, "
                        f"erwartet={pin}). Harter Stopp: keine stille "
                        f"Ersatzversion. Gebuendelten validator/-Ordner "
                        f"verwenden oder Pin bewusst aktualisieren.")
            return cand
    raise SystemExit(
        "V2-Validator nicht gefunden (kein Workspace-Fallback). Gesucht in:\n"
        + "\n".join(f"  - {p}" for p in searched)
        + "\nDas Paket muss den gebuendelten validator/-Ordner neben "
          "freeze_pipeline.py enthalten, oder V2_VALIDATOR_DIR muss auf "
          "ein vollstaendiges Validator-Verzeichnis zeigen.")


TECH_DIR = _find_validator_dir()
sys.path.insert(0, str(TECH_DIR))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from validate_v2 import validate_answers, ROLES, RATING_STATUSES  # noqa: E402
from v2core import Issues as _Issues, check_answer_vector as _check_vector  # noqa: E402
from v2core import UUID as _UUID_RE, digest_obj, sha256_bytes  # noqa: E402
from evaluate_v2 import normalize_family  # noqa: E402
from draw_guard import DRAW_BLOCKERS, draw_guard as _evidence_draw_guard  # noqa: E402,F401

MODEL_IDS = {"tam": "TAM-FUNCTION-B3-4P-V2",
             "chulane": "CHULANE-LANDVALUE-B3-6TO8P-V2"}
CONTEXT_IDS = {"tam": "TAM-CTX-B3-4P-2026-12-12",
               "chulane": "CHULANE-CTX-B3-7P-REF-2026-12-12"}
DECKS = ("tam", "chulane")
STRATA = ("land", "typical", "complex", "other")

# Kanonische Enums (Freeze-Punkte 2+3). Vertragsaliasse werden NICHT still
# konvertiert; sie sind in Rueckgaben Fehler.
CANONICAL_ROLE = "land/fixing"
REJECTED_ROLE_ALIASES = {"land_fixing"}
CANONICAL_HOLD_FACTS = "HOLD_FACTS"
REJECTED_HOLD_ALIASES = {"HOLD_INPUT"}

# Modelluebergreifende Besetzung: feste Slots in beiden Decks, drei Familien.
SLOTS = {
    "A": {"family": "Anthropic", "model_family_label": "Claude"},
    "B": {"family": "OpenAI", "model_family_label": "ChatGPT"},
    "C": {"family": "Google", "model_family_label": "Gemini"},
}

# Sitzungsarten je Stage/Deck. Das ist die korrigierte Zaehlung:
# Preflight 4 je RaterxDeck; Pilot TAM 5, Chulane 6 (Edges nur Chulane).
SESSION_KINDS = {
    "preflight": {"tam": ["cards", "mechanics", "pairs", "ghol"],
                  "chulane": ["cards", "mechanics", "pairs", "ghol"]},
    "pilot": {"tam": ["cards", "mechanics", "pairs", "ghol", "retest"],
              "chulane": ["cards", "mechanics", "pairs", "edges",
                          "ghol", "retest"]},
}
SESSION_SIZES = {
    ("preflight", "cards"): 12, ("preflight", "mechanics"): 6,
    ("preflight", "pairs"): 8, ("preflight", "ghol"): 6,
    ("pilot", "cards"): 60,  # 48 Pilot + 12 Anker blind gemischt
    ("pilot", "mechanics"): 12, ("pilot", "pairs"): 24,
    ("pilot", "edges"): 12, ("pilot", "ghol"): 24, ("pilot", "retest"): 12,
}
PACKET_KIND = {"cards": "pilot", "mechanics": "mechanics", "pairs": "pairs",
               "edges": "edges", "retest": "retest", "ghol": "ghol_external"}


def session_plan() -> list[dict]:
    """Enumeriert alle 57 Sitzungen deterministisch (keine Karten, kein Draw)."""
    out = []
    for stage in ("preflight", "pilot"):
        for deck in DECKS:
            for slot in ("A", "B", "C"):
                for kind in SESSION_KINDS[stage][deck]:
                    deps = []
                    if kind == "ghol":
                        deps = [f"{deck}-{stage}-cards-{slot}-locked",
                                f"{deck}-{stage}-mechanics-{slot}-locked",
                                f"{deck}-{stage}-pairs-{slot}-locked"]
                        if deck == "chulane" and stage == "pilot":
                            deps.append(f"{deck}-{stage}-edges-{slot}-locked")
                    if kind == "retest":
                        deps = ["main_and_ghol_end_both_decks_same_slot",
                                "min_gap_hours>=24"]
                    out.append({
                        "session_key": f"{deck}-{stage}-{kind}-{slot}",
                        "stage": stage, "deck": deck, "kind": kind,
                        "packet_kind": PACKET_KIND[kind],
                        "slot": slot, "family": SLOTS[slot]["family"],
                        "model_family_label": SLOTS[slot]["model_family_label"],
                        "model_id": MODEL_IDS[deck],
                        "context_id": CONTEXT_IDS[deck],
                        "n_items": SESSION_SIZES[(stage, kind)],
                        "depends_on": deps,
                        "fresh_session": True, "one_packet_only": True,
                    })
    return out



def session_plan_content_sha256(plan=None) -> str:
    """Canonical hash of the full 57-session content (F07)."""
    return digest_obj(session_plan() if plan is None else plan)


def verify_session_plan(plan: list[dict]) -> dict:
    """Exact content verification of all 57 sessions (F07).

    Every session dict is compared field-for-field against the frozen
    plan (stage/deck/kind/packet_kind/slot/family/label/model/context/
    n_items/dependencies/flags), by session_key. Same keys with falsified
    kind/size are rejected. No assert: must also fire under python -O.
    Raises ValueError with all deviations.
    """
    if not isinstance(plan, list):
        raise ValueError(f"session plan must be a list, got {type(plan).__name__}")
    expected = {x["session_key"]: x for x in session_plan()}
    errors, seen = [], {}
    for i, entry in enumerate(plan):
        if not isinstance(entry, dict):
            errors.append(f"entry[{i}] not an object"); continue
        key = entry.get("session_key")
        if not isinstance(key, str) or key not in expected:
            errors.append(f"entry[{i}] unknown session_key {key!r}"); continue
        if key in seen:
            errors.append(f"duplicate session_key {key}"); continue
        seen[key] = entry
        want = expected[key]
        if entry != want:
            diff = sorted(k for k in set(entry) | set(want)
                          if entry.get(k) != want.get(k))
            errors.append(f"{key}: fields differ {diff} (got kind="
                          f"{entry.get('kind')!r} n_items={entry.get('n_items')!r}, "
                          f"want kind={want['kind']!r} n_items={want['n_items']})")
    for key in sorted(set(expected) - set(seen)):
        errors.append(f"missing session {key}")
    if len(plan) != 57:
        errors.append(f"plan has {len(plan)} entries, want exactly 57")
    if errors:
        raise ValueError("SESSION_PLAN_MISMATCH: " + "; ".join(errors))
    by_family = collections.Counter(x["family"] for x in plan)
    return {"total": 57, "preflight": 24, "pilot": 33, "pilot_tam": 15,
            "pilot_chulane": 18, "per_family": dict(by_family),
            "content_sha256": session_plan_content_sha256(plan),
            "error_source": "Pilot-Tabelle 6/7 statt Artenlisten 5/6 je Rater"}

# ---------------------------------------------------------------- Envelope --

ENVELOPE_FIELDS = {"deck", "kind", "stage", "slot", "family", "session_key",
                   "context_id", "model_id", "packet_kind", "packet_sha256",
                   "packet_bytes_sha256", "expected_oracle_digests",
                   "expected_source_sha256"}


def _expected_session(envelope):
    if not isinstance(envelope, dict):
        return None
    for entry in session_plan():
        if entry["session_key"] == envelope.get("session_key"):
            return entry
    return None


def _packet_hash_errors(packet, envelope, packet_bytes):
    errs = []
    claimed = envelope.get("packet_sha256")
    if not isinstance(claimed, str) or not claimed:
        errs.append("PACKET_SHA256_MISSING:packet_sha256 is mandatory "
                    "(canonical packet digest, coordinator-bound)")
    elif claimed != digest_obj(packet):
        errs.append("PACKET_SHA256_MISMATCH:envelope packet_sha256 != "
                    "canonical digest of packet")
    bytes_claimed = envelope.get("packet_bytes_sha256")
    if bytes_claimed is not None:
        if packet_bytes is None:
            errs.append("PACKET_BYTES_NOT_SUPPLIED:packet_bytes_sha256 "
                        "claimed but packet file bytes not supplied")
        elif bytes_claimed != sha256_bytes(packet_bytes):
            errs.append("PACKET_BYTES_SHA256_MISMATCH:envelope "
                        "packet_bytes_sha256 != sha256 of packet bytes")
    elif packet_bytes is not None:
        errs.append("PACKET_BYTES_SHA256_MISSING:packet bytes supplied "
                    "but envelope carries no packet_bytes_sha256")
    return errs


def validate_envelope(packet: dict, envelope: dict,
                      packet_bytes: bytes | None = None) -> list[str]:
    """Strict envelope binding (F04-F06).

    context_id lives in the coordinator envelope (Freeze-Punkt 5), not in
    the packet. Stage/session are not free text: session_key must be one
    of the exact 57 frozen sessions and deck/stage/kind/slot/family/
    context/model/packet_kind must equal that session field-for-field.
    packet_sha256 (canonical packet digest) is mandatory and must match;
    packet_bytes_sha256, when present, must match the actual packet file
    bytes (which the caller must then supply). Item count must equal the
    session n_items for cards/tasks packets.
    """
    if not isinstance(envelope, dict):
        return ["ENVELOPE_NOT_OBJECT"]
    if not isinstance(packet, dict):
        return ["PACKET_NOT_OBJECT"]
    errs = [f"ENVELOPE_FIELD_NOT_ALLOWED:{k}"
            for k in sorted(set(envelope) - ENVELOPE_FIELDS)]
    session = _expected_session(envelope)
    if session is None:
        errs.append(f"ENVELOPE_SESSION_UNKNOWN:"
                    f"{envelope.get('session_key')!r} not in frozen "
                    f"57-session plan")
        if envelope.get("deck") not in DECKS:
            errs.append(f"envelope.deck ungueltig: {envelope.get('deck')!r}")
        if envelope.get("stage") not in ("preflight", "pilot"):
            errs.append(f"envelope.stage ungueltig: {envelope.get('stage')!r}")
        return errs + _packet_hash_errors(packet, envelope, packet_bytes)
    for field in ("deck", "stage", "kind", "slot", "family",
                  "context_id", "model_id", "packet_kind"):
        if envelope.get(field) != session[field]:
            errs.append(f"ENVELOPE_SESSION_MISMATCH:{field}="
                        f"{envelope.get(field)!r} != session "
                        f"{session['session_key']} {session[field]!r}")
    deck = session["deck"]
    if packet.get("deck") != deck:
        errs.append("packet.deck != envelope.deck")
    if packet.get("model_id") != MODEL_IDS[deck]:
        errs.append("packet.model_id != eingefrorene model_id")
    if session["kind"] != "ghol" and packet.get("packet_kind") != session["packet_kind"]:
        errs.append("packet.packet_kind != envelope.kind-Abbildung")
    items = packet.get("cards") if isinstance(packet.get("cards"), list) else \
        packet.get("tasks") if isinstance(packet.get("tasks"), list) else None
    if session["kind"] != "ghol":
        if items is None:
            errs.append("ENVELOPE_PACKET_ITEMS_MISSING:cards/tasks")
        elif len(items) != session["n_items"]:
            errs.append(f"ENVELOPE_ITEM_COUNT:{len(items)} != session "
                        f"n_items {session['n_items']} ({session['session_key']})")
    errs += _packet_hash_errors(packet, envelope, packet_bytes)
    return errs


# ------------------------------------------------------------ Rating rows --
def strict_rating_issues(packet: dict, rows: list[dict], envelope: dict,
                         packet_bytes: bytes | None = None) -> list[str]:
    """V2-Validator MIT Erwartungswerten + Own-Card-Claim-Bindung.

    Claim an fremde Karte wird abgelehnt; RATED braucht >=1 eigene
    Karten-Claim-Quelle. Envelope stage/session/packet-hash strict
    (F04-F06); externally registered oracle/source digests from the
    envelope (registry receipt, never copied from the packet) are
    enforced when present (F01).
    """
    errs = validate_envelope(packet, envelope, packet_bytes=packet_bytes)
    session = _expected_session(envelope)
    if session is None:
        return errs
    report = validate_answers(
        packet, rows, expected_model_id=MODEL_IDS[session["deck"]],
        expected_deck=session["deck"], expected_kind=session["packet_kind"],
        expected_oracle_digests=envelope.get("expected_oracle_digests"),
        expected_source_sha256=envelope.get("expected_source_sha256"))
    errs += [f"{i['code']}:{i['id']}:{i['field']}" for i in report["issues"]]
    by_id = {src["source_id"]: src for src in packet.get("sources", [])
             if isinstance(src, dict) and "source_id" in src}
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        oid = row.get("oracle_id")
        if row.get("primary_role") in REJECTED_ROLE_ALIASES or \
                row.get("secondary_role") in REJECTED_ROLE_ALIASES:
            errs.append(f"ROLE_ALIAS_REJECTED:{oid}:land_fixing!=land/fixing")
        if row.get("status") in REJECTED_HOLD_ALIASES:
            errs.append(f"HOLD_ALIAS_REJECTED:{oid}:HOLD_INPUT!=HOLD_FACTS")
        own_card_claims = 0
        for claim in row.get("claims") or []:
            ev = (claim or {}).get("evidence") or {}
            src = by_id.get(ev.get("source_id"))
            if src and src.get("kind") == "card":
                if src.get("oracle_id") != oid:
                    errs.append(f"FOREIGN_CARD_CLAIM:{oid}:"
                                f"source_oracle_id={src.get('oracle_id')}")
                else:
                    own_card_claims += 1
        if row.get("status") == "RATED" and own_card_claims == 0:
            errs.append(f"NO_OWN_CARD_CLAIM:{oid}")
    return errs


def validate_ghol_rows(rows: list[dict], expected_ids: list[str],
                       deck: str, expected_n: int | None = None) -> list[str]:
    """Strict G_hol validator (F08/F09).

    The expected ID set must be non-empty, duplicate-free, all UUIDs, and
    (when expected_n is given, e.g. 6 preflight / 24 pilot per session)
    exactly that size -- an empty packet with an empty expectation is
    never valid. reason/uncertainty must be real strings (None is not
    coerced via str(None)); reason always non-blank; uncertainty
    non-blank whenever holistic is null or confidence is not high.
    """
    errs = []
    if deck not in DECKS:
        errs.append(f"GHOL_DECK_INVALID:{deck!r}")
    if not isinstance(expected_ids, list) or not expected_ids:
        errs.append("GHOL_EXPECTED_EMPTY:expected ID set must be non-empty "
                    "(authorized positive quantity)")
        expected_ids = expected_ids if isinstance(expected_ids, list) else []
    if len(expected_ids) != len(set(expected_ids)):
        errs.append("GHOL_EXPECTED_DUPLICATES")
    for oid in expected_ids:
        if not isinstance(oid, str) or not _UUID_RE.fullmatch(oid):
            errs.append(f"GHOL_EXPECTED_ID_NOT_UUID:{oid!r}")
    if expected_n is not None and len(expected_ids) != expected_n:
        errs.append(f"GHOL_EXPECTED_N:{len(expected_ids)} != {expected_n}")
    if not isinstance(rows, list) or not rows:
        errs.append("GHOL_ROWS_EMPTY")
        rows = rows if isinstance(rows, list) else []
    want_fields = {"oracle_id", "holistic", "primary_role", "reason",
                   "confidence", "uncertainty"}
    seen = []
    for i, r in enumerate(rows):
        if not isinstance(r, dict) or set(r) != want_fields:
            errs.append(f"GHOL_FIELDS:zeile{i}")
            continue
        oid = r["oracle_id"]
        seen.append(oid)
        if not isinstance(oid, str) or not _UUID_RE.fullmatch(oid):
            errs.append(f"GHOL_ID_NOT_UUID:{oid!r}")
        h = r["holistic"]
        if h is not None and not (type(h) is int and 0 <= h <= 100 and h % 5 == 0):
            errs.append(f"GHOL_GRID:{oid}")
        if not isinstance(r["primary_role"], str) or \
                r["primary_role"] not in ROLES.get(deck, set()):
            errs.append(f"GHOL_ROLE:{oid}:{r['primary_role']!r}")
        if r["confidence"] not in ("high", "medium", "low"):
            errs.append(f"GHOL_CONFIDENCE:{oid}")
        if not isinstance(r["reason"], str) or not r["reason"].strip():
            errs.append(f"GHOL_REASON_MISSING:{oid}")
        if not isinstance(r["uncertainty"], str):
            errs.append(f"GHOL_UNCERTAINTY_NOT_TEXT:{oid}")
        elif (h is None or r["confidence"] in ("medium", "low")) and \
                not r["uncertainty"].strip():
            errs.append(f"GHOL_UNCERTAINTY_MISSING:{oid}")
        if h is None and isinstance(r["reason"], str) and not r["reason"].strip():
            errs.append(f"GHOL_NULL_WITHOUT_REASON:{oid}")
    if sorted(map(str, seen)) != sorted(map(str, expected_ids)) or \
            len(seen) != len(set(seen)):
        errs.append("GHOL_ID_SET_MISMATCH")
    return errs

# ------------------------------------------------------------------- Tasks --
TASK_DESIGN = {  # je Deck: (mechanik, paare, gerichtet, tie, open, edges)
    ("preflight", "tam"): (6, 8, 4, 2, 2, 0),
    ("preflight", "chulane"): (6, 8, 4, 2, 2, 0),
    ("pilot", "tam"): (12, 24, 12, 6, 6, 0),
    ("pilot", "chulane"): (12, 24, 12, 6, 6, 12),
}



_HEX64_RE = re.compile(r"^[a-f0-9]{64}$")
_TASK_FIELDS = {
    "mechanics": {"task_id", "question", "answer_spec", "expected"},
    "pairs": {"task_id", "question", "expected", "strict_dominance", "a_side"},
    "edges": {"task_id", "question", "answer_spec", "expected"},
}


def _check_answer_spec(spec, errs, tid):
    if not isinstance(spec, dict) or not spec:
        errs.append(f"TASK_SPEC_EMPTY:{tid}")
        return False
    ok = True
    for fname, fspec in spec.items():
        if not isinstance(fname, str) or not fname.strip() or \
                not isinstance(fspec, dict):
            errs.append(f"TASK_SPEC_BAD:{tid}:{fname!r}"); ok = False; continue
        t = fspec.get("type")
        if t not in ("bool", "int", "cost", "enum", "condition_codes"):
            errs.append(f"TASK_SPEC_TYPE:{tid}:{fname}:{t!r}"); ok = False
        elif t in ("enum", "condition_codes"):
            vals = fspec.get("values")
            if not isinstance(vals, list) or not vals or \
                    any(not isinstance(v, str) or not v.strip() for v in vals) or \
                    len(set(vals)) != len(vals):
                errs.append(f"TASK_SPEC_VALUES:{tid}:{fname}"); ok = False
        elif t == "int":
            lo, hi = fspec.get("min"), fspec.get("max")
            if (lo is not None and type(lo) is not int) or \
                    (hi is not None and type(hi) is not int) or \
                    (lo is not None and hi is not None and lo > hi):
                errs.append(f"TASK_SPEC_RANGE:{tid}:{fname}"); ok = False
        extra = set(fspec) - {"type", "values", "min", "max"}
        if extra:
            errs.append(f"TASK_SPEC_EXTRA:{tid}:{fname}:{sorted(extra)}")
            ok = False
    return ok


def _check_typed_expected(expected, spec, errs, tid):
    if not isinstance(expected, dict) or not expected:
        errs.append(f"TASK_EXPECTED_EMPTY:{tid}")
        return
    if isinstance(spec, dict) and set(expected) != set(spec):
        errs.append(f"MECH_SPEC_MISMATCH:{tid}")
        return
    iss = _Issues()
    _check_vector(expected, spec, iss, str(tid), "expected")
    for i in iss.items:
        errs.append(f"TASK_EXPECTED_TYPED:{tid}:{i.field}:{i.code}")


def validate_tasks_key(tasks: dict, expected_attestation_sha256=None,
                       attestation_bytes: bytes | None = None) -> list[str]:
    """Freeze-Punkt 8 + F10/F11: design, attestation, global disjointness.

    Attestation is bound externally: attestation_sha256 must be a real
    hex digest, must equal the caller-supplied
    ``expected_attestation_sha256`` (from the independent attestation
    receipt, never copied from this file), and -- when the attestation
    document bytes are supplied -- must hash to them. Without the
    external expectation this fails closed (TASKS_ATTESTATION_UNBOUND):
    an invented attestor string proves nothing. Task IDs and normalized
    questions are globally unique across decks/stages/kinds, so no task
    repeats between preflight and pilot (F11). Mechanics/edges expected
    answers are non-empty typed vectors matching a valid answer_spec;
    pair a_side values are exactly L/R, identical for A/B/C (F10).
    """
    errs = []
    if not isinstance(tasks, dict):
        return ["TASKS_NOT_OBJECT"]
    for k in sorted(set(tasks) - {"schema", "synthetic_example",
                                  "attested_by", "attestation_sha256",
                                  "decks"}):
        errs.append(f"TASKS_FIELD_NOT_ALLOWED:{k}")
    if tasks.get("schema") != "PILOT_V3_TASKS_KEY":
        errs.append(f"TASKS_SCHEMA:{tasks.get('schema')!r}")
    if tasks.get("synthetic_example") is not False:
        errs.append("TASKS_SYNTHETIC_EXAMPLE")
    attestor = tasks.get("attested_by")
    if not isinstance(attestor, str) or not attestor.strip() or \
            attestor.strip().casefold() in ("invented", "synthetic",
                                           "synthetic-attestor", "tbd",
                                           "placeholder", "unknown"):
        errs.append("TASKS_NOT_ATTESTED:attested_by missing/placeholder")
    att_hash = tasks.get("attestation_sha256")
    if not isinstance(att_hash, str) or not _HEX64_RE.fullmatch(att_hash) or \
            att_hash == "0" * 64:
        errs.append("TASKS_ATTESTATION_HASH_INVALID:not a real sha256 digest")
    if expected_attestation_sha256 is None:
        errs.append("TASKS_ATTESTATION_UNBOUND:caller must supply the "
                    "externally registered attestation sha256")
    elif att_hash != expected_attestation_sha256:
        errs.append("TASKS_ATTESTATION_HASH_MISMATCH:!= externally "
                    "registered attestation digest")
    if attestation_bytes is not None and \
            sha256_bytes(attestation_bytes) != att_hash:
        errs.append("TASKS_ATTESTATION_BYTES_MISMATCH:attestation document "
                    "bytes do not hash to attestation_sha256")
    decks = tasks.get("decks")
    if not isinstance(decks, dict) or set(decks) != set(DECKS):
        errs.append("TASKS_DECKS:exactly tam+chulane required")
        decks = decks if isinstance(decks, dict) else {}
    global_ids, global_questions = {}, {}
    for (stage, deck), (n_mech, n_pairs, n_dir, n_tie, n_open, n_edges) \
            in TASK_DESIGN.items():
        d = decks.get(deck) or {}
        if stage == "preflight" and isinstance(d, dict):
            want_keys = {f"{st}_{kind}" for st in ("preflight", "pilot")
                         for kind in ("mechanics", "pairs", "edges")}
            if set(d) != want_keys:
                errs.append(f"TASKS_DECK_KEYS:{deck}:{sorted(set(d) ^ want_keys)}")
        mech = d.get(f"{stage}_mechanics") or []
        pairs = d.get(f"{stage}_pairs") or []
        edges = d.get(f"{stage}_edges") or []
        if not all(isinstance(x, list) for x in (mech, pairs, edges)) or \
                (len(mech), len(pairs), len(edges)) != (n_mech, n_pairs, n_edges):
            errs.append(f"TASKS_COUNT:{stage}:{deck}:"
                        f"{len(mech) if isinstance(mech,list) else '?'}/"
                        f"{len(pairs) if isinstance(pairs,list) else '?'}/"
                        f"{len(edges) if isinstance(edges,list) else '?'}")
            continue
        exp = [q.get("expected") if isinstance(q, dict) else None for q in pairs]
        directed = [e for e in exp if e in ("L", "R")]
        if (len(directed), exp.count("TIE"), exp.count("OPEN")) != \
                (n_dir, n_tie, n_open):
            errs.append(f"PAIR_DESIGN:{stage}:{deck}")
        if stage == "pilot" and directed.count("L") != directed.count("R"):
            errs.append(f"PAIR_AB_BALANCE:{deck}:L/R nicht 6/6")
        for kind, group in (("mechanics", mech), ("pairs", pairs),
                            ("edges", edges)):
            for t in group:
                if not isinstance(t, dict) or set(t) != _TASK_FIELDS[kind]:
                    errs.append(f"TASK_FIELDS:{stage}:{deck}:{kind}:"
                                f"{t.get('task_id') if isinstance(t,dict) else t!r}")
                    continue
                tid = t.get("task_id")
                if not isinstance(tid, str) or not tid.strip():
                    errs.append(f"TASK_ID_INVALID:{stage}:{deck}:{kind}")
                    continue
                if tid in global_ids:
                    errs.append(f"TASK_ID_DUPLICATE_GLOBAL:{tid}:"
                                f"{global_ids[tid]} vs {stage}:{deck}:{kind} "
                                f"(no task repeats preflight/pilot)")
                global_ids.setdefault(tid, f"{stage}:{deck}:{kind}")
                q = t.get("question")
                if not isinstance(q, str) or not q.strip() or "<" in q or \
                        "synthetic" in q.casefold():
                    errs.append(f"TASK_PLACEHOLDER:{tid}")
                else:
                    norm_q = " ".join(q.casefold().split())
                    if norm_q in global_questions:
                        errs.append(f"TASK_QUESTION_DUPLICATE_GLOBAL:{tid}:"
                                    f"same question as "
                                    f"{global_questions[norm_q]}")
                    global_questions.setdefault(norm_q, tid)
                if kind == "mechanics":
                    if _check_answer_spec(t.get("answer_spec"), errs, tid):
                        _check_typed_expected(t.get("expected"),
                                              t.get("answer_spec"), errs, tid)
                elif kind == "edges":
                    if _check_answer_spec(t.get("answer_spec"), errs, tid):
                        exp_e = t.get("expected")
                        if not isinstance(exp_e, dict) or \
                                set(exp_e) != {"6", "8"}:
                            errs.append(f"EDGE_EXPECTED_CONTEXTS:{tid}:"
                                        f"exactly 6 and 8 required")
                        else:
                            for ctx in ("6", "8"):
                                _check_typed_expected(
                                    exp_e[ctx], t.get("answer_spec"),
                                    errs, f"{tid}@{ctx}")
                else:  # pairs
                    if t.get("expected") not in ("L", "R", "TIE", "OPEN"):
                        errs.append(f"PAIR_EXPECTED_INVALID:{tid}:"
                                    f"{t.get('expected')!r}")
                    if type(t.get("strict_dominance")) is not bool:
                        errs.append(f"PAIR_DOMINANCE_NOT_BOOL:{tid}")
                    elif t.get("expected") in ("L", "R") and \
                            not t["strict_dominance"]:
                        errs.append(f"DIRECTED_WITHOUT_DOMINANCE:{tid}")
                    elif t.get("expected") in ("TIE", "OPEN") and \
                            t["strict_dominance"]:
                        errs.append(f"NONDIRECTED_WITH_DOMINANCE:{tid}")
                    sides = t.get("a_side")
                    if not isinstance(sides, dict) or set(sides) != {"A", "B", "C"} or \
                            any(v not in ("L", "R") for v in sides.values()) or \
                            len(set(sides.values())) != 1:
                        errs.append(f"A_SIDE_INVALID:{tid}:a_side must map "
                                    f"A/B/C identically to L or R")
    return errs

# ---------------------------------------------------------------- Registry --

REGISTRY_FIELDS = {"deck", "oracle_id", "stratum", "eligible",
                   "wave_exposed", "exclusion_reason"}


def registry_recount(candidates: list[dict],
                     expected_ids_by_deck: dict | None = None) -> dict:
    """Freeze-Punkt 10 + F12: strict registry recount, no selection.

    Row allowlist exactly {deck, oracle_id, stratum, eligible,
    wave_exposed, exclusion_reason}: any extra field (previous_score,
    score, price, ...) is an error. oracle_id must be a UUID, eligible/
    wave_exposed real bools (the string "false" is not False), deck/
    stratum enums, exclusion consistency (eligible <=> no reason),
    duplicate oracle_id within a deck is an error. Only valid rows
    count toward pools; any error makes stratum_minimum_15_met False.

    Completeness is not self-proving: without ``expected_ids_by_deck``
    (the externally registered ledger ID sets per deck) the result is
    REGISTRY_LEDGER_UNBOUND and the minimum is reported unmet. With it,
    the ID set per deck must match the ledger exactly.
    """
    errs = []
    if not isinstance(candidates, list) or not candidates:
        errs.append("REGISTRY_EMPTY")
        candidates = candidates if isinstance(candidates, list) else []
    valid = []
    seen_by_deck = {deck: {} for deck in DECKS}
    for idx, c in enumerate(candidates):
        if not isinstance(c, dict):
            errs.append(f"REGISTRY_ROW_NOT_OBJECT:{idx}")
            continue
        oid = c.get("oracle_id")
        ident = oid if isinstance(oid, str) else f"row{idx}"
        row_ok = True
        if set(c) != REGISTRY_FIELDS:
            errs.append(f"REGISTRY_FIELDS:{ident}:"
                        f"extra={sorted(set(c)-REGISTRY_FIELDS)} "
                        f"missing={sorted(REGISTRY_FIELDS-set(c))} "
                        f"(score/price/usage fields are forbidden)")
            row_ok = False
        if c.get("deck") not in DECKS:
            errs.append(f"REGISTRY_BAD_DECK:{ident}:{c.get('deck')!r}")
            row_ok = False
        if c.get("stratum") not in STRATA:
            errs.append(f"REGISTRY_BAD_STRATUM:{ident}:{c.get('stratum')!r}")
            row_ok = False
        if not isinstance(oid, str) or not _UUID_RE.fullmatch(oid):
            errs.append(f"REGISTRY_ID_NOT_UUID:{ident!r}")
            row_ok = False
        for flag in ("eligible", "wave_exposed"):
            if type(c.get(flag)) is not bool:
                errs.append(f"REGISTRY_FLAG_NOT_BOOL:{ident}:{flag}="
                            f"{c.get(flag)!r}")
                row_ok = False
        reason = c.get("exclusion_reason")
        if reason is not None and (not isinstance(reason, str)
                                   or not reason.strip()):
            errs.append(f"REGISTRY_EXCLUSION_REASON_INVALID:{ident}")
            row_ok = False
        if type(c.get("eligible")) is bool:
            if c["eligible"] and reason is not None:
                errs.append(f"REGISTRY_ELIGIBLE_WITH_REASON:{ident}")
                row_ok = False
            if not c["eligible"] and reason is None:
                errs.append(f"REGISTRY_INELIGIBLE_WITHOUT_REASON:{ident}")
                row_ok = False
        if c.get("deck") in DECKS and isinstance(oid, str):
            if oid in seen_by_deck[c["deck"]]:
                errs.append(f"REGISTRY_DUPLICATE_ID:{c['deck']}:{oid}")
                row_ok = False
            seen_by_deck[c["deck"]].setdefault(oid, idx)
        if row_ok:
            valid.append(c)
    if expected_ids_by_deck is None:
        errs.append("REGISTRY_LEDGER_UNBOUND:caller must supply the "
                    "externally registered ledger ID sets per deck; a "
                    "recount alone does not prove completeness")
        ledger_bound = False
    elif not isinstance(expected_ids_by_deck, dict) or \
            set(expected_ids_by_deck) != set(DECKS):
        errs.append("REGISTRY_LEDGER_INVALID:expected_ids_by_deck must "
                    "cover exactly tam+chulane")
        ledger_bound = False
    else:
        ledger_bound = True
        for deck in DECKS:
            want = expected_ids_by_deck[deck]
            want_set = set(want) if isinstance(want, (list, set)) else set()
            if not want_set or len(want_set) != len(list(want)):
                errs.append(f"REGISTRY_LEDGER_INVALID:{deck}:empty/duplicate "
                            f"expected IDs")
                ledger_bound = False
                continue
            got_set = set(seen_by_deck[deck])
            if got_set != want_set:
                errs.append(f"REGISTRY_LEDGER_MISMATCH:{deck}:"
                            f"missing={len(want_set-got_set)} "
                            f"extra={len(got_set-want_set)}")
                ledger_bound = False
    out = {"errors": errs, "decks": {}, "ledger_bound": ledger_bound}
    ids_by_deck = {}
    for deck in DECKS:
        rows = [c for c in valid if c["deck"] == deck]
        ids = [c["oracle_id"] for c in rows]
        ids_by_deck[deck] = set(ids)
        eligible = [c for c in rows if c["eligible"]]
        pool = {st: sum(1 for c in eligible if c["stratum"] == st)
                for st in STRATA}
        out["decks"][deck] = {
            "candidates": len([c for c in candidates
                               if isinstance(c, dict) and c.get("deck") == deck]),
            "valid_rows": len(rows),
            "unique_ids": len(set(ids)),
            "eligible_pool_by_stratum": pool,
            "eligible_total": len(eligible),
            "wave_exposed_eligible": sum(1 for c in eligible
                                         if c["wave_exposed"]),
            "excluded_by_reason": dict(collections.Counter(
                c["exclusion_reason"] for c in rows if c["exclusion_reason"])),
            "stratum_minimum_15_met": bool(
                ledger_bound and not errs
                and all(v >= 15 for v in pool.values())),
        }
    out["cross_deck_id_overlap"] = len(ids_by_deck["tam"]
                                       & ids_by_deck["chulane"])
    return out

# -------------------------------------------------------------- Draw guard --
# DRAW_BLOCKERS kommt aus draw_guard.py:
#   owner_pilot_fresh_acceptance, tasks_attested, registry_recount_hashed,
#   anchor_criteria_hashed, external_audit_phase_a_pass,
#   freeze_manifest_sha_recorded_externally
# Ein Blocker wird nur durch einen gehashten Nachweis geloescht, der an
# die SHA-256 des aktuellen Freeze-Manifests gebunden ist (Datei-Pfad,
# SHA-256 der Dateibytes, Aussteller, Zeitstempel, Verdikt-Allowlist,
# Frische).  Wahrheitswerte loeschen nichts mehr.


def draw_guard(state_or_manifest_path, freeze_manifest_path=None,
               now=None, max_age_days=30) -> list[str]:
    """Gibt offene Blocker/Fehler zurueck; leer = alle Nachweise
    verifiziert.  Ein dict mit Wahrheitswerten (alter Guard) ist ein
    harter Stopp.  Diese Pipeline zieht selbst nie."""
    return _evidence_draw_guard(state_or_manifest_path,
                                freeze_manifest_path,
                                now=now, max_age_days=max_age_days)


def retest_earliest(main_end_both_decks: datetime,
                    ghol_end: datetime) -> datetime:
    return max(main_end_both_decks, ghol_end) + timedelta(hours=24)


def family_count(claims: list[tuple[str, str]]) -> int:
    """(family, model_name) -> Anzahl kanonischer Familien; Alias zaehlt nie
    doppelt, unbekannt zaehlt nie."""
    return len({f for f in (normalize_family(fam, name)
                            for fam, name in claims) if f})


# ------------------------------------------------------------- Self-Test ----
def _synthetic_packet(deck="tam", n=12):
    guide = "Synthetic guide: rate K1 K2 K4 K3."
    oracle = "Whenever you cast a creature spell, draw a card."
    ids = [str(uuid.UUID(int=700000 + i)) for i in range(n)]

    def src(sid, kind, oid, fact, fields, face="front"):
        s = {"source_id": sid, "kind": kind, "oracle_id": oid,
             "fact_id": fact, "authority": "synthetic",
             "faces": [{"face_id": face, "fields": fields}]}
        s["source_sha256"] = digest_obj(s)
        return s

    sources = [src(f"{deck}-commander", "commander", str(uuid.UUID(int=999)),
                   None, {"oracle_text": oracle, "name": "Synthetic Cmdr"}),
               src(f"{deck}-guide", "guide", None, None, {"text": guide},
                   face="main")]
    cards = []
    for i, oid in enumerate(ids):
        facts = {"oracle_id": oid, "name": f"Synthetic {i}",
                 "oracle_text": oracle}
        cards.append({"oracle_id": oid, "oracle_digest": digest_obj(facts),
                      "facts": facts})
        sources.append(src(f"{deck}-card-{i}", "card", oid, None,
                           {"oracle_text": oracle, "name": f"Synthetic {i}"}))
    packet = {"schema": "COMMANDER_BLIND_PACKET_V2",
              "packet_id": f"{deck}-synthetic-cards", "deck": deck,
              "model_id": MODEL_IDS[deck], "packet_kind": "pilot",
              "oracle_source_date": "2026-12-12T00:00:00Z", "guide": guide,
              "guide_sha256": sha256_bytes(guide.encode()),
              "sources": sources, "cards": cards}
    rows = []
    for i, c in enumerate(cards):
        rows.append({
            "model_id": MODEL_IDS[deck], "oracle_id": c["oracle_id"],
            "oracle_digest": c["oracle_digest"], "status": "RATED",
            "primary_role": "advantage", "secondary_role": None,
            "reason": "Synthetic row.",
            "notes": {k: f"{k} note" for k in ("K1", "K2", "K3", "K4")},
            "claims": [{"claim_id": "c1", "text": "Draw on cast.",
                        "evidence": {"source_id": f"{deck}-card-{i}",
                                     "face_id": "front",
                                     "field": "oracle_text",
                                     "span": "Whenever you cast a creature spell"}}],
            "confidence": "high", "uncertainty": "",
            "components": {"K1": 50, "K2": 50, "K3": 0, "K4": 50},
            "holistic": 50, "risk": None, "table_sensitivity": None})
    envelope = {"deck": deck, "kind": "cards", "stage": "preflight",
                "slot": "A", "family": "Anthropic",
                "session_key": f"{deck}-preflight-cards-A",
                "context_id": CONTEXT_IDS[deck], "model_id": MODEL_IDS[deck],
                "packet_kind": "pilot",
                "packet_sha256": digest_obj(packet)}
    return packet, rows, envelope


def _synthetic_tasks():
    tasks = {"schema": "PILOT_V3_TASKS_KEY", "synthetic_example": False,
             "attested_by": "external-attestor",
             "attestation_sha256": sha256_bytes(
                 b"attestation document (test fixture)"), "decks": {}}
    for deck in DECKS:
        d = {}
        for stage in ("preflight", "pilot"):
            n_mech, n_pairs, n_dir, n_tie, n_open, n_edges = \
                TASK_DESIGN[(stage, deck)]
            d[f"{stage}_mechanics"] = [
                {"task_id": f"{deck}-{stage}-M{i}",
                 "question": f"Mechanic question {deck} {stage} {i} with all facts stated.",
                 "answer_spec": {"ok": {"type": "bool"}},
                 "expected": {"ok": True}} for i in range(n_mech)]
            expected = (["L"] * (n_dir // 2) + ["R"] * (n_dir - n_dir // 2)
                        + ["TIE"] * n_tie + ["OPEN"] * n_open)
            d[f"{stage}_pairs"] = [
                {"task_id": f"{deck}-{stage}-P{i}",
                 "question": f"Pair comparison {deck} {stage} {i} with card facts A and B.",
                 "expected": e, "strict_dominance": e in ("L", "R"),
                 "a_side": {"A": "L", "B": "L", "C": "L"}}
                for i, e in enumerate(expected)]
            d[f"{stage}_edges"] = [
                {"task_id": f"{deck}-{stage}-E{i}",
                 "question": f"Edge question {deck} {stage} {i} for six and eight players.",
                 "answer_spec": {"draws": {"type": "int"}},
                 "expected": {"6": {"draws": 1}, "8": {"draws": 2}}}
                for i in range(n_edges)]
        tasks["decks"][deck] = d
    return tasks


def self_test() -> dict:
    checks = {}
    plan = session_plan()
    checks["session_plan_57"] = verify_session_plan(plan)

    packet, rows, envelope = _synthetic_packet()
    assert strict_rating_issues(packet, rows, envelope) == []
    checks["synthetic_rating_ok"] = True

    # Negativ: Claim an fremde Karte (Restluecke 1)
    bad = copy.deepcopy(rows)
    bad[0]["claims"][0]["evidence"]["source_id"] = "tam-card-1"
    assert any(e.startswith("FOREIGN_CARD_CLAIM")
               for e in strict_rating_issues(packet, bad, envelope))
    checks["foreign_card_claim_rejected"] = True

    # Negativ: falsche model_id im Paket trotz konsistenter Zeilen (Luecke 2)
    bad_packet = copy.deepcopy(packet)
    bad_packet["model_id"] = "WRONG-MODEL"
    assert strict_rating_issues(bad_packet, rows, envelope)
    checks["wrong_model_rejected"] = True

    # Negativ: Aliasse land_fixing / HOLD_INPUT, keine stille Konversion
    bad = copy.deepcopy(rows)
    bad[0]["primary_role"] = "land_fixing"
    assert any("ROLE_ALIAS" in e
               for e in strict_rating_issues(packet, bad, envelope))
    bad = copy.deepcopy(rows)
    bad[0]["status"] = "HOLD_INPUT"
    assert any("HOLD_ALIAS" in e
               for e in strict_rating_issues(packet, bad, envelope))
    checks["enum_aliases_rejected"] = True

    # Negativ: leerer Lauf darf nie ok sein
    assert strict_rating_issues(packet, [], envelope)
    checks["zero_rows_rejected"] = True

    # G_hol strikt
    ids = [c["oracle_id"] for c in packet["cards"][:6]]
    ghol = [{"oracle_id": i, "holistic": 50, "primary_role": "advantage",
             "reason": "Synthetic.", "confidence": "high", "uncertainty": ""}
            for i in ids]
    assert validate_ghol_rows(ghol, ids, "tam") == []
    assert validate_ghol_rows(ghol[:-1], ids, "tam")  # fehlende Zeile
    dup = ghol + [dict(ghol[0])]
    assert validate_ghol_rows(dup, ids, "tam")        # Duplikat
    bad_role = copy.deepcopy(ghol)
    bad_role[0]["primary_role"] = "land_fixing"
    assert validate_ghol_rows(bad_role, ids, "tam")
    checks["ghol_strict"] = True

    # Tasks: gueltiges Design ok, synthetische Vorlage/Platzhalter Stopp
    _att = sha256_bytes(b"attestation document (test fixture)")
    assert validate_tasks_key(_synthetic_tasks(),
                              expected_attestation_sha256=_att) == []
    assert validate_tasks_key(_synthetic_tasks())  # unbound = fail closed
    tmpl = _synthetic_tasks()
    tmpl["synthetic_example"] = True
    assert "TASKS_SYNTHETIC_EXAMPLE" in validate_tasks_key(tmpl)
    tmpl = _synthetic_tasks()
    tmpl["decks"]["tam"]["pilot_pairs"][0]["question"] = "<platzhalter>"
    assert any("PLACEHOLDER" in e for e in validate_tasks_key(tmpl))
    checks["tasks_validator"] = True

    # Registry-Recount synthetisch inkl. Overlap + Score-Verbot
    cand = []
    for deck in DECKS:
        for s in STRATA:
            for i in range(20):
                cand.append({"deck": deck,
                             "oracle_id": str(uuid.UUID(
                                 int=100000 + (0 if deck == "tam" else 10000)
                                 + STRATA.index(s) * 100 + i)),
                             "stratum": s, "eligible": True,
                             "wave_exposed": i < 19,
                             "exclusion_reason": None})
        cand.append({"deck": deck, "oracle_id": str(uuid.UUID(int=424242)),
                     "stratum": "other",
                     "eligible": False, "wave_exposed": True,
                     "exclusion_reason": "v1_pilot"})
    _ledger = {deck: [c["oracle_id"] for c in cand if c["deck"] == deck]
               for deck in DECKS}
    rec = registry_recount(cand, expected_ids_by_deck=_ledger)
    assert registry_recount(cand)["errors"]  # unbound ledger = fail closed
    assert rec["errors"] == [] and rec["cross_deck_id_overlap"] == 1
    assert rec["decks"]["tam"]["eligible_total"] == 80
    assert rec["decks"]["tam"]["stratum_minimum_15_met"]
    assert registry_recount([dict(cand[0], score=50)])["errors"]
    checks["registry_recount"] = True

    # Familien: Alias != zweite Familie, drei echte Familien = 3
    assert family_count([("Anthropic", "Claude X"), ("Claude", "Claude Y")]) == 1
    assert family_count([("Anthropic", "Claude"), ("OpenAI", "GPT"),
                         ("Google", "Gemini")]) == 3
    assert family_count([("unknown", "Mystery")]) == 0
    checks["family_alias"] = True

    # Retest >= 24h nach max(Hauptlauf beider Decks, G_hol)
    main_end = datetime(2026, 12, 12, 10, tzinfo=timezone.utc)
    assert retest_earliest(main_end, main_end + timedelta(hours=3)) == \
        main_end + timedelta(hours=27)
    checks["retest_24h"] = True

    # Draw-Guard: Wahrheitswerte loeschen nichts mehr (harter Stopp),
    # ohne Nachweise bleiben alle Blocker offen.
    for boolean_state in ({}, {b: True for b in DRAW_BLOCKERS}):
        refused = draw_guard(boolean_state)
        assert refused and any("BOOLEAN_STATE_REJECTED" in e
                               for e in refused), refused
        assert all(any(b in e for e in refused) for b in DRAW_BLOCKERS)
    assert draw_guard(None)
    assert draw_guard("evidence-manifest.json")  # ohne Freeze-Manifest
    checks["draw_guard_refuses_booleans"] = True
    checks["validator_dir"] = str(TECH_DIR)
    checks["status"] = "NOT_DRAWN"
    return checks


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--session-plan", action="store_true",
                    help="57 Sitzungen als JSON ausgeben (keine Karten)")
    ap.add_argument("--draw-guard", metavar="EVIDENCE_MANIFEST_JSON",
                    help="Nachweise gegen Freeze-Manifest verifizieren; "
                         "zieht nie. Wahrheitswert-State = harter Stopp")
    ap.add_argument("--freeze-manifest", metavar="FREEZE_MANIFEST_JSON",
                    help="Freeze-Manifest, an dessen SHA-256 alle "
                         "Nachweise gebunden sein muessen")
    ap.add_argument("--max-age-days", type=int, default=30,
                    help="maximales Alter der Nachweise (Default 30)")
    args = ap.parse_args(argv)
    if args.self_test:
        print(json.dumps(self_test(), indent=2, ensure_ascii=False))
        print("SELF-TEST OK (synthetisch, NOT_DRAWN, kein Seed gelesen)")
        return 0
    if args.session_plan:
        plan = session_plan()
        print(json.dumps({"verification": verify_session_plan(plan),
                          "sessions": plan}, indent=2, ensure_ascii=False))
        return 0
    if args.draw_guard:
        # Eine State-Datei mit Wahrheitswerten wird als solche erkannt
        # und hart abgelehnt, statt still als Manifest gelesen zu werden.
        raw = pathlib.Path(args.draw_guard).read_bytes() \
            if pathlib.Path(args.draw_guard).is_file() else b""
        try:
            parsed = json.loads(raw.decode("utf-8")) if raw else None
        except (ValueError, UnicodeDecodeError):
            parsed = None
        if isinstance(parsed, dict) and "evidence" not in parsed:
            blockers = draw_guard(parsed)
        else:
            blockers = draw_guard(args.draw_guard, args.freeze_manifest,
                                  max_age_days=args.max_age_days)
        print(json.dumps({"draw_allowed": not blockers,
                          "open_blockers": blockers,
                          "note": "evidence verified only; "
                                  "this pipeline never draws"}, indent=2))
        return 0 if not blockers else 2
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
