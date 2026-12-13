# Bewertungsmodell V2 — Technik (Aufgabe C)

Kanonische, pfadunabhängige V2-Toolchain in reinem Python (stdlib, ≥ 3.10).
Behebt die technischen V1-Befunde aus `../input/01-Auditbericht.md`: freie
`basis`-Zitate, untypisierte Mechanik-/Edge-Antworten, PASS-Labels ohne
Key-Abgleich, Retest ohne Zeitnachweis, Familien-Aliase, doppelte Sitzungen,
kaputte Manifest-/Receipt-Bindung und das nicht selbst getestete
Auslieferungslayout. Formatvertrag: [SCHEMA.md](SCHEMA.md). Kein Push, keine
Produktionsfreigabe — ein Gate-PASS bleibt `BLOCKED_MANUAL_RELEASE_REVIEW`.

## Bestandteile

| Datei | Zweck |
|---|---|
| `v2core.py` | Strikte JSON-/Typ-Primitiven, Issue-Modell (alle Fehler, mit IDs), typed Vektoren, kanonisches Hashing |
| `validate_v2.py` | Schema- + Referenz-Validator für Rating-/Task-Antworten: Source-/Face-/Field-/Fact-ID + literal Span, Claim-Identität an die bewertete Karte, zwingende Modell-/Deck-/Paketart-Bindung, HOLD/EXCLUDED ohne Score, Semantik immer `NOT_RUN` |
| `evaluate_v2.py` | Evaluator: ICC(2,1), Differenzen/Band-Agreement, Retest-Zeitprüfung, Paar-Richtung/TIE getrennt, typed Key-Abgleich, Familien-Alias-Erkennung, doppelte Sitzungen, Gates fail-closed |
| `freeze_v2.py` | Freeze-Manifest erzeugen/prüfen, Receipt erzeugen/prüfen |
| `build_zip.py` | Deterministisches Paket-ZIP (sortiert, festes Datum) |
| `freeze-manifest.json` | Freeze dieses Tech-Baums (relative Pfade + SHA-256) |
| `tests/` | 87 Tests inkl. synthetischem Gate-PASS-Lauf (`tests/fixtures.py`, keine echten Ratings/Keys) |

## Benutzung

```bash
# Antworten strukturell prüfen (Exit 1 bei Issues, Report wird geschrieben).
# Die drei Erwartungswerte sind Pflicht und stammen aus dem eingefrorenen
# Vertrag/Laufplan, nie aus dem geprüften Paket; ohne sie verweigert die
# CLI den Lauf (Exit 2, kein Report, kein STRUCTURE_OK).
python3 validate_v2.py <packet.json> <raw.jsonl> \
    --expected-model-id <contract-model-id> \
    --expected-deck <tam|chulane> \
    --expected-kind <pilot|retest|pairs|mechanics|edges> \
    --out report.json

# Freeze erzeugen / prüfen
python3 freeze_v2.py create <root>
python3 freeze_v2.py verify <root> --expected-sha256 <manifest-sha256>

# Lauf auswerten + Receipt binden (Exit 0 nur bei Gate-PASS)
python3 evaluate_v2.py <run-dir> --freeze-root <root> \
    --expected-freeze-sha256 <manifest-sha256> \
    --out result.json --receipt receipt.json

# Tests — läuft aus sauber entpacktem ZIP, ohne PYTHONPATH, von jedem cwd
python3 -m unittest discover -s tests
```

Alle Pfade in Manifesten/Receipts sind relativ; Skripte finden ihre Module
über den eigenen Dateipfad, Tests über `__file__`. Outputs werden nie
überschrieben.

## Testergebnisse (echt, 2026-12-12)

`env -i PATH=/usr/bin:/bin HOME=/tmp python3 -m unittest discover -s tests`
(Python 3.12.3, ohne `PYTHONPATH`):

```
Ran 87 tests
OK
```

Aufteilung: `test_validate.py` 23, `test_binding.py` 36,
`test_evaluate.py` 20, `test_freeze.py` 6, `test_cli.py` 2 (Laufzeit
maschinenabhängig). Darunter die Negativfälle: Claim an fremde Karte
desselben Pakets / an Extra-Registry-Karte / zusätzlich zum Eigen-Claim,
HOLD-Claim an fremde Karte, doppelte Card-Quelle zur selben Oracle-ID,
konsistent falsches Modell, Paketart-/Deck-Mismatch, fehlende/ungültige
Erwartungswerte, bare CLI ohne Bindungs-Flags (Exit 2), falsches Ziel/Timing im typed
Vektor, ungültige Quelle/Face/Field/Fact-ID, nicht-literaler und zu kurzer
Span, freie `basis`-Strings, PASS-Label bei falschem Wert, fehlende/doppelte/
zusätzliche Zeilen, falsche Modellversion, Score bei HOLD/EXCLUDED,
Edge-String statt Objekt (V1 E01–E12), Typkonversionen (`"50"`, `50.0`,
`true`), doppelte JSON-Keys, TIE-only-Strategie, A/B-Kodierungsinversion,
Retest parallel/ohne Zeitbeleg, doppelte Sitzung, Alias-Familie
(Claude≠zweite Familie neben Anthropic), Single-Family, Hash-Bruch,
Pfad-Escape, fehlender Rater, strenge Default-Gates gegen kleinen Pilot,
Selbst-Audit, kaputtes Manifest (geändert/fehlend/extra/Digest/Duplikat/
unsicherer Pfad), Receipt-Manipulation und -Bindung an Rohhashes, CLI aus
fremdem cwd inkl. Überschreib-Verweigerung.

Zusätzlich wurde aus diesem Baum per `build_zip.py` ein ZIP in ein leeres
`/tmp`-Verzeichnis gebaut, sauber entpackt und dort die Testsuite ohne
`PYTHONPATH` (87/87) sowie `freeze_v2.py verify` (`FREEZE_OK`) erneut
ausgeführt (Lane A, 2026-12-12; Details im Lane-Bericht). Das ZIP selbst
ist nicht Teil des Baums und wird beim endgültigen Freeze neu gebaut.

## Grenzen

- Die Toolchain prüft Struktur, Referenzbindung, Provenienz und Gates; die
  fachliche Richtigkeit freier Begründungen bleibt der menschlichen
  Semantik-Adjudikation (Audit-Labels werden gegen den typed Key und auf
  Vollständigkeit geprüft, nicht geglaubt).
- Familien-Evidenz und Sitzungs-Isolation werden auf Vorhandensein und
  Konsistenz geprüft, nicht unabhängig verifiziert; ohne Nachweis zählt eine
  Familie nicht.
- Synthetische Fixtures belegen die Mechanik, keine Kalibrierung und keine
  fachliche Validität des Bewertungsmodells.
