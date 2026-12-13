#!/usr/bin/env python3
"""Lane EVIDENCE: Draw-Blocker-Nachweise Pilot-V3 (2026-12-12).

Liest nur Basisdaten, schreibt nur unter evidence/. Keine Ziehung, kein
Seed, keine Scores in irgendeinem Output (Wellen-Dateien werden nur auf
oracle_id+status reduziert). Registry-Recount aus Kandidatendaten.
"""
from __future__ import annotations

import collections
import datetime
import glob
import hashlib
import json
import pathlib
import sys
import zipfile

HOME = pathlib.Path.home()
PROJ = HOME / "workspace/projects"
OUT = PROJ / "v2-draw-2026-12-12/evidence"
RUN = PROJ / "bewertung-v2-run-2026-12-12"
PREP = RUN / "input/bewertungsarbeit/prepared"
FREEZE = PROJ / "v2-freeze-2026-12-12"
sys.path.insert(0, str(OUT / "tools"))
sys.path.insert(0, str(FREEZE / "freeze/pipeline"))
from tasks_data import build_tasks  # noqa: E402
import freeze_pipeline as fp  # noqa: E402

NOW = datetime.datetime.now(datetime.timezone.utc).strftime(
    "%Y-%m-%dT%H:%M:%SZ")
DECKS = ("tam", "chulane")


def sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha_file(p: pathlib.Path) -> str:
    return sha_bytes(p.read_bytes())


def write(name: str, text: str) -> pathlib.Path:
    p = OUT / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def write_json(name: str, obj) -> pathlib.Path:
    return write(name, json.dumps(obj, ensure_ascii=False, indent=2,
                                  sort_keys=True) + "\n")


# ------------------------------------------------------------ Recount ------
def stratum_frozen(facts: dict, deck: str) -> str:
    """Eingefrorene Prioritaet Land > complex > typical > other
    (Pilot-V3-Plan 3.1 / sampling-plan.json). Erste Flaeche massgeblich."""
    typ = facts["flaechen"][0]["type_line"].split(" — ")[0].split()
    if "Land" in typ:
        return "land"
    if facts["layout"] != "normal" or len(facts["flaechen"]) > 1:
        return "complex"
    typical = "Planeswalker" if deck == "tam" else "Creature"
    if typical in typ:
        return "typical"
    return "other"


def stratum_prepare(facts: dict, deck: str) -> str:
    """Alte prepare.py-Reihenfolge (complex vor land) nur als
    Reproduktions-Check gegen coverage.json pilot_strata_available."""
    typ = facts["flaechen"][0]["type_line"].split(" — ")[0].split()
    if facts["layout"] != "normal" or len(facts["flaechen"]) > 1:
        return "complex_layout"
    if "Land" in typ:
        return "land"
    typical = "Planeswalker" if deck == "tam" else "Creature"
    if typical in typ:
        return "deck_type"
    return "other"


def recount() -> tuple[dict, list[dict]]:
    sources = {}

    def bind(label, path):
        sources[label] = {"path": str(path.relative_to(PROJ)),
                          "sha256": sha_file(path),
                          "bytes": path.stat().st_size}

    ledger_path = PREP / "coverage-ledger.jsonl"
    coverage_path = PREP / "coverage.json"
    bind("candidate_ledger", ledger_path)
    bind("coverage", coverage_path)
    ledger = [json.loads(l) for l in
              ledger_path.read_text(encoding="utf-8").splitlines() if l]
    coverage = json.loads(coverage_path.read_text(encoding="utf-8"))
    assert all(r.get("score") is None for r in ledger), "Ledger mit Score"

    registry: list[dict] = []
    decks_out = {}
    ids_by_deck, eligible_by_deck = {}, {}
    for deck in DECKS:
        rows = [r for r in ledger if r["deck"] == deck]
        pending = {r["oracle_id"] for r in rows if r["status"] == "PENDING"}
        excluded_rows = [r for r in rows if r["status"] == "EXCLUDED"]
        assert len(rows) == len({r["oracle_id"] for r in rows})

        # Kandidaten-Fakten aus den Wellen-Paketen (nur Fakten, keine Scores)
        facts_by_id = {}
        packet_files = sorted(glob.glob(
            str(PREP / f"packets/{deck}/{deck}-wave-*.json")))
        for pf in packet_files:
            pkt = json.loads(pathlib.Path(pf).read_text(encoding="utf-8"))
            for c in pkt["cards"]:
                facts_by_id[c["facts"]["oracle_id"]] = c["facts"]
        assert set(facts_by_id) == pending, f"{deck}: Paket-IDs != PENDING"
        sources[f"wave_packets_{deck}"] = {
            "path": f"bewertung-v2-run-2026-12-12/input/bewertungsarbeit/"
                    f"prepared/packets/{deck}/{deck}-wave-*.json",
            "files": len(packet_files),
            "sha256_of_sorted_file_hashes": sha_bytes("".join(
                sha_file(pathlib.Path(pf)) for pf in packet_files
            ).encode())}

        # V1-Pilot-IDs (Pakete) und V2-Pilot-IDs (bewertete Pilot-Zeilen,
        # nur oracle_id gelesen)
        v1 = set()
        for pf in sorted(glob.glob(
                str(PREP / f"packets/{deck}/{deck}-pilot-*.json"))):
            pkt = json.loads(pathlib.Path(pf).read_text(encoding="utf-8"))
            v1 |= {c["facts"]["oracle_id"] for c in pkt["cards"]}
        v2 = set()
        for pf in sorted(glob.glob(str(RUN / f"pilot/{deck}-pilot-*.jsonl"))):
            for line in pathlib.Path(pf).read_text(
                    encoding="utf-8").splitlines():
                if line.strip():
                    v2.add(json.loads(line)["oracle_id"])
        pilot_union = v1 | v2

        # Wellen-Exposition: nur oracle_id + status aus Wellen-Zeilen
        wave_ids, wave_status = set(), collections.Counter()
        wave_files = sorted(glob.glob(str(RUN / f"waves/{deck}-wave-*.jsonl")))
        for pf in wave_files:
            for line in pathlib.Path(pf).read_text(
                    encoding="utf-8").splitlines():
                if line.strip():
                    r = json.loads(line)
                    wave_ids.add(r["oracle_id"])
                    wave_status[r.get("status")] += 1
        sources[f"wave_archive_{deck}"] = {
            "path": f"bewertung-v2-run-2026-12-12/waves/{deck}-wave-*.jsonl",
            "files": len(wave_files),
            "sha256_of_sorted_file_hashes": sha_bytes("".join(
                sha_file(pathlib.Path(pf)) for pf in wave_files
            ).encode()),
            "note": "nur oracle_id+status gelesen, keine Scores uebernommen"}

        # Registry-Zeilen
        for r in rows:
            oid = r["oracle_id"]
            if r["status"] == "EXCLUDED":
                registry.append({
                    "deck": deck, "oracle_id": oid, "stratum": None,
                    "eligible": False, "wave_exposed": oid in wave_ids,
                    "exclusion_reason": "excluded_disposition:"
                                        + r["reason"]})
            elif oid in pilot_union:
                registry.append({
                    "deck": deck, "oracle_id": oid,
                    "stratum": stratum_frozen(facts_by_id[oid], deck),
                    "eligible": False, "wave_exposed": oid in wave_ids,
                    "exclusion_reason": "v1_v2_pilot"})
            else:
                registry.append({
                    "deck": deck, "oracle_id": oid,
                    "stratum": stratum_frozen(facts_by_id[oid], deck),
                    "eligible": True, "wave_exposed": oid in wave_ids,
                    "exclusion_reason": None})

        eligible = [c for c in registry
                    if c["deck"] == deck and c["eligible"]]
        pool = {s: sum(1 for c in eligible if c["stratum"] == s)
                for s in ("land", "typical", "complex", "other")}
        pool_before_pilot = collections.Counter(
            stratum_frozen(facts_by_id[o], deck) for o in pending)
        prepare_check = collections.Counter(
            stratum_prepare(facts_by_id[o], deck) for o in pending)
        cov = coverage["decks"][deck]
        decks_out[deck] = {
            "ledger_rows": len(rows),
            "candidates_pending": len(pending),
            "excluded_disposition": len(excluded_rows),
            "excluded_by_reason": dict(collections.Counter(
                r["reason"] for r in excluded_rows)),
            "commander_excluded": sum(
                1 for r in excluded_rows
                if "COMMANDER_CONTEXT" in r["reason"]),
            "unresolved_finder_rows_no_oracle_id":
                cov["unresolved_finder_rows"],
            "v1_pilot_ids": len(v1), "v2_pilot_ids": len(v2),
            "pilot_union_ids": len(pilot_union),
            "pilot_sets_identical": v1 == v2,
            "pilot_ids_in_pending": len(pilot_union & pending),
            "eligible_total": len(eligible),
            "eligible_pool_by_stratum_frozen_priority": pool,
            "pool_before_pilot_exclusion_frozen_priority":
                dict(pool_before_pilot),
            "stratum_minimum_15_met": all(v >= 15 for v in pool.values()),
            "stratum_need_preflight3_plus_pilot12": 15,
            "wave_exposed_candidates": len(wave_ids & pending),
            "wave_exposed_eligible": sum(
                1 for c in eligible if c["wave_exposed"]),
            "wave_status_counts": dict(wave_status),
            "prepare_order_reproduction": dict(prepare_check),
            "coverage_pilot_strata_available":
                cov["pilot_strata_available"],
            "prepare_order_matches_coverage":
                dict(prepare_check) == cov["pilot_strata_available"],
        }
        ids_by_deck[deck] = {r["oracle_id"] for r in rows}
        eligible_by_deck[deck] = {c["oracle_id"] for c in eligible}

    # Kreuz-Check mit der Freeze-Pipeline (nur eligible/excluded mit Schicht;
    # EXCLUDED ohne Fakten/Schicht separat gezaehlt)
    pipe_rows = [c for c in registry if c["stratum"] is not None]
    pipe = fp.registry_recount(pipe_rows)
    out = {
        "schema": "PILOT_V3_REGISTRY_RECOUNT",
        "generated_utc": NOW,
        "status": "RECOUNTED_NOT_DRAWN",
        "method": ("Kandidaten-Ledger (PENDING/EXCLUDED) + Fakten aus "
                   "Wellen-Paketen fuer Schichtung (eingefrorene "
                   "Prioritaet Land>complex>typical>other, erste Flaeche) "
                   "+ V1-Pilot-Paket-IDs + V2-Pilot-Zeilen-IDs (Union) + "
                   "Wellen-Archiv nur fuer wave_exposed-Flag. Keine Scores "
                   "gelesen oder ausgegeben."),
        "sources": sources,
        "decks": decks_out,
        "cross_deck_overlap": {
            "ledger_ids": len(ids_by_deck["tam"] & ids_by_deck["chulane"]),
            "eligible_ids": len(eligible_by_deck["tam"]
                                & eligible_by_deck["chulane"]),
        },
        "freeze_pipeline_registry_recount_crosscheck": pipe,
        "notes": [
            "EXCLUDED-Zeilen haben keine Paket-Fakten und daher stratum "
            "null in der Registry; sie sind nie eligible.",
            "Unaufgeloeste Finder-Zeilen haben keine Oracle-ID und stehen "
            "nur als Zaehler im Recount (TAM/Chulane aus coverage.json, "
            "dort hash-gebunden); sie koennen nicht gezogen werden.",
            "Schicht-Prioritaet: Pilot-V3-Plan/sampling-plan frieren "
            "Land>complex>typical>other ein; das alte prepare.py nutzte "
            "complex vor land. Beide Zaehlungen ausgewiesen; "
            "prepare-Reihenfolge reproduziert coverage.json exakt.",
            "Anker (12/Deck) und Task-Karten: Tasks sind faktvollstaendige "
            "Szenarien ohne echte Karten, keine Reservierung noetig; "
            "Anker kommen in Stage 2 disjunkt aus dem Restpool "
            "(eligible minus 60/Deck bleibt >> 12).",
        ],
    }
    return out, registry


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    recount_obj, registry = recount()
    reg_text = "".join(json.dumps(c, ensure_ascii=False, sort_keys=True)
                       + "\n" for c in sorted(
                           registry, key=lambda c: (c["deck"],
                                                    c["oracle_id"])))
    write("registry.jsonl", reg_text)
    write_json("registry-recount.json", recount_obj)
    d = recount_obj["decks"]

    # ------------------------------------------------ Owner-Akzeptanz ------
    owner = f"""# Owner-Akzeptanz — pilot-frisch / diagnostischer Pilot (2026-12-12)

Status: `ACCEPTED_DIAGNOSTIC_ONLY` — dokumentiert {NOW} (UTC) durch
Lane EVIDENCE auf Basis der Parent-Uebergabe vom 2026-12-12.

## Akzeptierter Wortlaut der Sache (Parent-Uebergabe, Owner 2026-12-12)

Owner akzeptiert **pilot-frisch rater-blind**: wellen-exponiert, Rater
blind zu frueheren Einzelurteilen, **keine absolute Unberuehrtheit**.
Owner akzeptiert einen **diagnostischen Pilot ohne Human-Holdout**.
**KEINE Produktionsfreigabe, KEINE Kalibrierung.**

Hinweis zur Belegform: In den Basis-Dateien dieser Lane liegt kein
woertliches Owner-Zitat; die Akzeptanz ist ueber die Parent-Uebergabe
belegt. Empfehlung an Parent: exakten Wortlaut extern festhalten
(Repo-Issue-Kommentar, Vorlage in `freeze-manifest-external-comment.md`)
und hierauf verweisen. Bis dahin gilt dieser Nachweis als
parent-uebermittelte Owner-Akzeptanz, nicht als Zitat.

## Scope (eingefroren, Freeze-Punkte 1+12)

- Erlaubter Claim ausschliesslich: „pilot-frisch, wellen-exponiert,
  rater-blind zu Wellenwerten" (`04-pilot-frisch-grenze.md`).
- Verboten: „unberuehrt", „vertragsfrisch", Kalibrierungs-/Validitaets-
  behauptung, Tischmessung, `FULL_RELEASE_PASS`, Import/Promotion/
  Produktion.
- G12 (Human-Holdout) bleibt `NOT_ESTABLISHED`; maximal erreichbar ist
  Pilot-Reliabilitaets-Diagnostik unter den eingefrorenen Kappen.
- Keine nachtraegliche Umdeklarierung des Ergebnisses.
"""
    write("owner-acceptance.md", owner)

    # ------------------------------------------------ Ankerkriterien -------
    anchor = """# Ankerkriterien Pilot-V3 — final (Freeze-Punkt 9)

Status: `CRITERIA_FROZEN_HASHED` — Auswahl erst Stage 2 aus dem
Restpool, disjunkt zu Preflight/Pilot/Task-Karten, deckuebergreifend.
Kriterienfilter vor SHA-Ordnung (DRAW-SPEC). Keine Wellenwerte, keine
Soll-Scores, keine Nutzung, kein Preis als Auswahlgrund. Labels nie in
Rater-Pakete; Anker blind im Pilot-Kartenpaket (60), kein Pilot-Nenner.

## Schwach (6 je Deck) — Kriterien-Codes

- `W1_NO_REPEATABLE_ADVANTAGE`: Oracle-Text ohne wiederholbaren Vorteil
  im Deckplan.
- `W2_ONE_SHOT_NARROW`: nur einmaliger, eng bedingter Effekt ohne
  Karten-/Mana-/Board-Vorteil.
- `W3_OFTEN_EMPTY`: Effekt laeuft im Referenzkontext regelmaessig ins
  Leere.
- `W4_NO_ENGINE`: keine relevante Keyword-/Trigger-Engine.
Mindestens ein W-Code je schwachem Anker, Mechanismus-Begruendung im
Auswahl-Log (ohne Score).

## Stark (6 je Deck) — Kriterien-Codes

- `S1_TAM_WALKER_ENGINE` (TAM): wiederholbarer Walker-Wert bzw.
  Loyalty-Engine.
- `S2_TAM_RAMP_ADVANTAGE` (TAM): Ramp plus Advantage in einer Karte.
- `S3_CHULANE_LANDFALL_REPLAY` (Chulane): Landfall- bzw.
  Kreaturen-Wiederholung.
- `S4_CHULANE_RAMP_ADVANTAGE` (Chulane): Ramp-plus-Advantage-Engine.
- `S5_SELF_CONTAINED`: jeweils ohne Zusatzkarte funktionsfaehig
  (Pflicht fuer jeden starken Anker zusaetzlich zu S1-S4).

## Auswahl-Log-Format (Stage 2, vor Dispatch zu hashen)

Je Anker genau: `oracle_id, deck, label(weak|strong), criteria_codes[],
selector, checker, timestamp_utc` — **kein Score-Feld**. Log plus diese
Kriterien werden vor Dispatch gehasht; Audit attestiert, dass keine
Score-Liste im Log steht (Phase A/B). Diese Datei ist der
Kriterien-Nachweis; ihr SHA-256 steht im Evidence-Index. Externe
Festhaltung des Hashs: Vorlage `freeze-manifest-external-comment.md`
(noch nicht gepostet).
"""
    write("anchor-criteria.md", anchor)

    # ------------------------------------------------ Tasks ----------------
    tasks = build_tasks()
    tasks["anchors"] = {
        "criteria_file": "anchor-criteria.md",
        "criteria_sha256": sha_bytes(anchor.encode()),
        "selection_log_sha256": None,
        "per_deck": {"weak": 6, "strong": 6},
        "note": "Auswahl-Log erst Stage 2; Labels nie in Pakete."}
    write_json("tasks-key.json", tasks)
    task_errors = fp.validate_tasks_key(tasks)
    n_tasks = sum(len(v) for deck in tasks["decks"].values()
                  for v in deck.values())
    attest = f"""# Tasks-Attestierung — Vorbereitung (NICHT attestiert)

Status: `AUTHORED_NOT_ATTESTED`. Autoriert {NOW} durch Lane EVIDENCE
(Koordinator-Seite), {n_tasks} Aufgaben: Preflight je Deck 6 Mechanik /
8 Paare (4 gerichtet L/R 2/2, 2 TIE, 2 OPEN), Pilot je Deck 12
Mechanik / 24 Paare (12 gerichtet L/R 6/6, 6 TIE, 6 OPEN), Chulane 12
Edges (6/8 Spieler). Design = TASK_DESIGN der Freeze-Pipeline.

Maschinelle Pruefung `validate_tasks_key` auf `tasks-key.json`:
Fehler = {task_errors} — erwartet genau `TASKS_NOT_ATTESTED`, alles
andere (Zaehlungen, Balance, Dominanz-Flag, a_side identisch,
Expected/Spec-Schluessel, keine Platzhalter) ist damit geprueft.

## Was unabhaengige Attestierung noch braucht (Blocker bleibt offen)

1. Frische Audit-Sitzung (nicht Autor, danach kein Rater in diesem
   Pilot) prueft inhaltlich: strikte Dominanz jedes gerichteten Paars,
   TIE-Gleichheit, OPEN als echter Tradeoff, Mechanik-/Edge-Expected
   gegen die in den Fragen stehenden Fakten, keine V1/V2-Aufgaben,
   keine Scores/echten Karten-IDs in Fragen.
2. Aufgaben sind faktvollstaendige Szenarien ohne echte Karten; falls
   der Attestierer echte Karten verlangt, ersetzen + neu hashen +
   erneut attestieren (kein stiller Austausch).
3. Erst danach `attested_by` + `attestation_sha256` in
   `tasks-key.json` setzen, Hash ins Freeze-Manifest-Update und in den
   externen Kommentar binden. Selbst-Attestierung durch diese Lane ist
   ausdruecklich keine unabhaengige Attestierung.
"""
    write("tasks-attestation-checklist.md", attest)

    # ------------------------------------------------ External Audit -------
    freeze_manifest_sha = sha_file(FREEZE / "freeze/freeze-manifest.json")
    top_manifest_sha = sha_file(FREEZE / "MANIFEST.sha256")
    audit = f"""# External Audit Phase A — Nachweisbindung (2026-12-12)

## Was ChatGPT-Audit laut Parent-Uebergabe bestaetigt hat

- Merge von PR #2317 (Freeze-Paket gemergt).
- 62/62 Hashes des Freeze-Pakets.
- 87/87 Tests der Validator-Suite.
- 57 Sitzungen (korrigierte Zaehlung statt 63).

Belegform: Parent-Uebergabe vom 2026-12-12; in den Basis-Dateien dieser
Lane liegt kein ChatGPT-Auditbericht und keine Erwaehnung von #2317.
Diese Lane hat die drei messbaren Punkte selbst reproduziert (siehe
unten), den Merge selbst nicht geprueft (kein Repo-Zugriff in dieser
Lane).

## Eigene Reproduktion dieser Lane ({NOW} UTC)

- `sha256sum -c v2-freeze-2026-12-12/MANIFEST.sha256` ab
  `~/workspace/projects`: **62/62 OK**.
- Validator-Suite `validator/tech`: **87 Tests OK**
  (`PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests`).
- Freeze-Pipeline `--self-test`: OK, Sitzungen 57 (Preflight 24, Pilot
  33; je Familie 19), Draw-Guard verweigert ohne Blocker-Nachweise.

## Was Phase A damit NICHT abdeckt (Blocker ehrlich offen)

Phase A nach Pilot-V3-Plan = Plan/Freeze/**Tasks-Attestierung** vor
Ziehung. Die Tasks in `tasks-key.json` und die neuen Hashes dieses
Evidence-Pakets (Registry, Ankerkriterien, Owner-Nachweis) sind von
ChatGPT noch nicht geprueft. `external_audit_phase_a_pass` bleibt daher
**offen**, bis eine frische externe Audit-Sitzung dieses Paket inkl.
Tasks attestiert und ohne offenen Blocker dokumentiert ist.
"""
    write("external-audit-phase-a.md", audit)

    # ------------------------------------------------ Externer Kommentar ---
    comment = f"""# Vorlage: externer Freeze-Manifest-Kommentar (NICHT gepostet)

An Parent: Diesen Text als Repo-Issue-Kommentar posten (Ziel-Issue
waehlt Parent), danach Kommentar-URL + Evidence-Index-SHA hier
nachtragen lassen. Diese Lane hat nichts gepostet.
`freeze_manifest_sha_recorded_externally` bleibt bis zum Posten offen.

--- Kommentartext ab hier ---

V2 Pilot-V3 Freeze/Evidence — Hash-Festhaltung (2026-12-12, NOT_DRAWN)

- Freeze-Manifest (`v2-freeze-2026-12-12/freeze/freeze-manifest.json`)
  SHA-256: `{freeze_manifest_sha}`
- Freeze-Paket-Manifest (`v2-freeze-2026-12-12/MANIFEST.sha256`, 62
  Eintraege) SHA-256: `{top_manifest_sha}`
- Owner-Akzeptanz pilot-frisch rater-blind, diagnostischer Pilot ohne
  Human-Holdout, keine Produktionsfreigabe/Kalibrierung:
  `owner-acceptance.md` SHA-256: `{sha_bytes(owner.encode())}`
- Registry-Recount: TAM Kandidaten {d['tam']['candidates_pending']},
  eligible {d['tam']['eligible_total']}; Chulane Kandidaten
  {d['chulane']['candidates_pending']}, eligible
  {d['chulane']['eligible_total']}; Registry-Datei SHA-256:
  `{sha_bytes(reg_text.encode())}`
- Ankerkriterien SHA-256: `{sha_bytes(anchor.encode())}`
- Tasks (autoriert, Attestierung ausstehend) SHA-256: siehe
  Evidence-Index (Parent traegt Index-SHA beim Posten ein):
  `EVIDENCE_INDEX_SHA256_HIER_EINTRAGEN`

Status: keine Ziehung, kein Seed gelesen, RELEASE BLOCKED,
Kalibrierung NOT_ESTABLISHED.
"""
    write("freeze-manifest-external-comment.md", comment)

    # ------------------------------------------------ Index + Report -------
    files = ["owner-acceptance.md", "registry.jsonl",
             "registry-recount.json", "anchor-criteria.md",
             "tasks-key.json", "tasks-attestation-checklist.md",
             "external-audit-phase-a.md",
             "freeze-manifest-external-comment.md",
             "tools/build_evidence.py", "tools/tasks_data.py"]
    hashes = {f: sha_file(OUT / f) for f in files}
    blockers = {
        "owner_pilot_fresh_acceptance": {
            "status": "CLOSED",
            "evidence": "owner-acceptance.md",
            "sha256": hashes["owner-acceptance.md"],
            "note": "Parent-uebermittelte Owner-Akzeptanz 2026-12-12, "
                    "diagnostisch ohne Human-Holdout, keine Produktion/"
                    "Kalibrierung; woertliches Zitat extern festzuhalten "
                    "empfohlen."},
        "tasks_attested": {
            "status": "OPEN",
            "evidence": "tasks-key.json",
            "sha256": hashes["tasks-key.json"],
            "note": f"{n_tasks} Aufgaben autoriert, validate_tasks_key "
                    f"Fehler={task_errors}; unabhaengige Attestierung "
                    "ausstehend (tasks-attestation-checklist.md)."},
        "registry_recount_hashed": {
            "status": "CLOSED",
            "evidence": "registry-recount.json + registry.jsonl",
            "sha256": hashes["registry-recount.json"],
            "registry_sha256": hashes["registry.jsonl"],
            "note": "Aus Kandidatendaten nachgerechnet, Quellen "
                    "hash-gebunden, keine Scores."},
        "anchor_criteria_hashed": {
            "status": "CLOSED",
            "evidence": "anchor-criteria.md",
            "sha256": hashes["anchor-criteria.md"],
            "note": "Kriterien final + gehasht; externe Festhaltung des "
                    "Hashs laeuft ueber den vorbereiteten Kommentar "
                    "(siehe freeze_manifest_sha_recorded_externally)."},
        "external_audit_phase_a_pass": {
            "status": "OPEN",
            "evidence": "external-audit-phase-a.md",
            "sha256": hashes["external-audit-phase-a.md"],
            "note": "ChatGPT bestaetigte laut Parent Merge #2317, 62/62, "
                    "87/87, 57 (hier reproduziert ausser Merge); Tasks/"
                    "Evidence-Hashes noch nicht extern attestiert."},
        "freeze_manifest_sha_recorded_externally": {
            "status": "OPEN",
            "evidence": "freeze-manifest-external-comment.md",
            "sha256": hashes["freeze-manifest-external-comment.md"],
            "freeze_manifest_sha256": freeze_manifest_sha,
            "note": "Kommentar nur vorbereitet, nicht gepostet; Parent "
                    "postet und traegt Index-SHA + URL nach."},
    }
    index = {"schema": "PILOT_V3_EVIDENCE_INDEX", "generated_utc": NOW,
             "status": "NOT_DRAWN", "seed_read": False,
             "draw_blockers": blockers,
             "files_sha256": hashes,
             "recount_summary": {
                 deck: {k: d[deck][k] for k in (
                     "candidates_pending", "eligible_total",
                     "eligible_pool_by_stratum_frozen_priority",
                     "stratum_minimum_15_met", "wave_exposed_eligible",
                     "pilot_union_ids", "excluded_disposition",
                     "unresolved_finder_rows_no_oracle_id")}
                 for deck in DECKS},
             "cross_deck_overlap": recount_obj["cross_deck_overlap"]}
    write_json("evidence-index.json", index)

    def pool_str(deck):
        p = d[deck]["eligible_pool_by_stratum_frozen_priority"]
        return (f"land {p['land']}, typical {p['typical']}, complex "
                f"{p['complex']}, other {p['other']}")

    report = f"""# Lane EVIDENCE — Draw-Blocker-Nachweise Pilot-V3 (2026-12-12)

Status: `NOT_DRAWN` — keine Ziehung, kein Seed gelesen/geoeffnet, keine
Scores in Outputs, keine Rater-Dateien. Erzeugt {NOW} UTC.
RELEASE BLOCKED, Kalibrierung `NOT_ESTABLISHED` unveraendert.

## Registry-/Pool-Recount (selbst nachgerechnet)

Quelle: Kandidaten-Ledger + Wellen-Paket-Fakten + V1/V2-Pilot-IDs +
Wellen-Archiv nur fuer `wave_exposed` (Details + Hashes:
`registry-recount.json`, Registry: `registry.jsonl`).

| Deck | Ledger | Kandidaten (PENDING) | EXCLUDED | Finder unaufgeloest | Pilot-Union | Eligible | Pool je Schicht (Land>complex>typical>other) | wave_exposed eligible |
|---|---:|---:|---:|---:|---:|---:|---|---:|
| TAM | {d['tam']['ledger_rows']} | {d['tam']['candidates_pending']} | {d['tam']['excluded_disposition']} | {d['tam']['unresolved_finder_rows_no_oracle_id']} | {d['tam']['pilot_union_ids']} | {d['tam']['eligible_total']} | {pool_str('tam')} | {d['tam']['wave_exposed_eligible']} |
| Chulane | {d['chulane']['ledger_rows']} | {d['chulane']['candidates_pending']} | {d['chulane']['excluded_disposition']} | {d['chulane']['unresolved_finder_rows_no_oracle_id']} | {d['chulane']['pilot_union_ids']} | {d['chulane']['eligible_total']} | {pool_str('chulane')} | {d['chulane']['wave_exposed_eligible']} |

- V1- und V2-Pilot-ID-Mengen je Deck identisch
  (TAM {d['tam']['pilot_sets_identical']},
  Chulane {d['chulane']['pilot_sets_identical']}), Union 48/Deck,
  alle in PENDING enthalten und ausgeschlossen.
- Mindestpool 15/Schicht (Preflight 3 + Pilot 12): TAM
  {d['tam']['stratum_minimum_15_met']}, Chulane
  {d['chulane']['stratum_minimum_15_met']} — jede Schicht weit
  darueber; Anker-Reserve (12/Deck disjunkt aus Restpool) unkritisch.
- Deckuebergreifende ID-Ueberlappung: Ledger
  {recount_obj['cross_deck_overlap']['ledger_ids']}, eligible
  {recount_obj['cross_deck_overlap']['eligible_ids']} (Draw entfernt
  gezogene IDs global, DRAW-SPEC).
- Wellen-Status: TAM {d['tam']['wave_status_counts']}, Chulane
  {d['chulane']['wave_status_counts']} — eligible Pool praktisch
  vollstaendig wellen-exponiert, wie in der pilot-frisch-Grenze
  dokumentiert.
- Schicht-Prioritaets-Diskrepanz ehrlich ausgewiesen: eingefroren
  Land>complex>typical>other; altes prepare.py complex vor land
  (reproduziert coverage.json exakt: TAM
  {d['tam']['prepare_order_matches_coverage']}, Chulane
  {d['chulane']['prepare_order_matches_coverage']}).

## Blocker-Status

| Blocker | Status | Nachweis |
|---|---|---|
| owner_pilot_fresh_acceptance | CLOSED | `owner-acceptance.md` (Parent-uebermittelt; Zitat extern empfohlen) |
| tasks_attested | **OPEN** | {n_tasks} Tasks autoriert (`tasks-key.json`), Validator-Fehler {task_errors}; unabhaengige Attestierung ausstehend |
| registry_recount_hashed | CLOSED | `registry-recount.json` + `registry.jsonl` |
| anchor_criteria_hashed | CLOSED | `anchor-criteria.md` (externe Hash-Festhaltung via Kommentar offen) |
| external_audit_phase_a_pass | **OPEN** | ChatGPT: Merge #2317/62/62/87/87/57 laut Parent, hier reproduziert ausser Merge; Tasks/Evidence noch nicht extern attestiert |
| freeze_manifest_sha_recorded_externally | **OPEN** | Kommentar vorbereitet (`freeze-manifest-external-comment.md`), nicht gepostet |

## Naechste Schritte (Parent/externe Sitzung)

1. Frische externe Audit-Sitzung: Tasks attestieren + Evidence-Paket
   Phase-A pruefen (danach kein Rater).
2. Parent postet externen Kommentar (Index-SHA eintragen), URL
   festhalten; exakten Owner-Wortlaut mit festhalten.
3. Erst wenn alle 6 Blocker geschlossen: Stage-1-Preflight nach
   DRAW-SPEC. Bis dahin verweigert der Draw-Guard korrekt.
"""
    write("REPORT.md", report)

    # ------------------------------------------------ Manifest + ZIP -------
    manifest_files = files + ["evidence-index.json", "REPORT.md"]
    manifest = "".join(f"{sha_file(OUT / f)}  {f}\n"
                       for f in sorted(manifest_files))
    write("MANIFEST.sha256", manifest)
    zip_path = OUT / "v2-draw-evidence-2026-12-12.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(manifest_files + ["MANIFEST.sha256"]):
            z.write(OUT / f, arcname=f"evidence/{f}")
    zip_sha = sha_file(zip_path)
    write("ZIP-SHA256.txt", f"{zip_sha}  {zip_path.name}\n")
    print(json.dumps({"zip": str(zip_path), "zip_sha256": zip_sha,
                      "task_errors": task_errors,
                      "decks": {k: {kk: d[k][kk] for kk in (
                          "candidates_pending", "eligible_total",
                          "eligible_pool_by_stratum_frozen_priority",
                          "wave_exposed_eligible")}
                          for k in DECKS},
                      "overlap": recount_obj["cross_deck_overlap"]},
                     indent=2))


if __name__ == "__main__":
    main()
