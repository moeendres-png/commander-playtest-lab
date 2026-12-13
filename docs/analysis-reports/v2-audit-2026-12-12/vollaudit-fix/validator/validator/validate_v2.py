#!/usr/bin/env python3
"""V2 schema + reference validator for rating and task answers.

Layers are reported separately and never merged into one verdict:
- SCHEMA:    exact field allowlists, strict types (no coercion), grids, enums.
- REFERENCE: source_id/face_id/field/fact_id existence and literal-span binding
             against the packet's frozen source registry; coverage of IDs.
- SEMANTIC:  never decided here. ``semantic_state`` is always ``NOT_RUN``;
             a structurally clean row is not a correct row.

Binding is mandatory and fail-closed (Lane A, 2026-12-12, closing R1/R2 of
``v2-gesamtbestand-audit-2026-12-12/strict-pipeline.md``):

- Every public entry point requires the caller's frozen expectation
  ``expected_model_id`` + ``expected_deck`` + ``expected_kind``. There is no
  default and no unbound mode: a missing/invalid expectation is a REFERENCE
  issue, and the CLI flags are required. The expectation must come from the
  frozen contract/run plan, never copied from the packet under test (that
  would make the binding circular).
- In a rating row, every claim bound to a ``kind="card"`` source must cite
  the rated card itself (``source.oracle_id == row.oracle_id``); a claim
  citing any other card is ``CLAIM_CARD_MISMATCH``. A RATED row additionally
  needs at least one such own-card claim. Commander/guide/rule-fact claims
  remain allowed as additional evidence, never as a substitute.

All issues are collected with row/task IDs; validation does not stop at the
first error. HOLD/EXCLUDED rows must not carry any score-bearing field.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
from decimal import Decimal, ROUND_HALF_UP

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v2core import (HEX64, UUID, Issues, check_answer_vector, check_exact_keys,
                    digest_obj, is_grid, is_int, is_str, is_text,
                    parse_json_strict, parse_jsonl_strict, sha256_bytes)

PACKET_SCHEMA = "COMMANDER_BLIND_PACKET_V2"
DECKS = ("tam", "chulane")
PACKET_KINDS = ("pilot", "retest", "pairs", "mechanics", "edges")
ROLES = {
    "tam": {"land/fixing", "ramp", "walker_value", "loyalty_engine",
            "activation_support", "advantage", "interaction",
            "protection_recovery", "finisher", "other"},
    "chulane": {"land/fixing", "ramp", "advantage", "landfall",
                "creature_replay", "protection_recovery", "interaction",
                "finisher", "other"},
}
WEIGHTS = {  # K1, K2, K4, K3 — unchanged from V1, frozen in the contract
    "tam": (Decimal("0.50"), Decimal("0.25"), Decimal("0.25"), Decimal("0.25")),
    "chulane": (Decimal("0.45"), Decimal("0.25"), Decimal("0.30"), Decimal("0.375")),
}
COMPONENTS = ("K1", "K2", "K3", "K4")
RATING_STATUSES = ("RATED", "HOLD_RULES", "HOLD_FACTS", "EXCLUDED")
PAIR_CHOICES = ("A", "B", "TIE", "CONTEXT", "UNKNOWN")
MIN_SPAN = 8  # a tiny substring is not evidence for an unrelated claim

RATING_ROW_FIELDS = {"model_id", "oracle_id", "oracle_digest", "status",
                     "primary_role", "secondary_role", "reason", "notes",
                     "claims", "confidence", "uncertainty", "components",
                     "holistic", "risk", "table_sensitivity"}
SCORE_FIELDS = ("components", "holistic", "notes", "primary_role",
                "secondary_role", "risk", "table_sensitivity")
# Issue codes that mean the packet/row is not bound to the caller's frozen
# expectation. Any of these makes ``binding_ok`` false in the report.
BINDING_CODES = frozenset({
    "EXPECTED_MODEL_ID_INVALID", "EXPECTED_DECK_INVALID",
    "EXPECTED_KIND_INVALID", "MODEL_VERSION", "DECK_MISMATCH",
    "PACKET_KIND_MISMATCH",
})

# --- Blind-input allowlist (Vollaudit F01-F03, 2026-12-12) ------------------
# Card facts in a blind packet may carry objective card data only. Anything
# else -- above all a previous score/rating, price, usage/inclusion,
# simulation outcome or owner -- is a hard schema error, recursively, at any
# nesting level of the packet. Unknown facts keys are rejected too
# (allowlist, not denylist), so a renamed leak field cannot slip through.
FACT_STRING_FIELDS = ("name", "oracle_text", "mana_cost", "type_line",
                      "power", "toughness", "loyalty", "defense", "layout")
FACT_LIST_FIELDS = ("colors", "color_identity", "keywords", "produced_mana")
FACTS_FIELDS = frozenset(
    {"oracle_id", "mana_value", "legalities", "faces",
     "hand_modifier", "life_modifier"}
    | set(FACT_STRING_FIELDS) | set(FACT_LIST_FIELDS))
FACE_FACT_FIELDS = frozenset(
    {"face_id", "colors"} | set(FACT_STRING_FIELDS) - {"layout"})
# Source face fields are derived from facts, never free text: exactly the
# string facts of the (single or per-face) card, in this key set.
SOURCE_FIELD_KEYS = ("name", "oracle_text", "mana_cost", "type_line",
                     "power", "toughness", "loyalty", "defense")
FORBIDDEN_BLIND_KEYS = frozenset({
    "score", "scores", "previousscore", "priorscore", "oldscore",
    "holistic", "ghol", "band", "tier", "rating", "ratings", "rated",
    "price", "prices", "usd", "eur", "tix", "usage", "inclusion",
    "inclusionrate", "edhrecrank", "edhrec", "simulation", "simulated", "owner",
    "wave", "waveexposed", "previous", "prior", "components",
    "k1", "k2", "k3", "k4", "confidence", "verdict", "strength",
    "strengthindex", "rank", "ranking", "popularity", "synergy",
    "deckcount", "numdecks", "playrate", "winrate",
})


def _norm_key(key):
    return "".join(c for c in str(key).casefold() if c.isalnum())


def scan_forbidden_blind_keys(obj, issues, ident, path=""):
    """Recursively reject score/price/usage/... keys in blind input (F03)."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else str(k)
            if _norm_key(k) in FORBIDDEN_BLIND_KEYS:
                issues.add("FORBIDDEN_BLIND_FIELD", "SCHEMA", ident, p,
                           f"blind packet must not carry {k!r} "
                           "(previous score/price/usage/simulation/owner)")
            scan_forbidden_blind_keys(v, issues, ident, p)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            scan_forbidden_blind_keys(v, issues, ident, f"{path}[{i}]")


def raw_score(deck, components):
    w = WEIGHTS[deck]
    val = sum(wi * Decimal(components[k])
              for wi, k in zip(w, ("K1", "K2", "K4", "K3")))
    return min(Decimal(100), max(Decimal(0), val))


def round5(x):
    return int((Decimal(x) / Decimal(5)).quantize(Decimal(1),
                                                    rounding=ROUND_HALF_UP)) * 5


def band(h):
    return next(b for lo, b in [(90, "S"), (75, "A"), (60, "B"),
                                 (45, "C"), (25, "D"), (0, "F")] if h >= lo)


def _check_fact_value(key, value, issues, ident, field):
    if key in FACT_STRING_FIELDS or key in ("hand_modifier", "life_modifier"):
        if not is_str(value) or (key == "name" and not value.strip()):
            issues.add("BAD_FACTS", "SCHEMA", ident, field,
                       f"facts.{key} must be text"
                       + (" (non-blank)" if key == "name" else ""))
    elif key in FACT_LIST_FIELDS:
        if not isinstance(value, list) or any(not is_str(v) for v in value):
            issues.add("BAD_FACTS", "SCHEMA", ident, field,
                       f"facts.{key} must be a list of strings")
    elif key == "mana_value":
        if type(value) not in (int, float) or value != value or \
                value in (float("inf"), float("-inf")) or value < 0:
            issues.add("BAD_FACTS", "SCHEMA", ident, field,
                       "facts.mana_value must be a finite number >= 0")
    elif key == "legalities":
        if not isinstance(value, dict) or any(
                not is_str(k) or v not in ("legal", "not_legal",
                                           "restricted", "banned")
                for k, v in value.items()):
            issues.add("BAD_FACTS", "SCHEMA", ident, field,
                       "facts.legalities must map format -> "
                       "legal|not_legal|restricted|banned")


def check_card_facts(card, issues):
    """Facts allowlist + outer==inner oracle_id (F02/F03). Returns facts."""
    oid = card.get("oracle_id")
    ident = oid if is_str(oid) else "<card>"
    facts = card.get("facts")
    if not isinstance(facts, dict) or not facts:
        issues.add("BAD_FACTS", "SCHEMA", ident, "cards.facts",
                   "card facts must be a non-empty object")
        return None
    for k in sorted(set(facts) - FACTS_FIELDS):
        issues.add("FACTS_FIELD_NOT_ALLOWED", "SCHEMA", ident,
                   f"cards.facts.{k}",
                   "facts key not in blind allowlist (objective card "
                   "data only; no score/price/usage/simulation/owner)")
    if facts.get("oracle_id") != oid:
        issues.add("FACTS_ORACLE_ID_MISMATCH", "REFERENCE", ident,
                   "cards.facts.oracle_id",
                   f"inner facts oracle_id {facts.get('oracle_id')!r} != "
                   f"outer card oracle_id {oid!r}")
    if "name" not in facts:
        issues.add("BAD_FACTS", "SCHEMA", ident, "cards.facts.name",
                   "facts.name required")
    faces = facts.get("faces")
    if faces is None and "oracle_text" not in facts:
        issues.add("BAD_FACTS", "SCHEMA", ident, "cards.facts.oracle_text",
                   "facts.oracle_text required (or facts.faces)")
    for k, v in facts.items():
        if k in FACTS_FIELDS and k not in ("oracle_id", "faces"):
            _check_fact_value(k, v, issues, ident, f"cards.facts.{k}")
    if faces is not None:
        if not isinstance(faces, list) or not faces:
            issues.add("BAD_FACTS", "SCHEMA", ident, "cards.facts.faces",
                       "facts.faces must be a non-empty list")
        else:
            seen = set()
            for i, face in enumerate(faces):
                fid = face.get("face_id") if isinstance(face, dict) else None
                if not isinstance(face, dict) or \
                        set(face) - FACE_FACT_FIELDS or \
                        not is_text(fid, 200) or fid in seen or \
                        "name" not in face or "oracle_text" not in face:
                    issues.add("BAD_FACTS", "SCHEMA", ident,
                               f"cards.facts.faces[{i}]",
                               "face needs unique face_id, name, "
                               "oracle_text and allowlisted keys only")
                    continue
                seen.add(fid)
                for k, v in face.items():
                    if k != "face_id":
                        _check_fact_value(k, v, issues, ident,
                                          f"cards.facts.faces[{i}].{k}")
    return facts


def derived_source_faces(facts):
    """The only legitimate card-source faces for these facts (F01):
    exact face_id + exact string-field equality, nothing invented."""
    if not isinstance(facts, dict):
        return None
    faces = facts.get("faces")
    if isinstance(faces, list) and faces and \
            all(isinstance(fc, dict) and is_str(fc.get("face_id"))
                for fc in faces):
        return [{"face_id": fc["face_id"],
                 "fields": {k: fc[k] for k in SOURCE_FIELD_KEYS if k in fc}}
                for fc in faces]
    return [{"face_id": "front",
             "fields": {k: facts[k] for k in SOURCE_FIELD_KEYS
                        if k in facts}}]


# ---------------------------------------------------------------- sources --
def source_index(packet, issues):
    """Validate the packet source registry; return (by_id, by_fact_id)."""
    by_id, by_fact = {}, {}
    seen_card_oracles = set()
    sources = packet.get("sources")
    if not isinstance(sources, list) or not sources:
        issues.add("BAD_SOURCES", "SCHEMA", packet.get("packet_id", "?"),
                   "sources", "packet must carry a non-empty source registry")
        return by_id, by_fact
    for src in sources:
        sid = src.get("source_id") if isinstance(src, dict) else None
        ident = sid or "<source>"
        if not check_exact_keys(src, {"source_id", "kind", "oracle_id",
                                      "fact_id", "authority", "faces",
                                      "source_sha256"}, issues, ident) or \
                set(src) != {"source_id", "kind", "oracle_id", "fact_id",
                             "authority", "faces", "source_sha256"}:
            continue
        if not is_text(sid, 200):
            issues.add("BAD_SOURCE_ID", "SCHEMA", ident, "source_id",
                       "source_id must be non-empty text")
            continue
        if sid in by_id:
            issues.add("DUPLICATE_SOURCE", "REFERENCE", sid, "source_id",
                       "duplicate source_id in packet registry")
            continue
        if src["kind"] not in ("card", "commander", "guide", "rule_fact"):
            issues.add("BAD_SOURCE_KIND", "SCHEMA", sid, "kind",
                       f"unknown source kind {src['kind']!r}")
        if src["kind"] in ("card", "commander"):
            if not (is_str(src["oracle_id"]) and UUID.fullmatch(src["oracle_id"])):
                issues.add("BAD_ORACLE_ID", "SCHEMA", sid, "oracle_id",
                           "card/commander source needs a UUID oracle_id")
        elif src["oracle_id"] is not None:
            issues.add("BAD_ORACLE_ID", "SCHEMA", sid, "oracle_id",
                       "non-card source must have oracle_id null")
        if src["kind"] == "card" and is_str(src["oracle_id"]):
            # One card identity, one registry source: a second card source
            # for the same oracle_id (possibly with different face text)
            # would make claim identity ambiguous.
            if src["oracle_id"] in seen_card_oracles:
                issues.add("DUPLICATE_CARD_SOURCE", "REFERENCE", sid,
                           "oracle_id",
                           "duplicate card source for oracle_id "
                           f"{src['oracle_id']!r} in packet registry")
                continue
            seen_card_oracles.add(src["oracle_id"])
        if src["kind"] == "rule_fact":
            if not is_text(src["fact_id"], 200):
                issues.add("BAD_FACT_ID", "SCHEMA", sid, "fact_id",
                           "rule_fact source needs a fact_id")
            elif src["fact_id"] in by_fact:
                issues.add("DUPLICATE_FACT", "REFERENCE", sid, "fact_id",
                           "duplicate fact_id in packet registry")
            else:
                by_fact[src["fact_id"]] = src
        elif src["fact_id"] is not None:
            issues.add("BAD_FACT_ID", "SCHEMA", sid, "fact_id",
                       "only rule_fact sources carry a fact_id")
        if not is_text(src["authority"], 500):
            issues.add("BAD_AUTHORITY", "SCHEMA", sid, "authority",
                       "source needs an authority/provenance note")
        faces = src["faces"]
        if not isinstance(faces, list) or not faces:
            issues.add("BAD_FACES", "SCHEMA", sid, "faces",
                       "source needs at least one face")
            faces = []
        seen_faces = set()
        for face in faces:
            fid = face.get("face_id") if isinstance(face, dict) else None
            if not check_exact_keys(face, {"face_id", "fields"}, issues,
                                    sid, "faces") or \
                    set(face) != {"face_id", "fields"}:
                continue
            if not is_text(fid, 200) or fid in seen_faces:
                issues.add("BAD_FACE_ID", "SCHEMA", sid, "faces.face_id",
                           f"missing/duplicate face_id {fid!r}")
            if is_str(fid):
                seen_faces.add(fid)
            fields = face["fields"]
            if not isinstance(fields, dict) or not fields or \
                    any(not is_str(v) for v in fields.values()):
                issues.add("BAD_FIELDS", "SCHEMA", sid, f"faces.{fid}.fields",
                           "face fields must be a non-empty map of strings")
                fields = {}
            # Field-key allowlist per source kind (F01/F03): a source may
            # not smuggle extra blind fields (previous_score, price, ...).
            allowed = set(SOURCE_FIELD_KEYS) if src["kind"] in (
                "card", "commander") else {"text"}
            for k in sorted(set(fields) - allowed):
                issues.add("SOURCE_FIELD_NOT_ALLOWED", "SCHEMA", sid,
                           f"faces.{fid}.fields.{k}",
                           f"{src['kind']} source field not in allowlist")
            if src["kind"] in ("guide", "rule_fact") and \
                    not str(fields.get("text") or "").strip():
                issues.add("BAD_FIELDS", "SCHEMA", sid,
                           f"faces.{fid}.fields.text",
                           f"{src['kind']} source needs non-blank text")
            if src["kind"] == "guide" and \
                    fields.get("text") != packet.get("guide"):
                issues.add("GUIDE_SOURCE_MISMATCH", "REFERENCE", sid,
                           f"faces.{fid}.fields.text",
                           "guide source text != packet guide (source "
                           "must be derived from the bound guide)")
            if src["kind"] in ("card", "commander") and \
                    not {"name", "oracle_text"} <= set(fields):
                issues.add("BAD_FIELDS", "SCHEMA", sid, f"faces.{fid}.fields",
                           f"{src['kind']} source face needs name + "
                           "oracle_text fields")
        body = {k: v for k, v in src.items() if k != "source_sha256"}
        if not (is_str(src["source_sha256"]) and HEX64.fullmatch(src["source_sha256"])) \
                or digest_obj(body) != src["source_sha256"]:
            issues.add("SOURCE_HASH", "REFERENCE", sid, "source_sha256",
                       "source hash does not match frozen source content")
        by_id[sid] = src
    return by_id, by_fact


def _check_span(span, field_text, issues, ident, field):
    if not is_str(span) or not span.strip():
        issues.add("BAD_SPAN", "SCHEMA", ident, field,
                   "evidence span must be non-empty text")
        return
    if span not in field_text:
        issues.add("SPAN_NOT_LITERAL", "REFERENCE", ident, field,
                   "span is not a literal substring of the bound field")
        return
    if len(span.strip()) < MIN_SPAN and span != field_text:
        issues.add("SPAN_TOO_SHORT", "REFERENCE", ident, field,
                   f"span shorter than {MIN_SPAN} chars is not evidence "
                   "(unless it is the whole field)")
    if not any(c.isalnum() for c in span):
        issues.add("SPAN_NOT_EVIDENCE", "REFERENCE", ident, field,
                   "span without alphanumeric content is not evidence")


def check_claims(claims, by_id, by_fact, issues, ident, *,
                 rated_oracle_id, identity_binding):
    """Validate claim evidence binding.

    Returns ``{"kinds": [...], "own_card_claims": int,
    "foreign_card_claims": int}`` for the claims whose source resolved.

    ``identity_binding`` must be chosen explicitly by the caller: ``True``
    for rating rows (every ``kind="card"`` claim must cite the rated card,
    ``source.oracle_id == rated_oracle_id``, else ``CLAIM_CARD_MISMATCH``),
    ``False`` only for task answers (pairs/mechanics/edges), whose packet
    schema carries no rated-card identity to bind to. There is no default,
    so a rating caller cannot silently fall back to kind-only checking.
    """
    result = {"kinds": [], "own_card_claims": 0, "foreign_card_claims": 0}
    kinds = result["kinds"]
    if not isinstance(claims, list):
        issues.add("BAD_CLAIMS", "SCHEMA", ident, "claims",
                   "claims must be a list")
        return result
    seen = set()
    for idx, claim in enumerate(claims):
        cid = claim.get("claim_id") if isinstance(claim, dict) else None
        cident = f"{ident}:{cid or idx}"
        if not check_exact_keys(claim, {"claim_id", "text", "evidence"},
                                issues, cident, "claims") or \
                set(claim) != {"claim_id", "text", "evidence"}:
            continue
        if not is_text(cid, 200) or cid in seen:
            issues.add("BAD_CLAIM_ID", "SCHEMA", cident, "claims.claim_id",
                       "missing/duplicate claim_id")
        if is_str(cid):
            seen.add(cid)
        if not is_text(claim["text"], 800):
            issues.add("BAD_CLAIM_TEXT", "SCHEMA", cident, "claims.text",
                       "claim text missing/overlong")
        ev = claim["evidence"]
        if not isinstance(ev, dict):
            issues.add("BAD_EVIDENCE", "SCHEMA", cident, "claims.evidence",
                       "evidence must be an object")
            continue
        if set(ev) == {"fact_id", "span"}:
            src = by_fact.get(ev["fact_id"]) if is_str(ev["fact_id"]) else None
            if src is None:
                issues.add("UNKNOWN_FACT", "REFERENCE", cident,
                           "claims.evidence.fact_id",
                           f"fact_id {ev['fact_id']!r} not in packet registry")
                continue
            kinds.append(src["kind"])
            text = ""
            for face in src["faces"]:
                if isinstance(face, dict) and isinstance(face.get("fields"), dict):
                    text = face["fields"].get("text", "")
                    if text:
                        break
            _check_span(ev["span"], text, issues, cident,
                        "claims.evidence.span")
        elif set(ev) == {"source_id", "face_id", "field", "span"}:
            src = by_id.get(ev["source_id"]) if is_str(ev["source_id"]) else None
            if src is None:
                issues.add("UNKNOWN_SOURCE", "REFERENCE", cident,
                           "claims.evidence.source_id",
                           f"source_id {ev['source_id']!r} not in this packet "
                           "(unbound citation)")
                continue
            kinds.append(src["kind"])
            if identity_binding and src["kind"] == "card":
                # Identity, not just kind: the cited card must be the rated
                # card itself. A literal span on a foreign card (same packet
                # or an extra registry card outside cards[]) is still
                # misattributed evidence and is rejected per claim, even
                # when an own-card claim is also present.
                if src.get("oracle_id") == rated_oracle_id:
                    result["own_card_claims"] += 1
                else:
                    result["foreign_card_claims"] += 1
                    issues.add(
                        "CLAIM_CARD_MISMATCH", "REFERENCE", cident,
                        "claims.evidence.source_id",
                        f"claim cites card oracle_id "
                        f"{src.get('oracle_id')!r}, not the rated card "
                        f"{rated_oracle_id!r}")
            face = next((f for f in src["faces"]
                         if isinstance(f, dict) and f.get("face_id") == ev["face_id"]),
                        None)
            if face is None:
                issues.add("UNKNOWN_FACE", "REFERENCE", cident,
                           "claims.evidence.face_id",
                           f"face_id {ev['face_id']!r} not on source "
                           f"{ev['source_id']!r}")
                continue
            fields = face.get("fields") if isinstance(face, dict) else {}
            if not is_str(ev["field"]) or ev["field"] not in (fields or {}):
                issues.add("UNKNOWN_FIELD", "REFERENCE", cident,
                           "claims.evidence.field",
                           f"field {ev['field']!r} not on face "
                           f"{ev['face_id']!r}")
                continue
            _check_span(ev["span"], fields[ev["field"]], issues, cident,
                        "claims.evidence.span")
        else:
            issues.add("BAD_EVIDENCE", "SCHEMA", cident, "claims.evidence",
                       "evidence must be exactly {source_id,face_id,field,span} "
                       "or {fact_id,span}; free-form basis strings are rejected")
    return result


# ----------------------------------------------------------------- packet --
def _check_expectation(issues, pid, expected_model_id, expected_deck,
                       expected_kind):
    """The caller's frozen expectation is mandatory. Returns validity flags.

    A missing/invalid expectation is itself a REFERENCE issue (fail-closed),
    never a silent skip: without it a consistently wrong packet+rows pair
    would pass on internal consistency alone.
    """
    model_ok = is_text(expected_model_id, 200)
    if not model_ok:
        issues.add("EXPECTED_MODEL_ID_INVALID", "REFERENCE", pid,
                   "expected_model_id",
                   "caller must supply the frozen expected_model_id "
                   "(non-empty text from the contract, not from the packet)")
    deck_ok = expected_deck in DECKS
    if not deck_ok:
        issues.add("EXPECTED_DECK_INVALID", "REFERENCE", pid,
                   "expected_deck",
                   f"caller must supply expected_deck, one of {DECKS}")
    kind_ok = expected_kind in PACKET_KINDS
    if not kind_ok:
        issues.add("EXPECTED_KIND_INVALID", "REFERENCE", pid,
                   "expected_kind",
                   f"caller must supply expected_kind, one of {PACKET_KINDS}")
    return model_ok, deck_ok, kind_ok


def validate_packet(packet, expected_model_id, expected_deck, expected_kind,
                    expected_oracle_digests=None,
                    expected_source_sha256=None):
    """Validate a packet against the mandatory frozen expectation.

    No defaults: omitting an expectation is a TypeError at the call site,
    passing ``None``/empty/an unknown deck or kind is an
    ``EXPECTED_*_INVALID`` issue. Either way there is no unbound pass.

    ``expected_oracle_digests`` ({oracle_id: digest}) and
    ``expected_source_sha256`` ({source_id: sha256}) are the externally
    registered digests (registry/freeze receipt, never copied from the
    packet): when supplied, every card/source must match them exactly and
    no unregistered card/source may appear (F01). Internal consistency
    alone (recomputed self-hashes) is never treated as provenance.
    """
    issues = Issues()
    pid = packet.get("packet_id") if isinstance(packet, dict) and \
        is_str(packet.get("packet_id")) else "<packet>"
    model_ok, deck_ok, kind_ok = _check_expectation(
        issues, pid, expected_model_id, expected_deck, expected_kind)
    if not isinstance(packet, dict):
        issues.add("NOT_OBJECT", "SCHEMA", "<packet>", "<root>",
                   "packet must be an object")
        return issues, {}, {}
    base = {"schema", "packet_id", "deck", "model_id", "packet_kind",
            "oracle_source_date", "guide", "guide_sha256", "sources"}
    kind = packet.get("packet_kind")
    extra = {"cards"} if kind in ("pilot", "retest") else \
        {"tasks"} if kind in ("pairs", "mechanics", "edges") else set()
    check_exact_keys(packet, base | extra, issues, pid)
    if packet.get("schema") != PACKET_SCHEMA:
        issues.add("BAD_SCHEMA", "SCHEMA", pid, "schema",
                   f"expected {PACKET_SCHEMA}, got {packet.get('schema')!r}")
    if packet.get("deck") not in DECKS:
        issues.add("BAD_DECK", "SCHEMA", pid, "deck",
                   f"deck must be one of {DECKS}")
    if deck_ok and packet.get("deck") != expected_deck:
        issues.add("DECK_MISMATCH", "REFERENCE", pid, "deck",
                   f"expected deck {expected_deck!r}, "
                   f"got {packet.get('deck')!r}")
    if not is_text(packet.get("model_id"), 200):
        issues.add("BAD_MODEL_ID", "SCHEMA", pid, "model_id",
                   "model_id must be non-empty text")
    if model_ok and packet.get("model_id") != expected_model_id:
        issues.add("MODEL_VERSION", "REFERENCE", pid, "model_id",
                   f"packet model {packet.get('model_id')!r} != contract "
                   f"model {expected_model_id!r}")
    if kind not in PACKET_KINDS:
        issues.add("BAD_PACKET_KIND", "SCHEMA", pid, "packet_kind",
                   f"packet_kind must be one of {PACKET_KINDS}")
    if kind_ok and kind != expected_kind:
        issues.add("PACKET_KIND_MISMATCH", "REFERENCE", pid, "packet_kind",
                   f"expected kind {expected_kind!r}, got {kind!r}")
    if not is_text(packet.get("oracle_source_date"), 100):
        issues.add("BAD_SOURCE_DATE", "SCHEMA", pid, "oracle_source_date",
                   "oracle_source_date missing")
    guide = packet.get("guide")
    if not is_str(guide) or sha256_bytes(guide.encode("utf-8")) != packet.get("guide_sha256"):
        issues.add("GUIDE_HASH", "REFERENCE", pid, "guide_sha256",
                   "guide hash does not match guide text")
    by_id, by_fact = source_index(packet, issues)
    # Blind-input leak scan over the card/source payload (F03).
    scan_forbidden_blind_keys(packet.get("sources"), issues, pid, "sources")
    scan_forbidden_blind_keys(packet.get("cards"), issues, pid, "cards")
    if expected_source_sha256 is not None:
        if not isinstance(expected_source_sha256, dict) or \
                not expected_source_sha256:
            issues.add("EXPECTED_SOURCE_DIGESTS_INVALID", "REFERENCE", pid,
                       "expected_source_sha256",
                       "externally registered source digests must be a "
                       "non-empty {source_id: sha256} map")
        else:
            for sid, src in sorted(by_id.items()):
                if expected_source_sha256.get(sid) != src.get("source_sha256"):
                    issues.add("SOURCE_DIGEST_UNREGISTERED", "REFERENCE",
                               sid, "source_sha256",
                               "source hash != externally registered digest "
                               "(or source not registered)")
            for sid in sorted(set(expected_source_sha256) - set(by_id)):
                issues.add("SOURCE_DIGEST_MISSING", "REFERENCE", sid,
                           "sources", "registered source missing in packet")
    if kind in ("pilot", "retest"):
        cards = packet.get("cards")
        if not isinstance(cards, list) or not cards:
            issues.add("BAD_CARDS", "SCHEMA", pid, "cards",
                       "rating packet needs a non-empty cards list")
        else:
            seen = set()
            for card in cards:
                oid = card.get("oracle_id") if isinstance(card, dict) else None
                ident = oid or "<card>"
                if not check_exact_keys(card, {"oracle_id", "oracle_digest",
                                               "facts"}, issues, ident, "cards") or \
                        set(card) != {"oracle_id", "oracle_digest", "facts"}:
                    continue
                if not (is_str(oid) and UUID.fullmatch(oid)):
                    issues.add("BAD_ORACLE_ID", "SCHEMA", ident,
                               "cards.oracle_id", "oracle_id must be a UUID")
                if is_str(oid) and oid in seen:
                    issues.add("DUPLICATE_CARD", "REFERENCE", ident,
                               "cards.oracle_id", "duplicate card in packet")
                if is_str(oid):
                    seen.add(oid)
                facts = check_card_facts(card, issues)
                if not isinstance(card["facts"], dict) or \
                        digest_obj(card["facts"]) != card["oracle_digest"]:
                    issues.add("ORACLE_DIGEST", "REFERENCE", ident,
                               "cards.oracle_digest",
                               "oracle_digest does not match card facts")
                if expected_oracle_digests is not None:
                    if not isinstance(expected_oracle_digests, dict) or \
                            not expected_oracle_digests:
                        issues.add("EXPECTED_ORACLE_DIGESTS_INVALID",
                                   "REFERENCE", ident,
                                   "expected_oracle_digests",
                                   "externally registered oracle digests "
                                   "must be a non-empty map")
                    elif expected_oracle_digests.get(oid) != \
                            card.get("oracle_digest"):
                        issues.add("ORACLE_DIGEST_UNREGISTERED", "REFERENCE",
                                   ident, "cards.oracle_digest",
                                   "oracle_digest != externally registered "
                                   "digest for this oracle_id (or card not "
                                   "registered); recomputed self-hashes "
                                   "are not provenance")
                card_sources = [src for src in by_id.values()
                                if src["kind"] == "card"
                                and src["oracle_id"] == oid]
                if not card_sources:
                    issues.add("CARD_SOURCE_MISSING", "REFERENCE", ident,
                               "sources", "no card source registered for card")
                elif facts is not None:
                    # F01: source text is derived from facts, exactly.
                    want_faces = derived_source_faces(facts)
                    for src in card_sources:
                        if src.get("faces") != want_faces:
                            issues.add(
                                "SOURCE_FACTS_MISMATCH", "REFERENCE",
                                src["source_id"], "faces",
                                "card source faces != faces derived from "
                                "bound card facts (exact face/field "
                                "equality required; invented oracle text "
                                "with recomputed source hash is rejected)")
            # No extra card source outside cards[] in a rating packet.
            for src in by_id.values():
                if src["kind"] == "card" and src["oracle_id"] not in seen:
                    issues.add("SOURCE_CARD_NOT_IN_PACKET", "REFERENCE",
                               src["source_id"], "oracle_id",
                               "card source oracle_id not in packet cards")
                if src["kind"] == "commander" and src["oracle_id"] in seen:
                    issues.add("COMMANDER_IS_PACKET_CARD", "REFERENCE",
                               src["source_id"], "oracle_id",
                               "commander source must not be a packet card")
    if kind in ("pairs", "mechanics", "edges"):
        tasks = packet.get("tasks")
        if not isinstance(tasks, list) or not tasks:
            issues.add("BAD_TASKS", "SCHEMA", pid, "tasks",
                       "task packet needs a non-empty tasks list")
        else:
            seen = set()
            for task in tasks:
                tid = task.get("task_id") if isinstance(task, dict) else None
                ident = tid or "<task>"
                want = {"task_id", "question"} if kind == "pairs" else \
                    {"task_id", "question", "answer_spec"} if kind == "mechanics" \
                    else {"task_id", "question", "contexts", "answer_spec"}
                if not check_exact_keys(task, want, issues, ident, "tasks") or \
                        set(task) != want:
                    continue
                if not is_text(tid, 200) or tid in seen:
                    issues.add("BAD_TASK_ID", "SCHEMA", ident, "tasks.task_id",
                               "missing/duplicate task_id")
                if is_str(tid):
                    seen.add(tid)
                if not is_text(task["question"], 4000):
                    issues.add("BAD_QUESTION", "SCHEMA", ident, "tasks.question",
                               "question missing/overlong")
                if kind == "edges":
                    ctx = task["contexts"]
                    if not isinstance(ctx, list) or not ctx or \
                            any(not is_int(c) for c in ctx) or \
                            len(set(ctx)) != len(ctx):
                        issues.add("BAD_CONTEXTS", "SCHEMA", ident,
                                   "tasks.contexts",
                                   "contexts must be unique ints, e.g. [6,8]")
                if kind in ("mechanics", "edges"):
                    spec = task["answer_spec"]
                    if not isinstance(spec, dict) or not spec:
                        issues.add("BAD_SPEC", "SCHEMA", ident,
                                   "tasks.answer_spec",
                                   "typed answer_spec required per task")
                    else:
                        for fname, fspec in spec.items():
                            if not isinstance(fspec, dict) or \
                                    fspec.get("type") not in (
                                        "bool", "int", "cost", "enum",
                                        "condition_codes"):
                                issues.add("BAD_SPEC", "SCHEMA", ident,
                                           f"tasks.answer_spec.{fname}",
                                           "unknown typed-answer type")
                            elif fspec["type"] in ("enum", "condition_codes") \
                                    and not fspec.get("values"):
                                issues.add("BAD_SPEC", "SCHEMA", ident,
                                           f"tasks.answer_spec.{fname}",
                                           "enum/condition_codes need values")
    return issues, by_id, by_fact


# ------------------------------------------------------------- rating rows --
def validate_rating_rows(packet, rows, expected_model_id, expected_deck,
                         expected_kind, expected_oracle_digests=None,
                         expected_source_sha256=None):
    """Returns ({oracle_id: normalized_row}, Issues) including packet issues.

    The packet is always validated against the mandatory expectation here;
    there is no caller-supplied source index that could bypass packet
    binding. Only issue-free rows are normalized; every problem is
    collected with its oracle_id.
    """
    issues, by_id, by_fact = validate_packet(
        packet, expected_model_id, expected_deck, expected_kind,
        expected_oracle_digests=expected_oracle_digests,
        expected_source_sha256=expected_source_sha256)
    if not isinstance(packet, dict):
        packet = {}
    deck = packet.get("deck")
    packet_cards = packet.get("cards") if isinstance(
        packet.get("cards"), list) else []
    cards = {c["oracle_id"]: c for c in packet_cards
             if isinstance(c, dict) and is_str(c.get("oracle_id"))}
    if not isinstance(rows, list):
        issues.add("BAD_ROWS", "SCHEMA", packet.get("packet_id", "?"), "rows",
                   "rows must be a list")
        return {}, issues
    seen, normalized = {}, {}
    for idx, row in enumerate(rows):
        oid = row.get("oracle_id") if isinstance(row, dict) else None
        ident = oid if is_str(oid) else f"<row:{idx}>"
        before = len(issues)
        if not check_exact_keys(row, RATING_ROW_FIELDS, issues, ident):
            continue
        if is_str(oid):
            if oid in seen:
                issues.add("DUPLICATE_ROW", "REFERENCE", ident, "oracle_id",
                           "duplicate rating row for oracle_id")
            seen[oid] = seen.get(oid, 0) + 1
        card = cards.get(oid) if is_str(oid) else None
        if card is None:
            issues.add("UNKNOWN_CARD", "REFERENCE", ident, "oracle_id",
                       "row oracle_id not in packet (extra/wrong target)")
        elif row.get("oracle_digest") != card.get("oracle_digest"):
            issues.add("ORACLE_DIGEST", "REFERENCE", ident, "oracle_digest",
                       "row oracle_digest does not match packet card")
        if row.get("model_id") != packet.get("model_id"):
            issues.add("MODEL_VERSION", "REFERENCE", ident, "model_id",
                       f"row model {row.get('model_id')!r} != packet model "
                       f"{packet.get('model_id')!r}")
        if not is_text(row.get("reason"), 600):
            issues.add("BAD_REASON", "SCHEMA", ident, "reason",
                       "reason missing/overlong")
        if row.get("confidence") not in ("high", "medium", "low"):
            issues.add("BAD_CONFIDENCE", "SCHEMA", ident, "confidence",
                       "confidence must be high|medium|low")
        if not is_str(row.get("uncertainty")) or len(row.get("uncertainty") or "") > 800:
            issues.add("BAD_UNCERTAINTY", "SCHEMA", ident, "uncertainty",
                       "uncertainty must be text <= 800 chars")
        elif row.get("confidence") in ("medium", "low") and not (row.get("uncertainty") or "").strip():
            issues.add("BAD_UNCERTAINTY", "SCHEMA", ident, "uncertainty",
                       "non-high confidence needs an uncertainty note")
        claim_result = check_claims(
            row.get("claims"), by_id, by_fact, issues, ident,
            rated_oracle_id=oid, identity_binding=True)
        status = row.get("status")
        if status not in RATING_STATUSES:
            issues.add("BAD_STATUS", "SCHEMA", ident, "status",
                       f"status must be one of {RATING_STATUSES}")
            continue
        if status != "RATED":
            for f in SCORE_FIELDS:
                if row.get(f) is not None:
                    issues.add("SCORE_ON_HOLD", "SCHEMA", ident, f,
                               f"{status} row must not carry {f} "
                               "(no score without a rating)")
            if row.get("confidence") != "low":
                issues.add("HOLD_CONFIDENCE", "SCHEMA", ident, "confidence",
                           "HOLD/EXCLUDED confidence must be low")
            if len(issues) == before and card is not None:
                normalized[oid] = {"oracle_id": oid, "status": status,
                                   "score": None, "band": None,
                                   "claims": row.get("claims")}
            continue
        # RATED
        roles = ROLES.get(deck, set()) if is_str(deck) else set()
        if not is_str(row.get("primary_role")) or \
                row.get("primary_role") not in roles:
            issues.add("BAD_ROLE", "SCHEMA", ident, "primary_role",
                       f"primary_role not in {deck} role set")
        if row.get("secondary_role") is not None and (
                not is_str(row.get("secondary_role"))
                or row.get("secondary_role") not in roles
                or row.get("secondary_role") == row.get("primary_role")):
            issues.add("BAD_ROLE", "SCHEMA", ident, "secondary_role",
                       "secondary_role must differ from primary and be valid")
        notes = row.get("notes")
        if not check_exact_keys(notes, set(COMPONENTS), issues, ident, "notes"):
            notes = {}
        else:
            for k in COMPONENTS:
                if not is_text(notes.get(k), 300):
                    issues.add("BAD_NOTE", "SCHEMA", ident, f"notes.{k}",
                               "criterion note missing/overlong")
        comp = row.get("components")
        if not check_exact_keys(comp, set(COMPONENTS), issues, ident, "components"):
            comp = {}
        else:
            for k in COMPONENTS:
                lo, hi = (-40, 40) if k == "K3" else (0, 100)
                if not is_grid(comp.get(k), lo, hi):
                    issues.add("COMPONENT_GRID", "SCHEMA", ident,
                               f"components.{k}",
                               f"{k} must be int multiple of 5 in [{lo},{hi}], "
                               f"got {comp.get(k)!r} (no coercion)")
        if not is_grid(row.get("holistic")):
            issues.add("HOLISTIC_GRID", "SCHEMA", ident, "holistic",
                       f"holistic must be int multiple of 5 in [0,100], "
                       f"got {row.get('holistic')!r}")
        if claim_result["own_card_claims"] == 0:
            issues.add("NO_CARD_EVIDENCE", "REFERENCE", ident, "claims",
                       "rated row needs >=1 claim bound to the rated card "
                       "itself (kind=card, source oracle_id == row "
                       "oracle_id); commander/guide/rule-fact claims are "
                       "additional evidence only")
        if deck == "tam":
            if row.get("risk") is not None or row.get("table_sensitivity") is not None:
                issues.add("DECK_FIELD", "SCHEMA", ident, "risk",
                           "tam rows carry no risk/table_sensitivity")
        elif deck == "chulane":
            risk = row.get("risk")
            if not check_exact_keys(risk, {"severity", "reason"}, issues,
                                    ident, "risk"):
                pass
            else:
                if risk.get("severity") not in ("none", "low", "medium", "high",
                                            "unknown"):
                    issues.add("BAD_RISK", "SCHEMA", ident, "risk.severity",
                               "unknown risk severity")
                if not is_text(risk.get("reason")):
                    issues.add("BAD_RISK", "SCHEMA", ident, "risk.reason",
                               "risk reason missing")
            table = row.get("table_sensitivity")
            if check_exact_keys(table, {"six", "eight"}, issues, ident,
                                "table_sensitivity"):
                for k in ("six", "eight"):
                    if not is_text(table.get(k)):
                        issues.add("BAD_TABLE", "SCHEMA", ident,
                                   f"table_sensitivity.{k}",
                                   "table-sensitivity note missing")
        if len(issues) == before and card is not None:
            raw = raw_score(deck, comp)
            h = round5(raw)
            normalized[oid] = {
                "oracle_id": oid, "status": status, "components": comp,
                "holistic": row.get("holistic"), "primary_role": row.get("primary_role"),
                "score": h, "score_unrounded": str(raw), "band": band(h),
                "claims": row.get("claims"),
                "flags": (["HOLISTIC_DIVERGENCE_GE15"]
                          if abs(row.get("holistic", 0) - h) >= 15 else [])
                         + (["HIGH_SCORE_REVIEW"] if h >= 85 else [])
                         + (["LOW_CONFIDENCE"] if row.get("confidence") == "low"
                            else []),
            }
    for oid in sorted(set(cards) - set(seen)):
        issues.add("MISSING_ROW", "REFERENCE", oid, "oracle_id",
                   "packet card has no rating row")
    return normalized, issues


# --------------------------------------------------------------- task rows --
def validate_task_rows(packet, rows, expected_model_id, expected_deck,
                       expected_kind, expected_oracle_digests=None,
                       expected_source_sha256=None):
    """Pairs/mechanics/edges answers, including packet-binding issues.

    Typed vectors are schema-checked here; correctness against the frozen
    key is the evaluator's semantic layer. Task packets carry no rated-card
    identity, so claim identity binding does not apply here (a pair claim
    may cite either compared card); model/deck/kind binding does.
    """
    issues, by_id, by_fact = validate_packet(
        packet, expected_model_id, expected_deck, expected_kind,
        expected_oracle_digests=expected_oracle_digests,
        expected_source_sha256=expected_source_sha256)
    if not isinstance(packet, dict):
        packet = {}
    kind = packet.get("packet_kind")
    packet_tasks = packet.get("tasks") if isinstance(
        packet.get("tasks"), list) else []
    tasks = {t["task_id"]: t for t in packet_tasks
             if isinstance(t, dict) and is_str(t.get("task_id"))}
    if not isinstance(rows, list):
        issues.add("BAD_ROWS", "SCHEMA", packet.get("packet_id", "?"), "rows",
                   "rows must be a list")
        return {}, issues
    want = {"pairs": {"task_id", "choice", "reason", "claims"},
            "mechanics": {"task_id", "status", "answer", "reason", "claims"},
            "edges": {"task_id", "status", "answers", "reason", "claims"}}.get(
                kind) if is_str(kind) else None
    if want is None:
        if kind in PACKET_KINDS:
            # Valid kind, wrong entry point; an invalid kind was already
            # reported by validate_packet above.
            issues.add("BAD_PACKET_KIND", "SCHEMA",
                       packet.get("packet_id", "?"), "packet_kind",
                       f"not a task packet: {kind!r}")
        return {}, issues
    seen, normalized = {}, {}
    for idx, row in enumerate(rows):
        tid = row.get("task_id") if isinstance(row, dict) else None
        ident = tid if is_str(tid) else f"<row:{idx}>"
        before = len(issues)
        if not check_exact_keys(row, want, issues, ident):
            continue
        if is_str(tid):
            if tid in seen:
                issues.add("DUPLICATE_ROW", "REFERENCE", ident, "task_id",
                           "duplicate answer row for task_id")
            seen[tid] = seen.get(tid, 0) + 1
        task = tasks.get(tid) if is_str(tid) else None
        if task is None:
            issues.add("UNKNOWN_TASK", "REFERENCE", ident, "task_id",
                       "answer task_id not in packet (extra/wrong target)")
        if not is_text(row.get("reason"), 2000):
            issues.add("BAD_REASON", "SCHEMA", ident, "reason",
                       "reason missing/overlong")
        check_claims(row.get("claims"), by_id, by_fact, issues, ident,
                     rated_oracle_id=None, identity_binding=False)
        n_claims = len(row.get("claims")) if isinstance(row.get("claims"), list) else 0
        if kind == "pairs":
            if row.get("choice") not in PAIR_CHOICES:
                issues.add("BAD_CHOICE", "SCHEMA", ident, "choice",
                           f"choice must be one of {PAIR_CHOICES}, "
                           f"got {row.get('choice')!r}")
            elif row.get("choice") != "UNKNOWN" and n_claims == 0:
                issues.add("NO_EVIDENCE", "REFERENCE", ident, "claims",
                           "known pair choice needs >=1 bound claim")
        else:
            if row.get("status") not in ("ANSWER", "HOLD"):
                issues.add("BAD_STATUS", "SCHEMA", ident, "status",
                           "task status must be ANSWER|HOLD")
            elif row.get("status") == "HOLD":
                key = "answer" if kind == "mechanics" else "answers"
                if row.get(key) is not None:
                    issues.add("SCORE_ON_HOLD", "SCHEMA", ident, key,
                               "HOLD task answer must be null")
            else:
                if n_claims == 0:
                    issues.add("NO_EVIDENCE", "REFERENCE", ident, "claims",
                               "answered task needs >=1 bound claim")
                if task is not None and kind == "mechanics":
                    check_answer_vector(row.get("answer"), task.get("answer_spec"),
                                        issues, ident, "answer")
                if task is not None and kind == "edges":
                    answers = row.get("answers")
                    raw_contexts = task.get("contexts")
                    contexts = [str(c) for c in raw_contexts] \
                        if isinstance(raw_contexts, list) else []
                    if not check_exact_keys(answers, set(contexts), issues,
                                            ident, "answers"):
                        pass
                    else:
                        for ctx in contexts:
                            # V1 failure mode: string/object confusion per
                            # context is a hard schema error, never coerced.
                            check_answer_vector(answers.get(ctx),
                                                task.get("answer_spec"),
                                                issues, ident, f"answers.{ctx}")
        if len(issues) == before and task is not None:
            normalized[tid] = row
    for tid in sorted(set(tasks) - set(seen)):
        issues.add("MISSING_ROW", "REFERENCE", tid, "task_id",
                   "packet task has no answer row")
    return normalized, issues


def validate_answers(packet, rows, expected_model_id, expected_deck,
                     expected_kind, expected_oracle_digests=None,
                     expected_source_sha256=None):
    """Full structural pass bound to the mandatory frozen expectation.

    ``expected_model_id``/``expected_deck``/``expected_kind`` have no
    defaults and must come from the frozen contract/run plan, not from the
    packet. Semantic state is always NOT_RUN here; ``STRUCTURE_OK`` from
    the CLI is therefore never a semantic or gate PASS. The report echoes
    the binding (``binding``/``binding_ok``) so a clean result states
    exactly what it was bound to.
    """
    kind = packet.get("packet_kind") if isinstance(packet, dict) else None
    if kind in ("pilot", "retest"):
        normalized, all_issues = validate_rating_rows(
            packet, rows, expected_model_id, expected_deck, expected_kind,
            expected_oracle_digests=expected_oracle_digests,
            expected_source_sha256=expected_source_sha256)
    elif kind in ("pairs", "mechanics", "edges"):
        normalized, all_issues = validate_task_rows(
            packet, rows, expected_model_id, expected_deck, expected_kind,
            expected_oracle_digests=expected_oracle_digests,
            expected_source_sha256=expected_source_sha256)
    else:
        normalized = {}
        all_issues, _, _ = validate_packet(
            packet, expected_model_id, expected_deck, expected_kind,
            expected_oracle_digests=expected_oracle_digests,
            expected_source_sha256=expected_source_sha256)

    def echo(value):
        return value if is_str(value) else None

    packet_dict = packet if isinstance(packet, dict) else {}
    return {
        "packet_id": echo(packet_dict.get("packet_id")),
        "packet_kind": echo(kind),
        "binding": {
            "expected_model_id": echo(expected_model_id),
            "expected_deck": echo(expected_deck),
            "expected_kind": echo(expected_kind),
            "packet_model_id": echo(packet_dict.get("model_id")),
            "packet_deck": echo(packet_dict.get("deck")),
            "packet_kind": echo(kind),
        },
        "binding_ok": (
            packet_dict.get("model_id") == expected_model_id
            and packet_dict.get("deck") == expected_deck
            and kind == expected_kind
            and not any(i.code in BINDING_CODES
                        for i in all_issues.items)),
        "schema_ok": not all_issues.by_layer("SCHEMA"),
        "reference_ok": not all_issues.by_layer("REFERENCE"),
        "semantic_state": "NOT_RUN",
        "issues": all_issues.as_list(),
        "normalized": normalized,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("packet", type=pathlib.Path)
    ap.add_argument("raw", type=pathlib.Path, help="JSONL answers")
    # Mandatory binding: a bare CLI run must never report STRUCTURE_OK for
    # a merely self-consistent packet. Values come from the frozen
    # contract/run plan, never copied out of the packet under test.
    ap.add_argument("--expected-model-id", required=True,
                    help="frozen contract model_id for this packet")
    ap.add_argument("--expected-deck", required=True,
                    help="frozen expected deck: tam|chulane")
    ap.add_argument("--expected-kind", required=True,
                    help="frozen expected packet_kind: "
                         "pilot|retest|pairs|mechanics|edges")
    ap.add_argument("--expected-oracle-digests", type=pathlib.Path,
                    help="JSON {oracle_id: digest} from the registry/"
                         "freeze receipt (never from the packet)")
    ap.add_argument("--expected-source-sha256", type=pathlib.Path,
                    help="JSON {source_id: sha256} from the registry/"
                         "freeze receipt (never from the packet)")
    ap.add_argument("--out", type=pathlib.Path, required=True)
    args = ap.parse_args(argv)
    try:
        packet = parse_json_strict(args.packet.read_text(encoding="utf-8"),
                                   str(args.packet))
        rows, parse_issues = parse_jsonl_strict(
            args.raw.read_text(encoding="utf-8"), str(args.raw))
    except (OSError, ValueError) as exc:
        print(json.dumps({"state": "FAIL_CLOSED", "reason": str(exc)}))
        return 1
    try:
        exp_oracle = parse_json_strict(
            args.expected_oracle_digests.read_text(encoding="utf-8"),
            "expected-oracle-digests") \
            if args.expected_oracle_digests else None
        exp_source = parse_json_strict(
            args.expected_source_sha256.read_text(encoding="utf-8"),
            "expected-source-sha256") \
            if args.expected_source_sha256 else None
    except (OSError, ValueError) as exc:
        print(json.dumps({"state": "FAIL_CLOSED", "reason": str(exc)}))
        return 1
    report = validate_answers(packet, rows, args.expected_model_id,
                              args.expected_deck, args.expected_kind,
                              expected_oracle_digests=exp_oracle,
                              expected_source_sha256=exp_source)
    report["issues"] = parse_issues.as_list() + report["issues"]
    report["schema_ok"] = report["schema_ok"] and not parse_issues
    report["normalized"] = {k: {kk: vv for kk, vv in v.items() if kk != "claims"}
                            for k, v in report["normalized"].items()}
    if args.out.exists():
        print(json.dumps({"state": "FAIL_CLOSED",
                          "reason": "refusing to overwrite existing output"}))
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False, allow_nan=False)
        fh.write("\n")
    ok = report["schema_ok"] and report["reference_ok"] and \
        report["binding_ok"]
    print(json.dumps({"state": "STRUCTURE_OK" if ok else "FAIL",
                      "issues": len(report["issues"]),
                      "binding_ok": report["binding_ok"],
                      "binding": report["binding"],
                      "semantic_state": "NOT_RUN"}))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
