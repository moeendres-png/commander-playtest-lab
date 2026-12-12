# Bericht — Blind-Rating Validator/Harness + Vergleichsvorbereitung

Stand 2026-12-12. **Lead-Werte PR #2335 nicht geöffnet** (nur
`data/main/manifest.json`-Zähler gelesen: TAM 1.649, Chulane 6.329,
gesamt 7.978; keine Zeilenwerte). **Echter Vergleich NOT_RUN.**
Pilot NOT_RUN, Produktion BLOCKED, Kalibrierung NOT_ESTABLISHED.

## Gebaut (unter `blind-rating-2026-12-12/`)

- `schema.json` — kanonisches Schema: 1 Zeile/Item, genau BR3/BR4/BR5.
- `blind_rating_validator.py` — Vollständigkeit **7.978**
  (1.649 + 6.329), **23.934 Bracket-Zellen**, Eindeutigkeit
  `(commander, oracle_id)` + Kartenname je Commander, optionale
  exakte Universum-Prüfung, UNKNOWN/HOLD-Regeln (Scores `null`, nie 0,
  Grundcode Pflicht), RATED-Vollständigkeit ohne Imputation,
  H-Nachrechnung `clip(0,100,0,45k1+0,25k2+0,30k4+0,30k3)` Toleranz
  0,51, Blindheits-Deny-Scan (Felder + Begründung inkl. „2335"),
  Provenienz + `blind_attestation`, Zellen-Summary getrennt je
  Commander × Bracket (>5 % fehlend = HOLD-Flag, keine Poolung),
  Attestierungs-Ausgabe bei VALID für die Vergleichs-Sperre.
- `harness_check.py` — synthetischer Mini-Lauf (TAM 4 + Chulane 6,
  BR5 UNKNOWN) durch Validator + B4-Harness (`../b4-harness/`):
  ICC(2,1) bei perfekter Übereinstimmung = 1,0, Agreement PASS,
  Retest PASS; optional eigene Datei validieren. Zwei Läufe
  byte-identisch (diff leer).
- `compare_lead.py` — **nur vorbereitet**: Attestierungs-Sperre vor
  jedem Lead-Zugriff, Feld-für-Feld-Join, UNKNOWN nie als 0-Delta,
  Abweichung ohne Quelle = `UNRESOLVED_NO_SOURCE`, keine
  Scorekorrekturen. Nur als reine Funktion an synthetischen Zeilen
  getestet; CLI gegen echte Lead-Daten **nicht ausgeführt**.

## Zahlen (ausgeführt 2026-12-12)

- Tests: **30/30 grün** (`python3 -m unittest test_blind_rating`),
  davon **21 Negativtests** (fehlendes/zusätzliches Item, Duplikate,
  BR2-Zelle, fehlende BR5-Zelle, UNKNOWN mit h=0, UNKNOWN ohne
  Grundcode, RATED mit null-Komponente, k3=41, falsches h,
  holistic nicht ganzzahlig, bool als Zahl, Usage-Feld, Begründung
  mit Lead-Verweis, fehlende Blind-Attestierung, pod_size=4,
  Universum-Mismatch, Universum mit Scores, RATED mit reason_code,
  fremder Commander) und 4 Vergleichs-/Sperr-Tests.
- Harness-Check synthetisch: Validator VALID, BR5-Zellen 4/4 bzw.
  6/6 UNKNOWN (Mean/Median `null`, HOLD-Flag >5 % korrekt gesetzt),
  B4-ICC 1,0, Agreement/Retest PASS, deterministisch.
- `schema.json` parst als JSON.

## Ehrlich offen / Annahmen

1. **Format-Annahme:** 7.978 Items × BR3/BR4/BR5 in einer Zeile
   (Wide). Falls die eigene Bewertung stattdessen eine Zeile je
   Bracket liefert (23.934 Zeilen), muss sie vor Validierung in das
   Wide-Format überführt oder der Validator erweitert werden —
   stilles Umdeuten findet nicht statt.
2. **Identität:** Ohne blind-sicheres Universum (nur
   commander/oracle_id/card_name) beweist der Zähler 7.978 nicht die
   richtigen Karten (`UNKNOWN_NO_UNIVERSE`). Universum-Datei ist
   noch zu liefern/zu bestätigen.
3. **Lead-Format unbekannt** (blind): `compare_lead.py` akzeptiert
   Wide + flache Aliase/Long-Format; Mapping nach Entblindung
   bestätigen, bevor Vergleichszahlen berichtet werden.
4. `pod_size` je Zelle: `null` ist erlaubt (Kontext UNKNOWN, Warnung)
   — ob die eigene Bewertung 5P/6P getrennt ausweist, ist vor
   Fertigstellung zu entscheiden; kein Claim wird daraus abgeleitet.
5. Parallel-Lane-Dateien im selben Verzeichnis (`README.md`,
   `provenienz-…`, `tam/`, `chulane/`) wurden nicht verändert/gelesen
   (bis auf README-Kopf zur Kollisionsvermeidung).
