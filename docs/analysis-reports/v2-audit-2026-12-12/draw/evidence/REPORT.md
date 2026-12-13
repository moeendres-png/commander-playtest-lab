# Lane EVIDENCE — Draw-Blocker-Nachweise Pilot-V3 (2026-12-12)

Status: `NOT_DRAWN` — keine Ziehung, kein Seed gelesen/geoeffnet, keine
Scores in Outputs, keine Rater-Dateien. Erzeugt 2026-12-12T15:42:21Z UTC.
RELEASE BLOCKED, Kalibrierung `NOT_ESTABLISHED` unveraendert.

## Registry-/Pool-Recount (selbst nachgerechnet)

Quelle: Kandidaten-Ledger + Wellen-Paket-Fakten + V1/V2-Pilot-IDs +
Wellen-Archiv nur fuer `wave_exposed` (Details + Hashes:
`registry-recount.json`, Registry: `registry.jsonl`).

| Deck | Ledger | Kandidaten (PENDING) | EXCLUDED | Finder unaufgeloest | Pilot-Union | Eligible | Pool je Schicht (Land>complex>typical>other) | wave_exposed eligible |
|---|---:|---:|---:|---:|---:|---:|---|---:|
| TAM | 1654 | 1649 | 5 | 140 | 48 | 1601 | land 373, typical 239, complex 57, other 932 | 1601 |
| Chulane | 6417 | 6329 | 88 | 2 | 48 | 6281 | land 473, typical 3057, complex 262, other 2489 | 6281 |

- V1- und V2-Pilot-ID-Mengen je Deck identisch
  (TAM True,
  Chulane True), Union 48/Deck,
  alle in PENDING enthalten und ausgeschlossen.
- Mindestpool 15/Schicht (Preflight 3 + Pilot 12): TAM
  True, Chulane
  True — jede Schicht weit
  darueber; Anker-Reserve (12/Deck disjunkt aus Restpool) unkritisch.
- Deckuebergreifende ID-Ueberlappung: Ledger
  822, eligible
  798 (Draw entfernt
  gezogene IDs global, DRAW-SPEC).
- Wellen-Status: TAM {'RATED': 1647, 'HOLD_RULES': 2}, Chulane
  {'RATED': 6324, 'HOLD_RULES': 5} — eligible Pool praktisch
  vollstaendig wellen-exponiert, wie in der pilot-frisch-Grenze
  dokumentiert.
- Schicht-Prioritaets-Diskrepanz ehrlich ausgewiesen: eingefroren
  Land>complex>typical>other; altes prepare.py complex vor land
  (reproduziert coverage.json exakt: TAM
  True, Chulane
  True).

## Blocker-Status

| Blocker | Status | Nachweis |
|---|---|---|
| owner_pilot_fresh_acceptance | CLOSED | `owner-acceptance.md` (Parent-uebermittelt; Zitat extern empfohlen) |
| tasks_attested | **OPEN** | 112 Tasks autoriert (`tasks-key.json`), Validator-Fehler ['TASKS_NOT_ATTESTED']; unabhaengige Attestierung ausstehend |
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
