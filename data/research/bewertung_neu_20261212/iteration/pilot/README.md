# Pilot-Vorbereitung: Blind-Retest + Paarvergleiche (2026-12-12)

Quelle: `~/workspace/projects/bewertung-neu-2026-12-12/reports/`
(`tam-raw-neu.jsonl` 1.645 RATED, `chulane-raw-neu.jsonl` 6.321 RATED;
HOLD_RULES ausgeschlossen) + Kartenfakten aus dessen `input/`.
Ziehung deterministisch per `draw.py`, Seed
`bewertung-iteration-2026-12-12-pilot-v1` (SHA-256-Hash-Rangfolge);
erneutes Ausführen reproduziert alle Dateien byte-identisch.

## Design

- **Pilot-Stichprobe 120/Deck**, stratifiziert Rolle (Primärrolle) × Band
  (S ≥90, A 75–89, B 60–74, C 45–59, D 25–44, F <25 — Bänder wie im
  bewertung-neu-README publiziert). Allokation: 1 je nicht-leerer Zelle
  (43/Deck, alle abgedeckt) + Rest proportional zur Zellgröße
  (Largest-Remainder, Kappung auf Zellgröße). Innerhalb der Zelle
  Hash-Rangfolge. Ergebnis Bänder TAM S5/A19/B52/C33/D10/F1,
  Chulane S4/A12/B42/C41/D16/F5.
- **Paarvergleiche 60/Deck**: gleiche Primärrolle, exakter H-Abstand
  5/10/15 (je 20), alle 120 Karten paarweise disjunkt und disjunkt zur
  Pilot-Stichprobe (kein Wiedererkennen zwischen den Aufgaben).
  A/B-Seite hash-randomisiert, Abstand/Rolle im Paket nicht sichtbar,
  Rollen je Abstand gedeckelt (≤ ⌈20/Rollen⌉+2, nur bei Bedarf gelockert).
- **Blind-Pakete** (`blind/`): nur Kartenfakten (Name, Kosten, Typ,
  Oracle-Text, Farben, Keywords, Faces, oracle_id/digest) — keine
  Altwerte (kein H/G/Δ, keine Rolle/Band/Komponenten/Begründung/Evidenz).
  Präsentation hash-gemischt, 6 Rating-Wellen à 20 + 3 Pair-Pakete à 20
  je Deck. Anleitung: `blind/RATER_PILOT.md` (gleiche Formeln/Rollen
  wie bewertung-neu `RATER.md`).
- **Draw-Receipt** (`sealed/draw-receipt.json`): **NICHT an Rater geben.**
  Enthält Seed, Quell- und Paket-SHA-256, Allokation je Zelle,
  gezogene Karten mit Rolle/Band/H und Hash-Rang, Paare mit Rolle,
  Abstand, H beider Seiten und höherer Seite. `validation.json`:
  alle Ziehungs- und Blindheits-Checks (11/11 PASS). `MANIFEST.sha256`:
  Hashes aller Paketdateien.

## Gates (vorregistriert, vor Einsicht in Pilot-Ergebnisse)

Auswertung erst nach vollständiger, blinder Rückgabe durch eine
**unabhängige Modellfamilie** (nicht die Familie der Neubewertung),
beide Decks getrennt, HOLD_RULES zählen als Nicht-Übereinstimmung
und werden ausgewiesen, nicht imputiert.

| Gate | Schwelle |
|---|---|
| Vollständigkeit | 120/120 Ratings + 60/60 Paare je Deck, IDs/Digests exakt |
| MAE (Pilot-H vs. H neu) | ≤ 8,0 |
| Bias (Mittel Pilot−neu) | \|Bias\| ≤ 3,0 |
| Innerhalb ±10 | ≥ 85 % |
| Spearman ρ | ≥ 0,85 |
| Band-Übereinstimmung (exakt / ±1 Band) | ≥ 55 % / ≥ 90 % |
| Rollen-Übereinstimmung (Primärrolle) | ≥ 70 % |
| Paar-Konkordanz gesamt (tie = ½) | ≥ 75 % |
| Paar-Konkordanz ΔH=15 / 10 / 5 | ≥ 85 % / ≥ 75 % / ≥ 60 % |
| HOLD_RULES-Quote | ≤ 5 % je Deck |

Ein verfehltes Gate = **NOT PASSED**, kein Nachjustieren der Schwellen
nach Einsicht; Abweichungen werden je Rolle/Band aufgeschlüsselt
berichtet (kleine Zellen: nur deskriptiv, keine Zell-Gates).
Auch bei allen Gates PASS bleibt die Kalibrierung **NOT_ESTABLISHED**,
bis zusätzlich ein Human-Holdout vorliegt — der Pilot prüft
Reproduzierbarkeit zwischen Modellfamilien, nicht Wahrheit.
Produktion bleibt **BLOCKED** (wie bewertung-neu).
