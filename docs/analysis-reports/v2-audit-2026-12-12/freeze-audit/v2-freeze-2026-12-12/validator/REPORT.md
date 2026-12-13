# Lane A — V2-Validatorlücken R1/R2 geschlossen (2026-12-12)

Status: Kandidatenbaum fertig, selbst getestet. Keine Scorekorrektur, keine
Pilotziehung, keine Originale geändert (Hash-Nachweis unten), nur
synthetische Fixtures. Semantik bleibt `NOT_RUN`; `STRUCTURE_OK` ist kein
Gate-/Freigabe-PASS.

Basis: `~/workspace/projects/v2-gesamtbestand-audit-2026-12-12/strict-pipeline.md`
§6 (R1 Claim-Identität, R2 Modell-/Art-Bindung) und
`~/workspace/projects/bewertungsmodell-v2-2026-12-12/tech/`
(`validate_v2.py` original SHA-256
`b101d493eaf2829542f24dbf493f17fa078f36396132149b0c5ab7acf4cbd9f7`).
Ablage: `~/workspace/projects/v2-freeze-2026-12-12/validator/` mit
vollständigem gepatchtem Tech-Baum in `tech/` (Diff gegen Original =
genau die unten gelisteten Dateien), diesem Bericht und
`MANIFEST.sha256`.

## Vorher (selbst reproduziert, Original-Kopie in /tmp)

| Fall | Original |
|---|---|
| Claim an andere Karte desselben Pakets | akzeptiert, 0 Issues |
| Claim an Extra-Registry-Karte ausserhalb `cards[]` | akzeptiert, 0 Issues |
| Eigen-Claim + Fremd-Claim als zweiter Claim | akzeptiert, 0 Issues |
| Paket+Zeilen konsistent `WRONG-MODEL-V2`, ohne Erwartung | akzeptiert, 0 Issues |
| `packet_kind=retest` ohne Erwartung | akzeptiert, 0 Issues |
| Bare CLI, falsches Modell + falsche Art | Exit 0, `STRUCTURE_OK`, 0 Issues |
| Mitgelieferte Suite | 51/51 OK |

## Fix

### R1 — Claims an die bewertete Kartenidentität

- In Rating-Zeilen muss **jeder** Claim an eine `kind="card"`-Quelle die
  bewertete Karte selbst zitieren (`source.oracle_id == row.oracle_id`),
  sonst `CLAIM_CARD_MISMATCH` (REFERENCE, je Claim). Das ist bewusst
  strenger als die Mindestempfehlung „≥1 Eigen-Claim“: ein Eigen-Claim
  wäscht zusätzliche Fremd-Evidenz nicht rein.
- RATED verlangt zusätzlich ≥1 Eigen-Card-Claim, sonst
  `NO_CARD_EVIDENCE` (Code unverändert, Meldung präzisiert).
  Commander-/Guide-/Regelfakt-Claims bleiben als Zusatzevidenz erlaubt,
  nie als Ersatz (alle drei Varianten + leer getestet).
- HOLD/EXCLUDED: vorhandene Card-Claims müssen die eigene Karte
  zitieren; `claims=[]` bleibt erlaubt — R3 (HOLD-Evidenzpflicht) ist
  damit **nicht** still entschieden, bleibt Vertragsentscheidung.
- Zweite Card-Quelle zur selben Oracle-ID (ggf. mit anderem Text) ist
  `DUPLICATE_CARD_SOURCE` und wird nicht registriert; umetikettierte
  Source-Kinds (Commander als `card`, eigene Karte als `commander`)
  erzeugen keine Eigen-Evidenz.
- Task-Antworten (pairs/mechanics/edges) sind von der Identitätsbindung
  ausgenommen: das Paket-Schema trägt keine bewertete Kartenidentität
  (Pair-Claims dürfen beide Vergleichskarten zitieren). Modell-/Deck-/
  Art-Bindung gilt dort trotzdem.

### R2 — Modell-/Deck-/Paketart-Bindung zwingend

- Alle Einstiege (`validate_answers`, `validate_packet`,
  `validate_rating_rows`, `validate_task_rows`) verlangen
  `expected_model_id` + `expected_deck` + `expected_kind` **ohne
  Default**: Weglassen ist `TypeError`, `None`/leer/unbekannt ist
  `EXPECTED_MODEL_ID_INVALID` / `EXPECTED_DECK_INVALID` /
  `EXPECTED_KIND_INVALID` (REFERENCE, fail-closed, auch wenn der
  ungültige Erwartungswert zum ebenso ungültigen Paket „passt“).
  Abweichung: `MODEL_VERSION` / `DECK_MISMATCH` /
  `PACKET_KIND_MISMATCH`. Kein Stripping/keine Typkonversion der
  Erwartung. Direkte Zeilen-Einstiege validieren das Paket immer selbst
  mit — kein Bypass über ein caller-geliefertes Source-Index mehr.
- CLI: `--expected-model-id/--expected-deck/--expected-kind` sind
  Pflicht. Bare CLI (oder ein fehlendes Flag) = Exit 2, kein Report,
  kein `STRUCTURE_OK`. Ungültige Flag-Werte = Exit 1 mit FAIL-Report.
- Report weist `binding` (Erwartung + Paketwerte) und `binding_ok` aus;
  `STRUCTURE_OK` nur bei Schema + Referenz + Bindung.
- Die Erwartung muss aus Vertrag/Laufplan stammen, **nie aus dem
  geprüften Paket** (sonst zirkulär). Das kann Code nicht erzwingen —
  Verfahrensregel für Koordinator/CLI-Aufrufer. Modell↔Deck-Paarung ist
  nicht hartkodiert; der Vertrag friert `model_ids` je Deck ein, der
  Evaluator übergibt sie bereits (`evaluate_v2.py:449`, positional
  kompatibel, unverändert).
- Nebenbei fail-closed statt Crash: unhashbare ID-/Enum-Werte
  (z. B. `oracle_id` als Liste) und fehlende verschachtelte Felder
  (Claim ohne `text`, Quelle ohne `kind`, Face ohne `fields`) liefern
  Issues statt Traceback ohne Report.

## Nachher (selbst ausgeführt)

| Fall | Kandidat |
|---|---|
| Baseline gebunden | akzeptiert, 0 Issues, `binding_ok=true` |
| Fremde Karte / Extra-Registry-Karte | abgelehnt, `CLAIM_CARD_MISMATCH`+`NO_CARD_EVIDENCE` |
| Eigen- + Fremd-Claim | abgelehnt, `CLAIM_CARD_MISMATCH` |
| Konsistent falsches Modell, gebunden | abgelehnt, `MODEL_VERSION`, `binding_ok=false` |
| `retest` gegen Erwartung `pilot` | abgelehnt, `PACKET_KIND_MISMATCH` |
| Bare CLI | Exit 2, kein Report |
| Gebundene CLI, falsches Modell+Art | Exit 1, `FAIL`, 2 Issues, `binding_ok=false` |

Tests (Python 3.12.3, synthetische Fixtures, keine echten Ratings):

```bash
cd ~/workspace/projects/v2-freeze-2026-12-12/validator/tech
env -i PATH=/usr/bin:/bin HOME=/tmp python3 -m unittest discover -s tests
# Ran 87 tests  OK
```

Aufteilung: `test_validate.py` 23 (Bestand), `test_binding.py` **36 neu**
(inkl. SubTests: 4 Nicht-Card-Varianten, 3 HOLD-Status, 11 ungültige
Erwartungen, 3 fehlende CLI-Flags, 3 ungültige CLI-Werte),
`test_evaluate.py` 20, `test_freeze.py` 6, `test_cli.py` 2.
Alle 9 Fixture-Pakete (tam+chulane × pilot/retest/pairs/mechanics +
chulane edges) sind unter expliziter Bindung issue-frei.

Integrationsproben:

- Evaluator synthetischer Lauf: `GATE_PASS_MANUAL_RELEASE_REQUIRED`,
  `gate_pass=true`, 0 Issues (unveränderter Evaluator gegen neuen
  Validator). Mit `contract.model_ids=null` (Evaluator übergibt
  `model_id=None`): `FAIL_CLOSED`, `gate_pass=false`, 28 Issues
  (`BAD_CONTRACT` + 27× `EXPECTED_MODEL_ID_INVALID` für 12 TAM- +
  15 Chulane-Outputs), kein Crash.
- ZIP-Layout: `build_zip.py` aus Kandidatenbaum nach `/tmp`, sauber
  entpackt, dort Suite 87/87 und `freeze_v2.py verify` = `FREEZE_OK`
  (ZIP-SHA-256 der Probe
  `0e319de7322c620b795358178f89a40613beb6311e20e79158062c5b80395143`,
  ZIP selbst nicht Teil der Ablage).
- Freeze-Manifest Kandidatenbaum: 13 Einträge, Datei-SHA-256
  `8f791c5776b2c0c1919b290b1d6fa36bc56a61500da850d4524ac4b38e78df08`,
  `manifest_digest`
  `662171e2590a7d3e8bf500abf3182d353669fa044b493f482251a208fabb9d2f`,
  Verify `FREEZE_OK`. Bei jeder weiteren Tech-Änderung (andere Lanes)
  neu erzeugen.

## Dateien

Geändert gegenüber Original-Tech-Baum (SHA-256 Kandidat):

| Datei | SHA-256 |
|---|---|
| `tech/validate_v2.py` (666→851 Zeilen) | `dd98684f9b5fbd871602d4d26851bb129d881b1f10c4aea97a80569c83ebf0d7` |
| `tech/tests/test_binding.py` (neu, 541 Zeilen) | `288c29a2724c4d4b6752009d12b88b15186594d22314619a30ddc82efa526615` |
| `tech/tests/test_validate.py` (Bindung in Aufrufen) | `95039b988d6496154b96f4a0a95a3c105ada1a34422631e33e8f4b2f3092fa25` |
| `tech/tests/test_cli.py` (Pflicht-Flags) | `14329f5f7f533c57bee07cdf381b80200fc2b35d572c36180830283e91b65c9e` |
| `tech/SCHEMA.md` (Claim-Identität + Bindung) | `9806515728dcb0ed40afd0335b5ac5a33f4683f17fc78d0ba5bc4b964ec445fe` |
| `tech/README.md` (CLI/Testzahlen) | `7bb38e4b897a477bb2a4ab6b295863b74b3d00891c26446af8f04ad08e662d41` |
| `tech/freeze-manifest.json` (neu erzeugt) | `8f791c5776b2c0c1919b290b1d6fa36bc56a61500da850d4524ac4b38e78df08` |

Byte-identisch unverändert übernommen (Hash gegen Original geprüft):
`tech/v2core.py`, `tech/evaluate_v2.py`, `tech/freeze_v2.py`,
`tech/build_zip.py`, `tech/tests/fixtures.py`,
`tech/tests/test_evaluate.py`, `tech/tests/test_freeze.py`.
Originale in `bewertungsmodell-v2-2026-12-12/tech/` nach allen Läufen
per `sha256sum -c` unverändert bestätigt (10/10 OK).

Integration: `validator/tech/` kann den Original-Tech-Baum ersetzen
bzw. die 7 Dateien oben einzeln übernehmen. Breaking Changes für
Aufrufer: Library-Aufrufe ohne drei Erwartungswerte und CLI-Aufrufe
ohne drei Flags schlagen jetzt laut fehl; `check_claims` verlangt
`rated_oracle_id`/`identity_binding` als Keyword und liefert ein Dict
statt der Kind-Liste; Zeilen-Validatoren liefern Paket-Issues mit.
Paket-Builder müssen nichts ändern, ausser: keine doppelten
Card-Quellen je Oracle-ID und exakt die Schema-Felder in
Quellen/Faces/Claims/Karten/Tasks (vorher teils Crash statt Issue).

## Restgrenzen (nicht in dieser Lane entschieden)

- R3 HOLD-Evidenzpflicht und R4 Semantik-Schicht unverändert
  (`semantic_state: NOT_RUN`, generischer/falscher Claim-Text bei
  literalem Eigen-Span bleibt Struktur-OK).
- Source-Face-Text wird nicht gegen `cards[].facts` kreuzgeprüft:
  `facts` ist ein opakes, nur gehashtes Dict ohne Feld-Mapping im
  Schema. Identitätsbindung prüft `oracle_id`-Gleichheit, nicht
  Textgleichheit mit den Kartenfakten. Freeze-Entscheidung: Facts-Schema
  definieren oder Source-Hash in `cards[]` binden.
- Registry darf Card-Quellen ausserhalb `cards[]` enthalten (Retest-
  Fixture tut das); Claims darauf sind in Rating-Zeilen jetzt
  Fremd-Claims, aber die blosse Exposition zusätzlicher Quellen im
  Blindpaket ist Paket-Builder-/Freeze-Sache, hier nicht verboten.
- `normalized` kann Zeilen enthalten, wenn nur Paket-Issues vorliegen
  (z. B. Bindungsfehler); massgeblich sind `issues`/`binding_ok`,
  Evaluator-Gates scheitern an jedem Issue. `normalized` nie allein
  als Annahme lesen.
- G_hol-Format liegt ausserhalb dieses Validators; keine Aussage dazu.
- Erwartungswerte aus dem Paket zu kopieren würde die Bindung
  zirkulär machen — Verfahrensregel, siehe oben.
