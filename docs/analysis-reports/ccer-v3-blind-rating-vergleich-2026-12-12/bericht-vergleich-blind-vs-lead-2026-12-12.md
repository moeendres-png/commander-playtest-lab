# Vergleich eigene Blind-Bewertung vs. Lead PR #2335 — 2026-12-12

PR: https://github.com/moeendres-png/commander-playtest-lab/pull/2335
Head `553980e5f018978b2f6deb348ae8080023236e93`, Basis main `7e24e108`,
36 Dateien, +36.274/−0. Eigene Blind-Bewertung wurde vollständig
abgewartet und versiegelt, **bevor** #2335 geöffnet wurde:
Tam 1.649 Karten × BR3/BR4/BR5 × 5P/6P = 9.894 Zeilen
(SHA-256 `a82ec385…dd2`), Chulane 6.329 × BR3/BR4/BR5 = 18.987 Zellen
+ 37.974 Pod-Zellen (SHA-256 `cc31944d…9e2`); Hashes gegen die
Berichte in `blind-rating-2026-12-12/{tam,chulane}/` unabhängig
verifiziert, Attestierung `attestierung-vergleich-2026-12-12.json`.
Keine Scoreänderung ohne Beleg, keine Gate-Senkung.

## 1. Lead-Artefakt: Nachrechnung (alle 7.978 Zeilen)

**0 Fehler** in unabhängiger Nachrechnung: Zeilen 1.649 + 6.329 =
7.978, Oracle-IDs je Deck eindeutig, Raw↔Deckfit ID-Reihenfolge und
Komponenten identisch, Raster (K1/K2/K4 0–100 Schritt 5, K3 −40…+40
Schritt 5), H-Formeln (Tam `round5(0,50K1+0,25K2+0,25K4+0,25K3)`,
Chulane `round5(0,45K1+0,25K2+0,30K4+0,375K3)`), HOLD-null
(4 Tam + 8 Chulane, Komponenten/H/Δ/G alle `null`, nie 0),
Deck-Fit-Δ = `1,5U+2P+0,5Q` mit Kappe ±4 (beobachtet max. 0,8393
Tam / 0,75 Chulane, Mittel über RATED 0,0308 / 0,0216, Δ≠0:
119 / 1.145), `G = clamp(H+Δ,0,100)`, Familien-Aggregate
`F = Σ w_b·max(0,raw_b)·context / Σ w_b` je Evidenz nachgerechnet,
Bracket-Gewichte B2=0/B3=1/B4=2/B5=1,5 in jeder Zeile und jeder
Evidenz korrekt, B2 vergibt 0 Punkte. Status Tam OK 304 /
BLIND_ONLY 1.341 / HOLD 4; Chulane OK 6.104 / BLIND_ONLY 217 /
HOLD 8. Qualifizierend: Tam U 270, U+Q 34; Chulane U 6.104; P
nirgends (DESCRIPTIVE_ONLY). Deckfit-SHA-256 stimmen mit PR-Text
überein (`1bd66307…`, `3cfe56f8…`); Manifest-Einträge der im PR
enthaltenen Dateien verifiziert. Mittel/Median H: Tam 61,85/60,
Chulane 56,67/55 — exakt wie berichtet.

**Grenzen der Prüfbarkeit (Befund, kein Scorefehler):**
(1) Die 333 Blind-Input-Pakete und Raw-Wellen liegen **nicht im PR**
(nur MANIFEST-Hashes, Vollpaket-ZIP extern) — Feld-freiheit der
Inputs (kein Alt-/Usage-/Preis-/Guide-/Simulations-Feld) ist aus dem
PR allein **nicht verifizierbar**, nur über RATER.md + Deny-Scan der
Raw-Begründungen (0 Treffer für price/edhrec/usage/guide/simulation
in 7.978 Begründungen) gestützt. (2) `finalize.py` importiert
`external_evidence` und liest externe Datenpfade, die nicht im PR
sind — Δ ist aus den mitgelieferten Evidenzfeldern nachrechenbar,
aber nicht aus dem PR allein reproduzierbar. (3) CI auf Head
`553980e5` ist **rot** (CI-Run 49024135333: quality/security/lint/
changes failure; Production Qualification 49024135355:
infrastructure failure) — Merge laut PR-Text erst nach grünen
Required Checks auf exaktem Head.

## 2. Feld-für-Feld-Vergleich eigene vs. Lead (nur BR3 vergleichbar)

Kontexte unterscheiden sich konstruktiv: Lead = B3, 4–8 Spieler,
ein Urteil je Karte; eigene = BR3/BR4/BR5 × 5P/6P, Formel
`0,45K1+0,25K2+0,30K4+0,30K3` (Freeze v3) für beide Decks.
Verglichen wird daher nur BR3 (5P/6P getrennt), H im 5er-Raster,
Join exakt per Oracle-ID: ID-Mengen identisch (1.649/1.649,
6.329/6.329, 0 nur-eine-Seite). Lead-HOLD (12) sind eigene RATED
(45–70) — Status-Abweichung, kein numerisches Delta.

| Vergleich | n | Bias eigen−Lead | MAE | Median \|Δ\| | ≤5 | ≤10 | ≥15 | ≥25 | Pearson | Spearman |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Tam BR3 5P | 1.645 | −4,56 | 12,18 | 10 | 36,8 % | 58,5 % | 41,5 % | 13,4 % | 0,234 | 0,240 |
| Tam BR3 6P | 1.645 | −4,93 | 11,86 | 10 | 38,7 % | 59,9 % | 40,1 % | 12,6 % | 0,236 | 0,244 |
| Chulane BR3 5P | 6.321 | −2,78 | 9,85 | 10 | 45,0 % | 69,0 % | 31,0 % | 6,8 % | 0,332 | 0,271 |
| Chulane BR3 6P | 6.321 | −2,80 | 9,84 | 10 | 44,9 % | 68,9 % | 31,1 % | 6,7 % | 0,332 | 0,269 |

Komponenten (Bias/MAE eigen−Lead): Tam K1 −11,4/19,1, K2 +2,2/10,1,
K3 −4,7/6,5, K4 +6,9/14,2 (5P). Chulane K1 −11,7/15,2, K2 +5,7/8,0,
K3 −3,2/7,2, K4 +9,0/13,3. Hauptquelle der Divergenz ist die
K1-Ankerung: Lead bewertet Länder gegen Länder (Battlebond-Duals
H 85–90), eigene Rubrik deckelt Land-K1 (Tam H 40 für dieselben
Duals, Δ −45…−50 bei Vault of Champions/Sea of Clouds/Multiversal
Passage). Das ist eine Konstrukt-/Ankerdifferenz, kein Rechenfehler
auf einer Seite; ohne eingefrorene gemeinsame Anker ist kein Sieger
belegbar und kein Score wird korrigiert.

## 3. Semantische Stichprobe (Abweichungen nur mit Quelle)

Lead in der Stichprobe überwiegend regelrichtig, eigene Rubrik mit
benannten Fehlurteilen (offen deklariert, keine Korrektur ohne
Neubewertung): Spark Rupture Lead H 20 (K3 −35, Walker verlieren
Fähigkeiten — Oracle-Text) vs. eigen 60 (K3 +14, Anti-Synergie
verfehlt); Bloodstained Mire Chulane Lead H 5 (Fetch sucht
Swamp/Mountain, in Bant nicht legal — Farbidentitäts-Regel) vs.
eigen 85 (Override ohne Legalitätscheck); Mana Reflection Lead 80
vs. eigen 35 (Merkmalsrubrik verfehlt Mana-Verdopplung); Dark Depths
Lead 25 vs. eigen 75; Eon Frolicker Lead 30 (Extra-Zug für Gegner)
vs. eigen 75; Omniscience Lead 70 vs. eigen 25; Blasphemous Act
Lead 80 (Wipe verschont Walker, große Pods) vs. eigen 35.
Lead-Schwächen in der Stichprobe: `table_sensitivity` ist stark
templatisiert (häufigste Vorlage 786× Chulane „ähnlich/Referenz/
ähnlich") und bei Spark Rupture richtungsfalsch („am stärksten im
8P" für eine planwidrige Karte); Confidence high bei 89,6 % (Tam)
bzw. 89,1 % (Chulane) der Zeilen trotz eines Raters je Karte;
genau 1 Rule-Claim je Zeile (7.978/7.978) — Mindestmaß, keine
vollständige Regelprüfung. Holistic = H-Formel in allen Zeilen
(kein separates holistisches Urteil).

## 4. Statistik: Reliabilität / Validität / Objektivität

Reliabilität: **UNKNOWN/NOT_RUN** auf beiden Seiten — je ein Rater
je Karte (Lead: 56 Rater, aber einer je Karte, eine Modellfamilie;
eigen: eine Rubrik-Engine), kein Retest, keine Inter-Rater-Paare,
ICC nicht schätzbar. Die niedrige Übereinstimmung (Pearson
0,23/0,33, MAE 12,2/9,9, ≥15-Anteil 41,5 %/31,0 %) ist ein
Konstrukt-/Ankerbefund, **kein** Reliabilitätsmaß und kein
Gate-Ergebnis. Validität: keine Kriteriumsvariablen, kein
Human-Holdout, Kalibrierung NOT_ESTABLISHED — beidseitig korrekt
etikettiert; Δ ist nie negativ (U positive-only, P ohne Punkte),
Kappe ±4 mit vorliegender Evidenz unerreicht (max. 0,84) — die
Asymmetrie ist im PR offengelegt. Objektivität: Lead-Auswertung
(formel-/raster-/HOLD-seitig) vollständig deterministisch
nachgerechnet, 0 Fehler; Urteilsobjektivität bleibt durch
Einzel-Rater, sichtbare Kartennamen (Trainingswissen) und nicht im
PR enthaltene Inputs begrenzt. Gates: NOT PASSED / Produktion
BLOCKED — diese Einstufung ist nach Prüfung korrekt und wird nicht
gesenkt. Research-Daten, keine Produktions-Tierliste.

## 5. Empfehlung

Merge erst nach grünen Required Checks auf exaktem Head; Blind-
Inputs (oder ZIP mit Hash-Verweis im Repo) und `external_evidence`
für Reproduzierbarkeit nachliefern oder die Nicht-Prüfbarkeit im
README als Grenze führen; Ankerfrage Länder-K1 und gemeinsame
Formel vor jedem künftigen Vergleich einfrieren. Keine
Scorekorrekturen aus diesem Vergleich.
