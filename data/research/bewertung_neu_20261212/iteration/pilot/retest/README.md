# intra-family Intra-Familien-Retest (Pilot) — 2026-12-12

**Kein unabhängiges Gate.** Die Neubewertung (PR #2335, 7.978 Zeilen) stammt
von intra-family; dieser Lauf (ein blinder intra-family-Rater, 120 Ratings + 60 Paare je
Deck, eingefroren vor Unsealing, Validator 0 Fehler) misst Test-Retest-
Reliabilität innerhalb der Familie. Vorregistrierte Gates verlangen eine
unabhängige Familie (external session/independent family) + Human-Holdout: **NOT PASSED /
Kalibrierung NOT_ESTABLISHED / Produktion BLOCKED** bleibt. Keine
Scorekorrektur, keine Gate-Senkung, HOLD/UNKNOWN ≠ 0 (0 HOLD in diesem Lauf),
keine Poolung von Brackets/Tischgrößen (B3, 4–8P Referenz Mitte).

## Ergebnisse (deskriptiv vs. vorregistrierte Schwellen)

| Metrik | Schwelle | TAM | Chulane |
|---|---|---:|---:|
| Vollständigkeit | 120/120 + 60/60 | 120/120 + 60/60 | 120/120 + 60/60 |
| MAE | ≤ 8,0 | 6,25 [5,33; 7,21] | 5,88 [5,04; 6,79] |
| Bias (Retest − neu) | \|·\| ≤ 3,0 | **−4,08** [−5,33; −2,79] | **−3,38** [−4,63; −2,08] |
| Innerhalb ±10 | ≥ 85 % | 91,7 % | 90,8 % |
| Spearman ρ | ≥ 0,85 | **0,813** | 0,886 |
| Band exakt / ±1 | ≥ 55 % / ≥ 90 % | 59,2 % / 98,3 % | 63,3 % / 99,2 % |
| Rollen-Übereinstimmung | ≥ 70 % | 87,5 % | 85,0 % |
| Paar-Konkordanz gesamt | ≥ 75 % | 76,7 % [65,0; 86,7] | 83,3 % [73,3; 91,7] |
| Paare ΔH=15 / 10 / 5 | ≥ 85/75/60 % | 90 / **70** / 70 % | 90 / 95 / 65 % |
| HOLD-Quote | ≤ 5 % | 0 % | 0 % |

CIs: Bootstrap 95 %, 10.000 Resamples, Seed 20261212 (stats.json).

## Lesart

- **Systematisch strenger:** Bias in beiden Decks negativ, CI schließt 0 aus;
  Mittel TAM 57,25 vs. 61,33, Chulane 52,83 vs. 56,21. Konzentriert oben:
  TAM Band A Bias −8,42 (n=19), B −5,38 (n=52), D +1,50 (n=10);
  Chulane S −10 (n=4), A −7,50 (n=12), B −7,14 (n=42), F +11 (n=5).
  Regression zur Mitte / Anker-Drift zwischen 56 Parallel-Ratern und
  Einzel-Rater ist plausibel — kein Beleg für eine Korrektur der Altwerte.
- Rollen stabil (85–88 %), Länder am stabilsten (TAM MAE 3,91),
  walker_value (MAE 7,81, Bias −7,19) und creature_replay
  (MAE 9,29, Bias −7,86) am instabilsten.
- Größte Abweichungen u. a. Saheeli, the Gifted 75→50, Skullclamp 50→75,
  Fog 65→45, Parallel Lives 65→45 (TAM); Overlaid Terrain 20→45,
  Tatyova 95→75, Terramorphic Expanse 65→50 (Chulane). Volle Liste stats.json.
- Paar-Konkordanz steigt mit Abstand (erwartbar); TAM ΔH=10 mit 70 %
  unter Schwelle, kleine n=20 je Abstand → breite CIs, keine Zell-Gates.

## Dateien

`raw/*.jsonl` (18 Pakete, 360 Urteile), `FREEZE.sha256` (vor Unsealing),
`validate.py` (0 Fehler), `analyze.py` + `stats.json`, `READINESS.md`.
Unabhängige Rater: bitte **blind** aus `../blind/` arbeiten und diese
Ergebnisse erst nach eigener Rückgabe lesen (Anker-Vermeidung).
