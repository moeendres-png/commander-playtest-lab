# Kartenverstaendnis H: Auswertung Pilot v4 (Stufe P-A, P-B, Rater X; Vorlage, Refs #2108)

Erzeugt von `scripts/analysis/rating_v4_eval.py` (SHA-256 `5e102c532bf604f874d10673fb213267b9770da5d18f377064153d2a1db363a3`), Seed 20261127, 2000 Ziehungen. Manifeste: {"pilot_a": "826fe2781defdcc04616d3a1119aa9fd4590f68eee31292567db4fd0e8c997b0"}. Plan: `docs/analysis-reports/rating_v4_plan_20261204.md`. H_v4 ist das H_ref der Panel-Mediane; 'UNBEKANNT' ist nie 0 und nie bestanden.

## Kennzeichnung

- nicht nach Plan (A8): Welle B: erster Anlauf vom Harness beim Start wegen Ratenbegrenzung (HTTP 429) beendet, keine Ausgabedatei entstanden, ungesehen verworfen, die sechs Instanzen frisch wiederholt (frisch_wiederholt=true); Nachtrag 2 Abschnitt 5 Nr. 5. Der Eintrag wurde erst nach der ersten Auswertung nachgetragen (siehe Bericht Abschnitt 2).

## Entscheidung

- Stufe P-A: **kein Schluss (Sperre: A8)**; Sperren: ['A8']; verfehlt: ['S3']; unbekannt: keine.
- Stufe P-B: kein Schluss (nicht berechnet: keine Stufe P-B angegeben).
- Pilot bestanden: **nein**.

## Gates der Stufe P-A (Nicht-Anker-Karten mit drei Ratern: 89 von 90)

| Gate | Wert | Intervall | Schwelle | Status |
|---|---|---|---|---|
| S1 ICC(2,1) | 0,912 (n = 89) | [0,87; 0,94] | Punkt >= 0.87, untere Grenze >= 0.8 | erfuellt |
| S2a Anteil Spruenge >= 15 | 0,049 (n = 89) | - | <= 0.05 | erfuellt |
| S2b Spearman Raterpaare | Mittel 0,911, Minimum 0,883 | - | Mittel >= 0.87, Minimum >= 0.83 | erfuellt |
| S3 Kartenart-Versatz | je Raterpaar im JSON | - | > 0.15 SD und z > 2.5 | verfehlt |
| S5 Anker-MAE (roh, erste Platzierung) | 4,565 (23/23); mit gestrichenen 4,565 | - | <= 6.0 | erfuellt |
| S6 Positionsdrift | je Rater im JSON | - | > 1.5 je 10 und t > 2.44 | erfuellt |
| S8 Blindheit (Indiz, nicht Beweis) | zaehlende Treffer 0, Zugriffsproben 0, Werkzeug-ungueltig 0 | - | 0 | erfuellt |
| S9 hoechste Korrelation | 0,797 (EF) | - | < 0.9 | erfuellt |
| K1 Kontrollkarten | Anteil 0,000, Verschiebung -2,825 (n = 20/20) | - | Anteil <= 0.15, |Verschiebung| <= 4.0 | erfuellt |
| FM Fehlermodi | 1 Verstoesse in 14 Einheiten | - | <= 1 (10 % der Einheiten) und kein Zwilling > 15.0 | erfuellt |

### Verletzte FM-Einheiten

- 2876e74f-a242-4995-9702-0b737a1ab67a: Psychosis Crawler (FM3), Obergrenzen K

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

- S2 (v3-Definition, Soll): 0,305 (erfuellt).
- S4_info (Anteil |H_frei - H_ref| > 15 je Rater, nur Information): A 0,011 (n = 89), B 0,033 (n = 90), C 0,022 (n = 90), X unbekannt (n = 0)
- H_frei: ICC(2,1) zwischen A, B, C 0,838 (n = 89); Verteilung je Rater im JSON.
- Skalen-Spitze: Panel-Median H >= 75: nein (n = 0, Maximum 69,0).
- Versatz gegen die Anker (nie angewendet): {"angewendet": false, "je_art": {"kreatur": {"ci95": [-20.0, 10.0], "n_karten": 2, "versatz": -5.0}, "land": {"ci95": [-1.6666666666666667, 0.0], "n_karten": 2, "versatz": -0.8333333333333334}, "nicht_kreatur": {"ci95": [-4.791666666666667, 1.6666666666666667], "n_karten": 6, "versatz": -1.6666666666666667}}, "je_rater": {"A": {"ci95": [-4.782608695652174, 0.43478260869565216], "n": 23, "versatz": -1.9565217391304348}, "B": {"ci95": [-5.869565217391305, 1.0869565217391304], "n": 23, "versatz": -2.1739130434782608}, "C": {"ci95": [-9.782608695652174, -0.8695652173913043], "n": 23, "versatz": -5.0}}}.
- Anker-Wiederholungen: {"mae": 5.376344086021505, "n": 93}.
- Raterpaare: {"A-B": {"anteil_ge15": 0.0, "mittlere_abs_diff": 3.651685393258427, "mittlere_diff": 0.9887640449438202, "n": 89, "spearman": 0.9627477056948568}, "A-C": {"anteil_ge15": 0.056179775280898875, "mittlere_abs_diff": 5.477528089887641, "mittlere_diff": -1.6348314606741574, "n": 89, "spearman": 0.8870961561295654}, "B-C": {"anteil_ge15": 0.0898876404494382, "mittlere_abs_diff": 5.466292134831461, "mittlere_diff": -2.6235955056179776, "n": 89, "spearman": 0.8833109826459753}}.
- Chargeneffekte (A6): {"A": {"1": {"auffaellig": false, "gap_means": 0.39443609022556386, "gap_pooled": 0.412828947368421, "mean_d": 0.631578947368421, "n": 19}, "2": {"auffaellig": false, "gap_means": -0.8967919799498746, "gap_pooled": -0.9074074074074074, "mean_d": -0.4444444444444444, "n": 18}, "3": {"auffaellig": false, "gap_means": -0.13012531328320795, "gap_pooled": -0.1265432098765432, "mean_d": 0.19444444444444445, "n": 18}, "4": {"auffaellig": false, "gap_means": -0.9206015037593985, "gap_pooled": -0.8878151260504201, "mean_d": -0.4642857142857143, "n": 14}, "5": {"auffaellig": false, "gap_means": -0.36345864661654137, "gap_pooled": -0.35119047619047616, "mean_d": 0.0, "n": 15}, "6": {"auffaellig": false, "gap_means": 1.9165413533834585, "gap_pooled": 1.888095238095238, "mean_d": 1.9, "n": 15}}, "B": {"1": {"auffaellig": false, "gap_means": -0.13197994987468675, "gap_pooled": -0.07828947368421046, "mean_d": -0.8157894736842105, "n": 19}, "2": {"auffaellig": false, "gap_means": -0.019699248120300772, "gap_pooled": 0.03703703703703709, "mean_d": -0.7222222222222222, "n": 18}, "3": {"auffaellig": false, "gap_means": -0.9863659147869674, "gap_pooled": -0.9475308641975307, "mean_d": -1.5277777777777777, "n": 18}, "4": {"auffaellig": false, "gap_means": 2.004110275689223, "gap_pooled": 1.999579831932773, "mean_d": 0.9642857142857143, "n": 14}, "5": {"auffaellig": false, "gap_means": -1.913032581453634, "gap_pooled": -1.8238095238095235, "mean_d": -2.3, "n": 15}, "6": {"auffaellig": false, "gap_means": 1.046967418546366, "gap_pooled": 1.0833333333333333, "mean_d": 0.16666666666666666, "n": 15}}, "C": {"1": {"auffaellig": false, "gap_means": 0.1274770258980784, "gap_pooled": 0.08059210526315796, "mean_d": 1.736842105263158, "n": 19}, "2": {"auffaellig": false, "gap_means": -0.5234001670843778, "gap_pooled": -0.5833333333333333, "mean_d": 1.1944444444444444, "n": 18}, "3": {"auffaellig": false, "gap_means": 1.543266499582289, "gap_pooled": 1.5216049382716048, "mean_d": 2.9166666666666665, "n": 18}, "4": {"auffaellig": false, "gap_means": -1.3138763575605679, "gap_pooled": -1.3231092436974792, "mean_d": 0.5357142857142857, "n": 14}, "5": {"auffaellig": false, "gap_means": 0.5232664995822893, "gap_pooled": 0.4654761904761906, "mean_d": 2.066666666666667, "n": 15}, "6": {"auffaellig": false, "gap_means": -0.356733500417711, "gap_pooled": -0.39880952380952395, "mean_d": 1.3333333333333333, "n": 15}}}.

## Gueltigkeit je Rater und Charge (Stufe P-A: A1, A2, A5)

| Instanz | gueltig | A1 < 90 % | A5 | A2 Treffer / Zugriff / Werkzeug | ausgeschlossen |
|---|---|---|---|---|---|
| A:1 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| A:2 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| A:3 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| A:4 | 18 von 19 | nein | 2 von 19 | 0 / nein / nein | nein |
| A:5 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| A:6 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| B:1 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| B:2 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| B:3 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| B:4 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| B:5 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| B:6 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
| C:1 | 19 von 19 | nein | 0 von 19 | 0 / nein / nein | nein |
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
