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
import sys
import uuid
from datetime import datetime, timedelta, timezone

# SHA-256 pins of the bundled validator modules (closed-gap stand,
# v2-freeze-2026-12-12/validator/tech, 87/87 tests).  Updating the
# validator requires deliberately updating these pins.
VALIDATOR_PINS = {
    "validate_v2.py":
        "dd98684f9b5fbd871602d4d26851bb129d881b1f10c4aea97a80569c83ebf0d7",
    "v2core.py":
        "a99a9510707698907484e630ac7db6a6fd93990463b232f80fd1fd8ba0683645",
    "evaluate_v2.py":
        "e0222113872362db66474c8a99a9e3dd702c1fbafed5d10a075b150951b5b3e0",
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
from v2core import digest_obj, sha256_bytes  # noqa: E402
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


def verify_session_plan(plan: list[dict]) -> dict:
    """Nachrechnung 57 statt 63; wirft AssertionError bei Abweichung."""
    by_stage = collections.Counter(s["stage"] for s in plan)
    by_family = collections.Counter(s["family"] for s in plan)
    by_deck_stage = collections.Counter((s["deck"], s["stage"]) for s in plan)
    keys = [s["session_key"] for s in plan]
    assert len(plan) == 57, len(plan)
    assert by_stage == {"preflight": 24, "pilot": 33}, by_stage
    assert by_family == {"Anthropic": 19, "OpenAI": 19, "Google": 19}, by_family
    assert by_deck_stage[("tam", "preflight")] == 12
    assert by_deck_stage[("chulane", "preflight")] == 12
    assert by_deck_stage[("tam", "pilot")] == 15   # 3 Rater x 5 Arten
    assert by_deck_stage[("chulane", "pilot")] == 18  # 3 Rater x 6 Arten
    assert len(set(keys)) == 57
    assert all(s["kind"] != "edges" or s["deck"] == "chulane" for s in plan)
    # Fehlerquelle der 63: Pilot-Tabelle zaehlte 6 TAM / 7 Chulane je Rater,
    # die Artenlisten haben aber 5 / 6. 24 + 3*6 + 3*7 = 63 (falsch),
    # 24 + 3*5 + 3*6 = 57 (richtig).
    assert 24 + 3 * 5 + 3 * 6 == 57 and 24 + 3 * 6 + 3 * 7 == 63
    return {"total": 57, "preflight": 24, "pilot": 33,
            "pilot_tam": 15, "pilot_chulane": 18,
            "per_family": dict(by_family),
            "error_source": "Pilot-Tabelle 6/7 statt Artenlisten 5/6 je Rater"}


# ---------------------------------------------------------------- Envelope --
def validate_envelope(packet: dict, envelope: dict) -> list[str]:
    """context_id lebt im Koordinator-Envelope (Freeze-Punkt 5), nicht im
    Paket (exakte Feld-Allowlist des Validators). Alle Erwartungswerte
    Pflicht -- schliesst Restluecke 2 (bare CLI bindet nichts)."""
    errs = []
    deck = envelope.get("deck")
    if deck not in DECKS:
        return [f"envelope.deck ungueltig: {deck!r}"]
    checks = [
        ("context_id", CONTEXT_IDS[deck]),
        ("model_id", MODEL_IDS[deck]),
        ("packet_kind", PACKET_KIND.get(envelope.get("kind"))),
    ]
    for field, want in checks:
        if envelope.get(field) != want:
            errs.append(f"envelope.{field}={envelope.get(field)!r} != {want!r}")
    if packet.get("deck") != deck:
        errs.append("packet.deck != envelope.deck")
    if packet.get("model_id") != MODEL_IDS[deck]:
        errs.append("packet.model_id != eingefrorene model_id")
    if envelope.get("kind") != "ghol" and \
            packet.get("packet_kind") != PACKET_KIND.get(envelope.get("kind")):
        errs.append("packet.packet_kind != envelope.kind-Abbildung")
    slot = envelope.get("slot")
    if slot not in SLOTS or envelope.get("family") != SLOTS[slot]["family"]:
        errs.append("envelope.slot/family nicht im Besetzungsplan")
    if envelope.get("packet_sha256") != sha256_bytes(
            json.dumps(packet, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=False).encode("utf-8")):
        # Hinweis: Datei-Hash wird koordinatorseitig ueber Dateibytes gebunden;
        # hier nur Konsistenz des kanonischen Paketobjekts, wenn angegeben.
        if envelope.get("packet_canonical_sha256_checked"):
            errs.append("packet-Hash (kanonisch) stimmt nicht")
    return errs


# ------------------------------------------------------------ Rating rows --
def strict_rating_issues(packet: dict, rows: list[dict], envelope: dict) -> list[str]:
    """V2-Validator MIT Erwartungswerten + Own-Card-Claim-Bindung.

    Restluecke 1 (strict-pipeline.md): Claim an fremde Karte desselben Pakets
    wurde akzeptiert. Hier: jede card-Claim-Quelle muss oracle_id ==
    Zeilen-oracle_id haben; RATED braucht >=1 eigene Karten-Claim-Quelle.
    """
    errs = validate_envelope(packet, envelope)
    report = validate_answers(packet, rows,
                              expected_model_id=MODEL_IDS[envelope["deck"]],
                              expected_deck=envelope["deck"],
                              expected_kind=PACKET_KIND[envelope["kind"]])
    errs += [f"{i['code']}:{i['id']}:{i['field']}" for i in report["issues"]]
    by_id = {s["source_id"]: s for s in packet.get("sources", [])
             if isinstance(s, dict) and "source_id" in s}
    for row in rows:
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
                       deck: str) -> list[str]:
    """Strikter G_hol-Validator (Freeze-Punkt 5): exakte ID-Menge, keine
    Duplikate, Rollen-Enum, 5er-Raster oder null+Grund, Konfidenz-Regel."""
    errs = []
    want_fields = {"oracle_id", "holistic", "primary_role", "reason",
                   "confidence", "uncertainty"}
    seen = []
    for i, r in enumerate(rows):
        if not isinstance(r, dict) or set(r) != want_fields:
            errs.append(f"GHOL_FIELDS:zeile{i}")
            continue
        seen.append(r["oracle_id"])
        h = r["holistic"]
        if h is not None and not (type(h) is int and 0 <= h <= 100 and h % 5 == 0):
            errs.append(f"GHOL_GRID:{r['oracle_id']}")
        if r["primary_role"] not in ROLES[deck]:
            errs.append(f"GHOL_ROLE:{r['oracle_id']}:{r['primary_role']!r}")
        if r["confidence"] not in ("high", "medium", "low"):
            errs.append(f"GHOL_CONFIDENCE:{r['oracle_id']}")
        if r["confidence"] in ("medium", "low") and \
                not str(r["uncertainty"]).strip():
            errs.append(f"GHOL_UNCERTAINTY_MISSING:{r['oracle_id']}")
        if not str(r["reason"]).strip():
            errs.append(f"GHOL_REASON_MISSING:{r['oracle_id']}")
        if h is None and not str(r["uncertainty"]).strip():
            errs.append(f"GHOL_NULL_WITHOUT_UNCERTAINTY:{r['oracle_id']}")
    if sorted(seen) != sorted(expected_ids) or len(seen) != len(set(seen)):
        errs.append("GHOL_ID_SET_MISMATCH")
    return errs


# ------------------------------------------------------------------- Tasks --
TASK_DESIGN = {  # je Deck: (mechanik, paare, gerichtet, tie, open, edges)
    ("preflight", "tam"): (6, 8, 4, 2, 2, 0),
    ("preflight", "chulane"): (6, 8, 4, 2, 2, 0),
    ("pilot", "tam"): (12, 24, 12, 6, 6, 0),
    ("pilot", "chulane"): (12, 24, 12, 6, 6, 12),
}


def validate_tasks_key(tasks: dict) -> list[str]:
    """Freeze-Punkt 8: Design/Zaehlung/Attestierungs-Vorbedingungen.
    Synthetische Vorlage oder Platzhalter = harter Stopp (kein Draw)."""
    errs = []
    if tasks.get("synthetic_example"):
        errs.append("TASKS_SYNTHETIC_EXAMPLE")
    if not tasks.get("attested_by") or not tasks.get("attestation_sha256"):
        errs.append("TASKS_NOT_ATTESTED")
    for (stage, deck), (n_mech, n_pairs, n_dir, n_tie, n_open, n_edges) \
            in TASK_DESIGN.items():
        d = (tasks.get("decks") or {}).get(deck) or {}
        mech = d.get(f"{stage}_mechanics") or []
        pairs = d.get(f"{stage}_pairs") or []
        edges = d.get(f"{stage}_edges") or []
        if (len(mech), len(pairs), len(edges)) != (n_mech, n_pairs, n_edges):
            errs.append(f"TASKS_COUNT:{stage}:{deck}:"
                        f"{len(mech)}/{len(pairs)}/{len(edges)}")
            continue
        exp = [p.get("expected") for p in pairs]
        directed = [e for e in exp if e in ("L", "R")]
        if (len(directed), exp.count("TIE"), exp.count("OPEN")) != \
                (n_dir, n_tie, n_open):
            errs.append(f"PAIR_DESIGN:{stage}:{deck}")
        if stage == "pilot" and directed.count("L") != directed.count("R"):
            errs.append(f"PAIR_AB_BALANCE:{deck}:L/R nicht 6/6")
        ids = [t.get("task_id") for t in mech + pairs + edges]
        if len(ids) != len(set(ids)):
            errs.append(f"TASK_ID_DUPLICATE:{stage}:{deck}")
        for t in mech + pairs + edges:
            q = str(t.get("question") or "")
            if not q.strip() or "<" in q or "Synthetic" in q or \
                    "synthetic" in q:
                errs.append(f"TASK_PLACEHOLDER:{t.get('task_id')}")
        for p in pairs:
            if p.get("expected") in ("L", "R") and not p.get("strict_dominance"):
                errs.append(f"DIRECTED_WITHOUT_DOMINANCE:{p.get('task_id')}")
            sides = p.get("a_side") or {}
            if set(sides) != {"A", "B", "C"} or len(set(sides.values())) != 1:
                errs.append(f"A_SIDE_NOT_IDENTICAL:{p.get('task_id')}")
        for m in mech:
            if set((m.get("expected") or {})) != set((m.get("answer_spec") or {})):
                errs.append(f"MECH_SPEC_MISMATCH:{m.get('task_id')}")
    return errs


# ---------------------------------------------------------------- Registry --
def registry_recount(candidates: list[dict]) -> dict:
    """Freeze-Punkt 10: nur Zaehlung aus Kandidatenzeilen, keine Auswahl.
    Zeile: deck, oracle_id, stratum, eligible(bool), wave_exposed(bool),
    exclusion_reason(str|None). Scores duerfen nicht vorkommen."""
    errs = []
    for c in candidates:
        if any(k in c for k in ("score", "H", "holistic", "band")):
            errs.append(f"REGISTRY_CONTAINS_SCORE:{c.get('oracle_id')}")
        if c.get("deck") not in DECKS or c.get("stratum") not in STRATA:
            errs.append(f"REGISTRY_BAD_ROW:{c.get('oracle_id')}")
    out = {"errors": errs, "decks": {}}
    ids_by_deck = {}
    for deck in DECKS:
        rows = [c for c in candidates if c.get("deck") == deck]
        ids = [c["oracle_id"] for c in rows]
        ids_by_deck[deck] = set(ids)
        eligible = [c for c in rows if c.get("eligible")
                    and not c.get("exclusion_reason")]
        pool = {s: sum(1 for c in eligible if c["stratum"] == s)
                for s in STRATA}
        out["decks"][deck] = {
            "candidates": len(rows), "unique_ids": len(set(ids)),
            "eligible_pool_by_stratum": pool,
            "eligible_total": len(eligible),
            "wave_exposed_eligible": sum(1 for c in eligible
                                         if c.get("wave_exposed")),
            "excluded_by_reason": dict(collections.Counter(
                c["exclusion_reason"] for c in rows
                if c.get("exclusion_reason"))),
            # Bedarf: Preflight 3 + Pilot 12 je Schicht; Anker/Task-Karten
            # zusaetzlich disjunkt aus Gesamtpool (Reservierung prueft Draw).
            "stratum_minimum_15_met": all(v >= 15 for v in pool.values()),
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
                "context_id": CONTEXT_IDS[deck], "model_id": MODEL_IDS[deck],
                "packet_kind": "pilot"}
    return packet, rows, envelope


def _synthetic_tasks():
    tasks = {"schema": "PILOT_V3_TASKS_KEY", "synthetic_example": False,
             "attested_by": "synthetic-attestor",
             "attestation_sha256": "0" * 64, "decks": {}}
    for deck in DECKS:
        d = {}
        for stage in ("preflight", "pilot"):
            n_mech, n_pairs, n_dir, n_tie, n_open, n_edges = \
                TASK_DESIGN[(stage, deck)]
            d[f"{stage}_mechanics"] = [
                {"task_id": f"{deck}-{stage}-M{i}",
                 "question": f"Mechanic question {i} with all facts stated.",
                 "answer_spec": {"ok": {"type": "bool"}},
                 "expected": {"ok": True}} for i in range(n_mech)]
            expected = (["L"] * (n_dir // 2) + ["R"] * (n_dir - n_dir // 2)
                        + ["TIE"] * n_tie + ["OPEN"] * n_open)
            d[f"{stage}_pairs"] = [
                {"task_id": f"{deck}-{stage}-P{i}",
                 "question": f"Pair comparison {i} with card facts A and B.",
                 "expected": e, "strict_dominance": e in ("L", "R"),
                 "a_side": {"A": "L", "B": "L", "C": "L"}}
                for i, e in enumerate(expected)]
            d[f"{stage}_edges"] = [
                {"task_id": f"{deck}-{stage}-E{i}",
                 "question": f"Edge question {i} for six and eight players.",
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
    assert validate_tasks_key(_synthetic_tasks()) == []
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
                cand.append({"deck": deck, "oracle_id": f"{deck}-{s}-{i}",
                             "stratum": s, "eligible": True,
                             "wave_exposed": i < 19,
                             "exclusion_reason": None})
        cand.append({"deck": deck, "oracle_id": "shared-1", "stratum": "other",
                     "eligible": False, "wave_exposed": True,
                     "exclusion_reason": "v1_pilot"})
    rec = registry_recount(cand)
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
