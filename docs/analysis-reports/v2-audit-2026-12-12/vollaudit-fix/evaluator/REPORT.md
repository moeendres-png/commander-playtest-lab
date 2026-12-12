# REPORT — Lane B Evaluator/Draw F16–F20 + einheitlicher Freeze (2026-12-12)

Basis gelesen: `v2-freeze-2026-12-12/` (Freeze/Validator/Semantik),
`v2-draw-2026-12-12/` (Tech-Guard/Evidence), Vollaudit-Zip
(`REPORT.md`/`adversarial.json`, F16–F20 + D01/H01). Geschrieben nur in
`v2-vollaudit-fix-2026-12-12/evaluator/`.
**Kein echter Draw, kein echter Seed, keine Scoreänderung, kein
Phase-A-PASS. Alle 6 Draw-Blocker bleiben offen (0/6 Receipts).**

## Befund zur Basis (eigene Verifikation)
- Draw-Tech hatte bereits einen Evidence-Guard, aber Detail-Hashes waren
  nur über optionales `subject_path` an Dateien gebunden (REPORT dort:
  ehrlich benannt) → F16 nicht vollständig geschlossen.
- Evaluator (874 Zeilen, Legacy-Vertrag) lehnte den eingefrorenen Vertrag
  mit 10 `BAD_CONTRACT`-Feldern ab (F17, adversarial.json reproduziert
  gelesen), externer Hash optional (F18), Schwellen per Run-Contract
  senkbar (F19), kein G_hol-/Anker-Gate (F20).
- Zwei getrennte Freeze-Manifeste (Lane C `8a2b9152…`, Validator
  `8f791c57…`/Digest `662171e2…`) banden verschiedene Validator-Stände
  (H01).

## Fixes
| ID | Fix | Nachweis (Test) |
|---|---|---|
| F16 | Guard v2: 6/6 Receipts Pflicht, je Blocker Pflicht-Subjektdatei (`subject_path`+`subject_sha256` gegen Bytes), exakte Detail-Allowlist, Subjekt = gebundene Freeze-Komponente, Audit-Aussteller ≠ alle anderen, Booleans harter Stopp, F15 (leer = 6 Blocker) erhalten | 9 Guard-Tests: Boolean, leer, 6/6 ok, 5/6, Subjekt fehlt/Hash falsch/nicht Komponente, Selbstattestierung, falsche Freeze-Bindung |
| F17 | Neuer stage-aware Evaluator akzeptiert exakt `05-evaluation-contract.frozen.json` (SHA `d428f775…`, byte-identisch kopiert), preflight+pilot, Staffing/Klassifikations-Kappe/G12 | synthetische Vollgrößen-Runs beider Stages PASS, Klassifikation = Cap, Release BLOCKED |
| F18 | `expected_freeze_sha256` Pflicht (API + CLI `required=True`); fehlend/falsch ⇒ `gate_pass=false` | Test None/""/Null-Hash |
| F19 | Schwellen nur aus hash-gebundener Vertragsdatei im einheitlichen Manifest; Run-Inline/Override abgelehnt; Schwellenänderung ⇒ Komponenten-Hash-Mismatch + neuer Manifest-Hash | Drift-Test (icc 0, Familien 0, Undetermined erlaubt) + Inline-Test |
| F20 | Kein PASS ohne G_hol (preflight 6, pilot 24/Deck/Rater = 72 Zeilen/Deck, eigene Session nach Hauptlauf, ID-Teilmenge Nenner) und ohne Anker (12/Deck, 6 weak/6 strong, selector≠checker, im 60er-Paket, Nenner 48) | G_hol fehlt/gekürzt, Anker fehlt ⇒ kein PASS; Nenner/G_hol/Anker-Zahlen assertiert |
| D01 | Zweistufiger Draw-Builder, nur synthetisch (nicht-synthetischer Pool/Seed wird verweigert): Stage 1 12/Deck nur 6/6 Guard + Commitment; Stage 2 48+12 Anker+12 Retest/Deck nur mit Stage-1-Receipt + gebundenem Preflight-PASS + Guard; atomar/einmalig, disjunkt, Ersatz nur Reserve, Leak-Check | 7 Builder-Tests inkl. Commitment-Bruch, Wiederholung, Fremd-Ersatz, Stage-2 ohne PASS |
| H01 | Einheitliches Manifest: 17 Komponenten (Validator/Core/Freeze/Schema, Evaluator, Guard, Builder, Freeze-Tool, Vertrag, Regeln, 7 Evidence-Dateien) mit SHA+Bytes+Status in EINEM Manifest | Verify ok; Komponenten-Tamper erkannt |

Zusätzlich: Familien zählen nur exakt Staffing A=Anthropic/B=OpenAI/
C=Google mit passendem Modell-Label; erfunden/konfliktierend = 0
(F13/F14-Anteil Evaluator, getestet).

## Zahlen
- Einheitliches Freeze-Manifest SHA-256:
  `e97ce86b20337ebc1017029a828478a55d19d0de21261acc5f38f520be7d1d69`
  (17 Komponenten, `sample_state: NOT_DRAWN`, `seed_read: false`,
  6/6 Blocker offen). **Extern noch nicht aufgezeichnet** — das ist
  selbst Blocker 6 und darf nicht selbst gesetzt werden.
- Vertrag `d428f775…` (1.746 B), Validator `dd98684f…` (44.196 B,
  byte-identisch Basis), Evaluator `d3e859c3…`, Guard `0a8873e0…`,
  Builder `c5cc6ff5…`, Regeln `dc820417…` (as-is; S-A01–09-Korrekturen
  sind Semantik-Lane, Status im Manifest ehrlich markiert).
- Synthetik-Pilot: Nenner 48/Deck, Triaden 48, G_hol 72 Zeilen/Deck,
  Anker-Median weak 35 / strong 70, Paare gerichtet 36/36, TIE 18/18.
  Preflight: Triaden 12, Mechanik 18/18, G_hol 18 Zeilen/Deck.
- Tests: **27/27 OK** im Paket und aus entpacktem ZIP (`env -i`,
  leeres HOME, kein PYTHONPATH; `sha256sum -c MANIFEST.sha256` OK).
  ZIP-SHA steht in der Übergabe (Zirkularität vermieden).

## Ehrliche Grenzen / offene Punkte
- Guard verifiziert Form/Hash/Bindung/Unabhängigkeit der Aussteller-
  Strings, nicht reale Wahrheit; keine Signaturen. Aussteller müssen
  alle sechs verschieden sein (Designentscheidung, fail-closed; falls
  Koordinator zwei Rollen real vereint, vor Freeze anzupassen).
- Evidence-Komponenten sind Dateien, keine Receipts: Tasks un-attestiert,
  externes Audit = FAIL-Dokument, externe Aufzeichnung nicht gepostet.
  Guard meldet ohne Receipts alle 6 Blocker — gewollt.
- Anker-Gate prüft Vollständigkeit/Disjunktheit/Balance; ein
  Score-Trennungs-Schwellenwert steht nicht im Vertrag und wurde nicht
  erfunden (Median wird nur berichtet). Ebenso G_hol: Vollständigkeit/
  Unabhängigkeit als Gate, keine erfundene Übereinstimmungsschwelle.
- Preflight-Paar-Design 4 gerichtet/2 TIE/2 OPEN aus Freeze-Punkt 8
  übernommen (Vertrag nennt nur 8/Deck) — vor echtem Freeze bestätigen.
- Regeln-Komponente bindet den Semantik-Stand vor S-A-Korrekturen;
  nach Korrektur neues Manifest + neue externe Aufzeichnung nötig.
- Builder kann strukturell keinen echten Draw ausführen; echter
  Draw-Pfad bleibt nach 6/6 + externem PASS separat zu bauen/prüfen.
