# Kartenverstaendnis H: Auswertung Pilot v4 (Stufe P-A, P-B, Rater X; Vorlage, Refs #2108)

Erzeugt von `scripts/analysis/rating_v4_eval.py` (SHA-256 `5e102c532bf604f874d10673fb213267b9770da5d18f377064153d2a1db363a3`), Seed 20261127, 2000 Ziehungen. Manifeste: {"pilot_a": "703d3fc4ed77ea810c23460da36f33c44e5bf4f4e9796e82c91b0def30ffb2f8"}. Plan: `docs/analysis-reports/rating_v4_plan_20261204.md`. H_v4 ist das H_ref der Panel-Mediane; 'UNBEKANNT' ist nie 0 und nie bestanden.

## Kennzeichnung

- nicht nach Plan (A8): Welle A: guard-check meldet atime-Aenderung von instances_pilot_a.json; Ursache war die eigene Lesung des Analysten nach dem Scharfstellen (kein Zugriff eines Raters).; Wiederholung C:1 bis C:3: guard-check meldet atime-Aenderung der Planfassung; Ursache war ein grep des Analysten nach Ende der Instanzen.; C:1 bis C:3 erster Versuch durch Ratenbegrenzung (HTTP 429) des Harness abgebrochen, ungesehen archiviert, frisch wiederholt (frisch_wiederholt=true).; C:3 Wiederholung: Instanz meldet einmaligen Shell-Lesezugriff auf die erlaubte Anweisungsdatei (Werkzeuge laut Harness 7, Grenze 12); Charge behalten.; Selbstauskuenfte einzelner Instanzen weichen von der Harness-Zahl ab; gezaehlt wird die Harness-Zahl.; Nicht geprueft: Webzugriff, Zugriff ausserhalb der geschuetzten Liste; Modell-ID je Instanz wird vom Harness nicht gemeldet; Projekt-Regelwerk kann als Kontext injiziert sein.; Rater X laeuft nicht in diesem Durchgang; X1 wird als nicht vorhanden berichtet.

## Entscheidung

- Stufe P-A: **kein Schluss (Sperre: A8)**; Sperren: ['A8']; verfehlt: ['S1', 'S2a', 'S2b', 'S3']; unbekannt: keine.
- Stufe P-B: kein Schluss (nicht berechnet: keine Stufe P-B angegeben).
- Pilot bestanden: **nein**.

## Gates der Stufe P-A (Nicht-Anker-Karten mit drei Ratern: 89 von 90)

| Gate | Wert | Intervall | Schwelle | Status |
|---|---|---|---|---|
| S1 ICC(2,1) | 0,853 (n = 89) | [0,80; 0,89] | Punkt >= 0.87, untere Grenze >= 0.8 | verfehlt |
| S2a Anteil Spruenge >= 15 | 0,052 (n = 89) | - | <= 0.05 | verfehlt |
| S2b Spearman Raterpaare | Mittel 0,848, Minimum 0,794 | - | Mittel >= 0.87, Minimum >= 0.83 | verfehlt |
| S3 Kartenart-Versatz | je Raterpaar im JSON | - | > 0.15 SD und z > 2.5 | verfehlt |
| S5 Anker-MAE (roh, erste Platzierung) | 4,565 (23/23); mit gestrichenen 4,565 | - | <= 6.0 | erfuellt |
| S6 Positionsdrift | je Rater im JSON | - | > 1.5 je 10 und t > 2.44 | erfuellt |
| S8 Blindheit (Indiz, nicht Beweis) | zaehlende Treffer 0, Zugriffsproben 0, Werkzeug-ungueltig 0 | - | 0 | erfuellt |
| S9 hoechste Korrelation | 0,793 (FK) | - | < 0.9 | erfuellt |
| K1 Kontrollkarten | Anteil 0,000, Verschiebung -0,525 (n = 20/20) | - | Anteil <= 0.15, |Verschiebung| <= 4.0 | erfuellt |
| FM Fehlermodi | 0 Verstoesse in 18 Einheiten | - | <= 1 (10 % der Einheiten) und kein Zwilling > 15.0 | erfuellt |

### Verletzte FM-Einheiten

- keine

## Stufe P-B: R1 (Test-Retest des Panel-Medians)

| Gate | Wert | Intervall | Schwelle | Status |
|---|---|---|---|---|
| R1 ICC(2,1) | unbekannt (n = 0, davon mit drei Ratern in beiden Stufen: -); Anteil >= 15: unbekannt | [unbekannt; unbekannt] | ICC >= 0.94, Anteil <= 0.03 | UNBEKANNT |

R1: nicht berechnet: keine Stufe P-B angegeben


## Rater X (andere Familie): X1, nur berichtet

- X1 (n = 0): ICC unbekannt [unbekannt; unbekannt], Spearman unbekannt, Verschiebung unbekannt, Anteil >= 15 unbekannt; Status UNBEKANNT.
- Schwellen des Vollaufs (nur Orientierung): {"anteil_max": 0.12, "icc_punkt_min": 0.85, "icc_untere_grenze_min": 0.78, "spearman_min": 0.85, "verschiebung_max": 6.0}.
- Verschiebung je Kriterium: {"E": null, "F": null, "K": null, "N": null, "R": null, "T": null}.
- Anker getrennt: {"mae_ankerzeilen": null, "n": 0, "n_ankerzeilen": 0, "verschiebung_mittel": null}.

## Berichtet, nicht abbruchrelevant

- S2 (v3-Definition, Soll): 0,421 (verfehlt).
- S4_info (Anteil |H_frei - H_ref| > 15 je Rater, nur Information): A 0,033 (n = 90), B 0,033 (n = 90), C 0,079 (n = 89), X unbekannt (n = 0)
- H_frei: ICC(2,1) zwischen A, B, C 0,799 (n = 89); Verteilung je Rater im JSON.
- Skalen-Spitze: Panel-Median H >= 75: nein (n = 0, Maximum 65,0).
- Versatz gegen die Anker (nie angewendet): {"angewendet": false, "je_art": {"kreatur": {"ci95": [-10.0, 10.0], "n_karten": 2, "versatz": 0.0}, "land": {"ci95": [-3.3333333333333335, -1.6666666666666667], "n_karten": 2, "versatz": -2.5}, "nicht_kreatur": {"ci95": [-5.208333333333333, 1.6666666666666667], "n_karten": 6, "versatz": -1.6666666666666667}}, "je_rater": {"A": {"ci95": [-5.869565217391305, 0.21739130434782608], "n": 23, "versatz": -2.608695652173913}, "B": {"ci95": [-5.434782608695652, 0.43478260869565216], "n": 23, "versatz": -2.391304347826087}, "C": {"ci95": [-10.434782608695652, -0.21739130434782608], "n": 23, "versatz": -5.0}}}.
- Anker-Wiederholungen: {"mae": 5.0, "n": 93}.
- Raterpaare: {"A-B": {"anteil_ge15": 0.0, "mittlere_abs_diff": 3.893258426966292, "mittlere_diff": 0.46629213483146065, "n": 89, "spearman": 0.9376854618526372}, "A-C": {"anteil_ge15": 0.07865168539325842, "mittlere_abs_diff": 7.213483146067416, "mittlere_diff": -1.4831460674157304, "n": 89, "spearman": 0.7936664774825634}, "B-C": {"anteil_ge15": 0.07865168539325842, "mittlere_abs_diff": 6.353932584269663, "mittlere_diff": -1.949438202247191, "n": 89, "spearman": 0.8127751626451567}}.
- Chargeneffekte (A6): {"A": {"1": {"auffaellig": false, "gap_means": 0.25858918128654973, "gap_pooled": 0.308641975308642, "mean_d": -0.05555555555555555, "n": 18}, "2": {"auffaellig": false, "gap_means": -1.2221125730994151, "gap_pooled": -1.2144736842105264, "mean_d": -1.2894736842105263, "n": 19}, "3": {"auffaellig": false, "gap_means": -2.0747441520467835, "gap_pooled": -2.0180722891566263, "mean_d": -2.0, "n": 16}, "4": {"auffaellig": false, "gap_means": 1.3652558479532164, "gap_pooled": 1.3845238095238095, "mean_d": 0.8666666666666667, "n": 15}, "5": {"auffaellig": false, "gap_means": 1.7877558479532163, "gap_pooled": 1.8211596385542168, "mean_d": 1.21875, "n": 16}, "6": {"auffaellig": false, "gap_means": -0.11474415204678362, "gap_pooled": -0.06904761904761902, "mean_d": -0.36666666666666664, "n": 15}}, "B": {"1": {"auffaellig": false, "gap_means": 0.06511695906432746, "gap_pooled": 0.043209876543209846, "mean_d": -0.7777777777777778, "n": 18}, "2": {"auffaellig": false, "gap_means": 0.05108187134502917, "gap_pooled": 0.02927631578947365, "mean_d": -0.7894736842105263, "n": 19}, "3": {"auffaellig": false, "gap_means": 0.6609502923976608, "gap_pooled": 0.6344126506024096, "mean_d": -0.28125, "n": 16}, "4": {"auffaellig": false, "gap_means": -0.9615497076023392, "gap_pooled": -0.9666666666666667, "mean_d": -1.6333333333333333, "n": 15}, "5": {"auffaellig": false, "gap_means": 1.1859502923976608, "gap_pooled": 1.15625, "mean_d": 0.15625, "n": 16}, "6": {"auffaellig": false, "gap_means": -1.0015497076023392, "gap_pooled": -1.005952380952381, "mean_d": -1.6666666666666667, "n": 15}}, "C": {"1": {"auffaellig": false, "gap_means": -1.3583260233918129, "gap_pooled": -1.4444444444444446, "mean_d": -0.2777777777777778, "n": 18}, "2": {"auffaellig": false, "gap_means": 2.290796783625731, "gap_pooled": 2.300657894736842, "mean_d": 2.763157894736842, "n": 19}, "3": {"auffaellig": false, "gap_means": 1.7125073099415205, "gap_pooled": 1.6426957831325302, "mean_d": 2.28125, "n": 16}, "4": {"auffaellig": false, "gap_means": -0.9449926900584795, "gap_pooled": -0.986904761904762, "mean_d": 0.06666666666666667, "n": 15}, "5": {"auffaellig": false, "gap_means": -0.8749926900584795, "gap_pooled": -0.9292168674698795, "mean_d": 0.125, "n": 16}, "6": {"auffaellig": false, "gap_means": -0.8249926900584796, "gap_pooled": -0.8690476190476192, "mean_d": 0.16666666666666666, "n": 15}}}.

## Gueltigkeit je Rater und Charge (Stufe P-A: A1, A2, A5)

| Instanz | gueltig | A1 < 90 % | A5 | A2 Treffer / Zugriff / Werkzeug | ausgeschlossen |
|---|---|---|---|---|---|
| A:1 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| A:2 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| A:3 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| A:4 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| A:5 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| A:6 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| B:1 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| B:2 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| B:3 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| B:4 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| B:5 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| B:6 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| C:1 | 18 von 19 | nein | 1 von 19 | 0 / nein / nein | nein |
| C:2 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| C:3 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| C:4 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| C:5 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| C:6 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| X:1 | 0 von 19 | ja | 19 von 19 | unbekannt / unbekannt / unbekannt | nein |
| X:2 | 0 von 19 | ja | 19 von 19 | unbekannt / unbekannt / unbekannt | nein |
| X:3 | 0 von 19 | ja | 19 von 19 | unbekannt / unbekannt / unbekannt | nein |
| X:4 | 0 von 19 | ja | 19 von 19 | unbekannt / unbekannt / unbekannt | nein |
| X:5 | 0 von 19 | ja | 19 von 19 | unbekannt / unbekannt / unbekannt | nein |
| X:6 | 0 von 19 | ja | 19 von 19 | unbekannt / unbekannt / unbekannt | nein |

A11: Chargen mit allen drei Ratern gueltig 6 von 6 ([1, 2, 3, 4, 5, 6]); kein Schluss: nein. Rater ausgefallen: keiner. n_rater je Karte: {"2": 1, "3": 99}.
Verweis-Treffer: 0 (zaehlend je Phase, Rater, Charge: {}).

## Lesart (Co-Lead, von Hand)

<!-- Lesart und Entscheidung nach Plan Abschnitt 5 hier eintragen. -->
