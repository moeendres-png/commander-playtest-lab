# Lane B — Evaluator/Draw F16–F20 + einheitlicher Freeze (2026-12-12)

**Kein echter Draw, kein echter Seed, keine Scoreänderung, kein PASS-Claim
für Phase A.** Alle sechs Draw-Blocker bleiben offen, bis echte
Evidence-Receipts vorliegen und extern geprüft sind.

## Inhalt
- `freeze-manifest.unified.json` — EIN Manifest bindet per SHA-256:
  Validator (+Core/Freeze/Schema), Evaluator, Draw-Guard, Draw-Builder,
  Regeln (`rules/rule-facts-semantik.json`, Stand as-is; S-A-Korrekturen
  sind andere Lane), Vertrag (`contract/05-evaluation-contract.frozen.json`,
  byte-identisch zum Freeze) und alle Evidence-Komponenten
  (`evidence/`, Status `PRESENT_NOT_A_RECEIPT`). Eigene SHA = extern
  aufzuzeichnender Freeze-Hash. Prüfen: `python3 freeze_unified.py`.
- `draw_guard.py` (v2, F16): Blocker löscht nur ein `DRAW_EVIDENCE_V1`-
  Receipt mit Datei-Hash, Aussteller, Zeitstempel, Verdikt-Allowlist,
  Freeze-Bindung **und Pflicht-Subjektdatei** (`subject_path` +
  `subject_sha256` gegen echte Bytes, bei gebundenen Komponenten exakt
  Komponenten-SHA). Booleans = harter Stopp. 6/6 nötig, sonst BLOCKED.
  Audit-Aussteller von allen anderen verschieden.
- `evaluate_v2.py` (F17–F20): stage-aware (preflight/pilot) gegen den
  eingefrorenen Vertrag; Schwellen nur aus der hash-gebundenen
  Vertragsdatei (Run-Override/Inline = Ablehnung, Schwellenänderung =
  Hash-Mismatch); `--expected-freeze-sha256` Pflicht; kein PASS ohne
  separates G_hol (6 bzw. 24/Deck/Rater, eigene Session nach Hauptlauf)
  und ohne Anker (12/Deck, 6 weak/6 strong, Nenner bleibt 48);
  Familien nur exakt Staffing A/B/C; Klassifikation auf
  `classification_cap` gedeckelt, G12 `NOT_ESTABLISHED`,
  Release `BLOCKED_MANUAL_RELEASE_REVIEW`.
- `draw_builder.py` (D01, nur synthetisch): verweigert nicht-synthetische
  Pools/Seeds. Stage 1 (12/Deck, 3/Schicht) nur bei 6/6 Guard +
  Seed-Commitment; Stage 2 (48 + 12 Anker + 12 Retest/Deck) nur mit
  Stage-1-Receipt + gebundenem Preflight-PASS + erneutem Guard.
  Atomar/einmalig, deckübergreifend disjunkt, Ersatz nur aus Reserve,
  Rater-Paket ohne Labels/Seed.
- `validator/` — byte-identische Kopie des Validators mit geschlossenen
  Lücken (SHA in `REPORT.md`); `tests/` — 27 Tests inkl. synthetischer
  Vollgrößen-Fixtures.

## Run-Format (Evaluator)
`run.json`: exakt `{schema: RATING_RUN_V2_STAGE, run_id, stage,
contract_ref:{file,sha256}, key:{file,sha256}, decks:{tam|chulane:
{raters:[{rater_id,slot,family,model_name,family_evidence,
outputs:{cards,mechanics,pairs,ghol[,edges,retest]},semantic_audit}],
anchors:{file,sha256} (nur pilot), adjudication (nur bei Flags)}}}`.
Output-Eintrag exakt `{file,sha256,packet_file,packet_sha256,session_id,
started_utc,ended_utc}`; G_hol-Paket `{oracle_ids:[...]}`, G_hol-Zeilen
`{oracle_id,holistic,primary_role,reason,confidence,uncertainty}`;
Anker-Datei `{deck,anchors:[{oracle_id,label,criteria_codes,selector,
checker,timestamp_utc}]}` (selector ≠ checker, kein Score-Feld).

## Reproduktion (entpackt, ohne Workspace)
```sh
unzip v2-vollaudit-evaluator-2026-12-12.zip
cd v2-vollaudit-evaluator
python3 freeze_unified.py            # Komponenten-Hashes prüfen
mkdir -p work/tmp
TMPDIR=$PWD/work/tmp python3 -m unittest discover -s tests   # 27 Tests
python3 evaluate_v2.py <run_dir> --expected-freeze-sha256 <externer-hash> --out result.json
```
Nur Python-3-Standardbibliothek.
