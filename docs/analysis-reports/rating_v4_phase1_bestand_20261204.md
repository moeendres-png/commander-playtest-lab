# Kartenverständnis H, Bewertung v4: Phase 1, Bestand und Nachrechnung der Befunde (Chulane, 2026-12-04)

- **Stand:** Arbeitsbranch dieses PR, gebaut auf `main` @ `e3c5e923`. Refs #2108 (Tracking), #1404 (Vorarbeit), #1167 (Claim).
- **Was dieser Bericht tut:** Er listet alle Bewertungs-Artefakte mit Herkunft und Stand auf (§1) und rechnet die fünf Befunde des Owners (Auftrag vom 2026-12-04) aus den eingecheckten Daten nach (§2 bis §3). Es gibt **keine neue Bewertung**, keine Nutzungsdaten und keine Änderung am Produkt. Alle Zahlen stammen aus `data/research/chulane_rubric_v4_20261204/scripts/p1_verify_claims.py`; die Ausgabe `p1_verify_claims.json` ist bei zweitem Lauf byte-gleich (Seed 20261204, 2000 Bootstrap-Ziehungen, 95-%-Perzentil-Intervalle, Wilson für Anteile).
- **Modellnamen** stehen nicht im Repo (AGENTS.md §12). Rater heißen F1, R2, G1 usw. wie in den Quellberichten.

## Kurzfassung

1. **Befund 1 (Lauf-Vergleich): bestätigt**, alle Zahlen stimmen: mittlere |ΔH| 9,16, Median 10, 266 von 922 Karten (28,9 %) mit |Δ| ≥ 15, Maximum 40, Verzerrung von Lauf 2 gegen Lauf 1 −4,73 [−5,46; −4,05]. ICC(2,1) nur 0,818 [0,794; 0,841]. Der Drift-Test (n = 49) war nicht „falsch“, sondern misst etwas anderes: dieselben Bedingungen (Wiederholung). Auf **denselben 49 Karten** liegen F1 und R2 bei 9,49 und 30,6 % ≥ 15 auseinander. Der Abstand F1–R2 ist also überwiegend ein **Verfahrensunterschied**, kein Zufallsrauschen (§2.1).
2. **Befund 2 (Mitte am unschärfsten): zum Teil bestätigt.** Am unschärfsten ist das Band H_pooled 30 bis < 45 (39,9 % mit |Δ| ≥ 15, Wilson [33,3; 46,8], n = 198). Die ganze „Mitte“ 30 bis 65 (65 eingeschlossen) liegt mit 35,1 % [30,3; 40,2] (n = 353) nicht erkennbar über dem Band 10 bis < 30 (32,6 % [28,2; 37,3]); die Intervalle überlappen. Gebinnt nach F1 allein sind es 41,5 % (n = 434): Die Spanne 36 bis 44 % des Owners hängt von der Binnung ab. Unten wirkt der Skalenboden (20,5 % der Karten mit H ≤ 10). Länder 9,2 %, Spells 30,3 %: bestätigt (§2.2).
3. **Befund 3 (Audit-Verzerrungen): zur Hälfte bestätigt, zur Hälfte nicht haltbar.** Die Überbewertung steckt **überwiegend in Lauf 1**: von 26 „H zu hoch“-Karten liegt F1 bei allen 26 über der Prüfer-Spanne, R2 nur bei 3, in 12 innerhalb und bei 11 darunter. „In beiden Läufen“ trägt die Rechnung nicht (Auswahl nach F1, Regression zur Mitte, Prüfer-Spanne ist selbst Modellurteil). Die **Überkorrektur von Guide v2.2** (17 % gegen 6 %) beruht auf dem falschen Vergleichswert: gegen die faire Basis (R2 gegen F1 auf denselben 35 Kontrollkarten) sind es 17,1 % gegen 40,0 %, gegen H_pooled 8,6 %. Eine Überkorrektur ist damit **nicht gezeigt** (n = 35, nicht zufällig, §3).
4. **Befund 4 (H aus Teilkriterien): Zahlen bestätigt, „fast redundant“ nur mit Einschränkung.** R² 0,905 (5-fach-kreuzvalidiert 0,903), D hat Gewicht 0,018. Der unerklärte Rest (SD 5,8) ist aber **kein reines Rauschen**: zwischen den Läufen korreliert er mit 0,54, zwischen den Modellfamilien (G1, n = 70) mit 0,60 bis 0,77. H bleibt damit als Zusatzurteil nicht völlig redundant; die aus den Kriterien berechnete H ist aber verlässlicher (ICC 0,868 gegen 0,818, §3.4).
5. **Befund 5 (Anker): bestätigt.** Die 10,35 sind der Anker-MAE der v2.1-Rater T1/T2 (10 Anker, Mittel zweier Rater); die drei Anker Counterspell, Command Tower und Cultivate tragen 63,2 % des Gesamtfehlers über **alle Zeilen der großen Stufe** (S1, S2, T1, T2; MAE 10,56, ohne die drei 5,56); je Ratersatz getrennt sind es 60,9 % (T1/T2, ohne sie 5,79) und 65,6 % (S1/S2, ohne sie 5,29). Im Vollauf liegt der MAE bei F1 9,1 und R2 7,6 (andere Messung, §3.5). „Unabhängigkeit von Lauf 2 ungeprüft“ und „Chargen zu 7 Karten“ sind in den Quellen so belegt.
6. **Neu gefunden:** (a) Der unabhängige Rater G1 (andere Familie, 70 Karten) liegt **näher an R2 als an F1** (ICC 0,966 gegen 0,905; große Sprünge 5,7 % gegen 18,6 %). F1 ist der Ausreißer-Lauf. (b) Die Läufe-Verzerrung ist **kartenartabhängig** (Kreaturen −7,53, Nicht-Kreaturen −2,49, Länder +2,85), ein einzelner Skalar je Rater korrigiert sie nicht. (c) Die Kriterien verschieben sich gegenläufig (T −4,70, F −2,77 gegen R +3,06, K +2,89, D +4,39); der Niveau-Versatz entsteht im freien H-Schritt.

## 1. Inventar der Bewertungs-Artefakte

Alle Pfade unter `data/research/`, wenn nicht anders genannt. „Stand“ bezeichnet, ob die Daten im Studio sichtbar sind oder nur als Evidenz liegen.

| Artefakt | Inhalt, Herkunft | n | Stand |
|---|---|---|---|
| `chulane_rubric_20261114/` (v1) | Guide v1, `ratings.csv`, `summary.csv`; drei automatische Rater R1 bis R3, Kriterien E F T R W (0 bis 4), H 1 bis 10, 60er Pilot plus 15 Chargen, Seed 1114; 10 feste Anker im Pool | 922 Karten, 2.736 Zeilen | eingefroren, Anker-Quelle für v2 |
| `chulane_rubric_v2_20261118/` `GUIDE_v2.md`, `anchors.*`, `prompt_template.md`, `facts_spec.md`, `patterns_spec.md`, `output_schema.json` | Guide 2.1 (0 bis 100, Schritt 5; E F T R K D, H; Fakten, Muster, Pflichtfelder `rule_claims` mit Zitat) | – | Eingabe aller v2-Läufe |
| `pilot_ratings.jsonl`, `pilot_sample.json` | v2-Pilot: H1, H2 (kleine Stufe), S1, S2 (große Stufe), je 63 Karten plus 8 Retest; v2.1 T1, T2 (17 Karten je Rater) | 318 Zeilen | Evidenz, nicht im Studio |
| `fullrun_ratings.jsonl` | **Lauf F1**: Vollauf Guide v2.1, große Stufe, 132 Chargen zu 7 Karten | 922 | Studio: `data/card_understanding/card_understanding_v2_1.jsonl` (ein Lauf je Karte) |
| `fulldrift_ratings.jsonl` | **Lauf F2**: Drift-Test, gleiche Rubrik und Stufe, 7 Chargen zu 7 | 49 | Evidenz (Drift 5a) |
| `second_run_20261122/` | **R2 Welle 1**: zweite Bewertung, 3 Chargen zu 100 Karten, Rohdaten `rr_output_1..3` | 300 | Evidenz |
| `second_run_full_20261122/` | **R2 Welle 2** (622 Karten, 7 Chargen zu 88 bis 89, dazu Retest-Charge 8 mit 50 Karten), `pooled.jsonl` (F1 und R2, Mittel), Verweis-Treffer, Klassifikation, Regelclaim-Urteile, Laufprotokoll ohne Modellnamen. Rohausgaben von Welle 2 sind nicht im Repo | 922 gepoolt | **Studio-Anzeige**: H_pooled aus `pooled.jsonl` (Owner 2026-11-22, `src/commander_lab/studio/understanding_field.py`), ohne Gewicht im Stärke-Index |
| `audit/audit_A_flagged.jsonl`, `AUDIT_A_ratings.md` | **Audit A**: 230 Karten (Spitze 100, Boden 60, Grenzbereich 70) von einem Prüfer bewertet, 35 als zweifelhaft markiert | 230 / 35 | Studio zeigt die Prüfer-Zweifel (`card_understanding.load_audit`) |
| `audit/AUDIT_D_rule_claims.md`, `audit_D_rule_claims.jsonl`, `audit_result.jsonl` | **Regelclaims**: Zufallsstichprobe 100 (alle richtig), 40 von Hand (38 richtig) | 100 / 40 | Studio zeigt die Befunde |
| `audit/independent_rater_ratings.jsonl` | **G1**: dritter, unabhängiger Rater **anderer Modellfamilie**, 70 geschichtete Karten (Spitze 18, Boden 15, Grenzbereich 15, Länder 9, übrige 13) | 70 | Evidenz |
| `audit/GUIDE_v2_2_delta_DRAFT.md`, `guide_v22_test_ratings.jsonl` | **Guide-v2.2-Delta** (Entwurf) und Testlauf: 35 markierte Karten plus 35 Kontrollen | 70 | nicht angewendet |
| `audit/GUTACHTEN_C_gesamtrating.md` | Gutachten zum (inzwischen entfernten) Gesamtrating: Doppelzählung H, Validierungsfragen | – | historisch |
| `PILOT_REPORT.md`, `calibration_plan.md` | Pilotbericht und vorab festgelegte Schwellen von v2 (1a bis 8c) | – | Quelle der Schwellen 3a, 5a |
| `chulane_rubric_v3_20261123/` | Generator v2 (`facts_v2.jsonl`, `patterns_v2.jsonl`, Glossar, Seiten-Overrides, 12 Korrekturen G1 bis G12), `v3_baselines.json`, Phase-A-Skripte | 922 Blöcke | gemergt (#1768, #1769), **nie für einen Lauf benutzt** |
| `docs/analysis-reports/rating_second_run_*`, `rating_full_second_run_*` | Pläne und Ergebnisberichte der zweiten Bewertung (#1761, #1764) | – | Quelle von B1 bis B3 |
| `docs/analysis-reports/rating_v3_*` | v3-Plan (Ziele, Eingriffe I1 bis I6, Pilot, Vollauf, Kriterien S1 bis S9), Berichte A1 (Forensik), A2 (Kartenblock-Defekte), B (Recherche) | – | gemergt (#1768), **kein Lauf** |
| `scripts/analysis/rating_v3_eval.py` | Auswertung v3 mit Freeze-Wächter, Verweis-Scan, S1 bis S9, Entscheidungsregeln; Tests `tests/unit/test_rating_v3_*` | 2.000 Zeilen | gemergt (#1770), wartet auf Manifest und Guide v3 |
| `data/card_understanding/card_understanding_v2_1.jsonl` und `src/commander_lab/studio/card_understanding.py` | Studio-Datensatz „Kartenverständnis (Modellurteil)“, Version v2.1, nur Chulane | 922 | Studio |

**Zustand von v3.** Plan (#1768), Generator v2 (#1769) und Auswerteskript (#1770) sind gemergt, ein Modellnamen-Wächter (#1812) ebenso. Es gibt **keinen** `GUIDE_v3.md`, kein Pilot-Manifest, keine v3-Ausgabe und seit 2026-11-23 02:38 UTC keinen Kommentar mehr in #1404 (Issue geschlossen). Die in §8 des v3-Plans vorgesehenen Schritte 3 bis 7 wurden nicht ausgeführt. v4 setzt genau dort an (Reuse-first, AGENTS.md §9); jede Abweichung steht im Plan v4.

**Zur Datengrundlage.** F1-Kriterien liegen für alle 922 Karten roh vor. Für R2 Welle 2 sind die Rohausgaben nicht eingecheckt; die Kriterien von R2 werden als `2 · gepoolt − F1` rekonstruiert (gepoolt = einfaches Mittel). Gegenprobe an den 300 Rohzeilen von Welle 1 (1.800 Kriterienwerte): größter Fehler 0,0.

## 2. Nachrechnung der Befunde 1 und 2

### 2.1 Befund 1: Lauf-Vergleich F1 gegen R2 (n = 922)

| Kennzahl | Owner-Befund | nachgerechnet |
|---|---|---|
| mittlere \|ΔH\| | 9,2 | **9,16** |
| Median \|ΔH\| | 10 | **10** |
| Anteil \|Δ\| ≥ 15 | 29 % | **28,9 %** (266/922), Wilson 95 % [26,0; 31,9] |
| Maximum \|Δ\| | 40 | **40** |
| Verzerrung R2 − F1 | −4,7 | **−4,73** [−5,46; −4,05] (Bootstrap über Karten) |
| ICC(2,1) | – | 0,818 [0,794; 0,841]; Spearman 0,829 |
| Mittel / SD | – | F1 30,72 / 18,79; R2 25,99 / 20,32 |

Welle 1 und Welle 2 von R2 unterscheiden sich kaum (Verzerrung −5,20 und −4,50; Anteil ≥ 15 31,0 % und 27,8 %): Der Abstand hängt nicht an einer der beiden Wellen.

**Drift-Test.** Auf 49 Karten gleicher Bedingungen (F1 gegen F2): mittlere |Δ| 5,10, 3 von 49 (6,1 %) ≥ 15, ICC 0,93, Verzerrung −1,22 [−3,37; +0,71]. Auf **denselben 49 Karten** liegen F1 und R2 bei 9,49, 15 von 49 (30,6 %) ≥ 15 und −5,61 [−8,67; −2,55]. Die Wiederholung von R2 (Retest-Charge 8, 50 Karten, aus dem Ergebnisbericht von Welle 2, B3) streut mit SD/√2 = 3,93 ähnlich wenig, der Abstand F1–R2 auf denselben Karten ist dagegen 7,25. Lesart: Innerhalb **einer** Bedingung ist das Urteil stabil (ICC 0,93 bis 0,96); zwischen den **Bedingungen** (Chargen zu 7 gegen 88 bis 100, Ankerzeilen, Rahmen; v3-Bericht A1) liegt der Versatz. Der offizielle Drift-Test war zu freundlich als Maß für die Reproduzierbarkeit über Verfahren hinweg, aber als Test-Retest korrekt gerechnet. Deshalb legt v4 die Verfahrensbedingungen für alle Rater fest und prüft Retest **und** Rater-Übereinstimmung getrennt.

### 2.2 Befund 2: Lage auf der Skala und Kartenart

Gebinnt nach H_pooled (Mittel beider Läufe; Binnung nach einem Einzellauf verzerrt durch Regression zur Mitte):

| H_pooled | n | mittlere \|Δ\| | Anteil ≥ 15 [Wilson 95 %] | Verzerrung R2 − F1 |
|---|---|---|---|---|
| 0 bis < 10 | 133 | 5,08 | 5,3 % [2,6; 10,5] | −4,17 |
| 10 bis < 30 | 399 | 9,61 | 32,6 % [28,2; 37,3] | −6,85 |
| 30 bis < 45 | 198 | 11,84 | **39,9 %** [33,3; 46,8] | −4,52 |
| 45 bis < 65 | 143 | 9,27 | 30,8 % [23,8; 38,8] | −0,87 |
| 65 bis 100 | 49 | 5,51 | 12,2 % [5,7; 24,2] | −1,02 |

- **H 30 bis 65 (65 eingeschlossen; die Tabellenbänder oben enden bei < 65, dort 36,1 % mit n = 341):** 35,1 % [30,3; 40,2] (n = 353) nach gepooltem H; **41,5 % [36,9; 46,2]** (n = 434) nach F1 allein. Die vom Owner genannten 36 bis 44 % liegen in diesem Bereich; welche Zahl gilt, hängt von der Binnung ab. Beide sagen dasselbe: Hier springt etwa jede dritte bis zweite Karte um ≥ 15. **Gegenüber dem Band 10 bis < 30 (32,6 % [28,2; 37,3]) ist die Mitte als Ganzes aber nicht erkennbar unschärfer;** der Höchstwert liegt im Band 30 bis < 45.
- **Einschränkung 1:** Das Band 10 bis 30 ist fast so unscharf (32,6 %). Am unteren Rand drückt der Skalenboden: 20,5 % aller Karten haben H_pooled ≤ 10, 157 Karten stehen bei beiden Läufen ≤ 10. „Länder und Tiefe sind stabil“ ist zum Teil eine Bodeneffekt-Aussage.
- **Kartenart:** Länder 9,2 % [4,3; 18,7] (n = 65), Spells 30,3 % [27,4; 33,5] (n = 857), Kreaturen 36,2 % (n = 478), Nicht-Kreaturen 23,0 % (n = 379). Die Verzerrung R2 − F1 ist **Kreaturen −7,53 [−8,49; −6,59], Nicht-Kreaturen −2,49 [−3,58; −1,44], Länder +2,85 [+1,15; +4,69]**; Kreatur gegen Nicht-Kreatur −5,04. Ein einzelner Skalar je Lauf kann das nicht heilen.

## 3. Nachrechnung der Befunde 3 bis 5

### 3.1 Befund 3a: Überbewertungen in beiden Läufen?

Von den 35 vom Audit markierten Karten haben 26 die Art „H zu hoch“ (Prüfer-Spanne `proposed_H_low/high`, ein Modellurteil, keine Wahrheit):

| | F1 | R2 |
|---|---|---|
| über der Obergrenze der Prüfer-Spanne | **26 von 26** (Auswahlkriterium) | **3 von 26** |
| innerhalb der Spanne | 0 | 12 |
| unter der Untergrenze | 0 | 11 |
| Mittel (H − Obergrenze) | +11,9 | −10,8 |

Befund: Die vom Audit benannten Überbewertungen (Körper ohne Funktion, Einmal-Bounce, „zweite Karte“-Zähler) stecken **in F1**, nicht „in beiden Läufen“. R2 sitzt im Mittel 10,8 unter der Obergrenze, also teils unter der Prüfer-Spanne; das Mittel beider Läufe liegt etwa auf der Obergrenze (+0,5). Zwei Vorbehalte: Die Karten sind **nach F1 ausgewählt**, ein Teil der Differenz ist Regression zur Mitte; und R2 hat eigene Versatz-Muster (Kreaturen −7,5). Für v4 folgt: Die Fehlermodi bleiben als benannte Modi im Guide (sie sind aus der Kartenfunktion regelbasiert prüfbar), werden aber nicht mit den F1-Werten „kalibriert“.

### 3.2 Befund 3b: Überkorrektur von Guide v2.2

| 35 Kontrollkarten (nicht markiert) | mittlere \|Δ\| | Anteil ≥ 15 [Wilson 95 %] | Verzerrung |
|---|---|---|---|
| v2.2 gegen F1 | 7,86 | **17,1 %** [8,1; 32,7] (6 von 35) | −5,00 [−8,00; −2,29] |
| **R2 gegen F1, dieselben Karten (faire Basis: ein frischer Lauf)** | 9,86 | **40,0 %** [25,6; 56,4] (14 von 35) | −6,43 [−10,14; −2,71] |
| v2.2 gegen H_pooled | 6,93 | 8,6 % [3,0; 22,4] (3 von 35) | −1,79 [−4,57; +0,79] |

Die Aussage „17 % statt 6 % natürlicher Drift“ vergleicht mit dem Drift-Test (gleiche Bedingungen). Ein neuer Guide ist aber ein **anderes Verfahren**, die passende Basis ist der Abstand zweier Läufe verschiedener Verfahren. Dagegen wirkt v2.2 auf den Kontrollen **nicht auffällig**; es verhält sich wie ein dritter Lauf. Die Stichprobe ist klein, nicht zufällig (Zielgruppe der Regeln) und das Mittel der markierten Karten fällt um −14,0; qualitative Überkorrekturen (echte Funktion von 60 bis 70 auf 25 bis 30) sind im Pilot-Bericht benannt und bleiben zu prüfen. **v4 behandelt das Delta als zu prüfenden Vorschlag** (Plan §6) und misst die Überkorrektur an Kontrollkarten gegen das Panel-Mittel, nicht gegen den Drift-Test.

### 3.3 Befund 3c: Kriterien-Verschiebung zwischen den Läufen

Mittlere Differenz R2 − F1 je Kriterium: E −0,25, F −2,77, T −4,70, R +3,06, K +2,89, D +4,39. Die Verschiebungen heben sich zum Teil auf; H liegt zusätzlich bei gleichen Kriterien um etwa 4,7 tiefer (v3-Bericht A1, Lauf-Dummy). Je Kriterium stimmen die Läufe so überein: ICC(2,1) E 0,816, F 0,886, T 0,812, R 0,828, K 0,866, D 0,858; Anteil ≥ 15: E 24,4 %, F 17,9 %, T 26,1 %, R 21,1 %, K 18,8 %, D 16,5 %. **T und E sind die unreliabelsten Kriterien**, F ist am stabilsten.

### 3.4 Befund 4: H aus den Teilkriterien

| Kennzahl (n = 922) | F1 | R2 (rekonstruiert) |
|---|---|---|
| R² von H auf E, F, T, R, K, D | **0,905** (5-fach-CV 0,903) | 0,917 |
| nur E, F, R | 0,869 | – |
| Gewichte E / F / R / K / T / D | 0,336 / 0,313 / 0,313 / 0,188 / 0,108 / **0,018** | 0,419 / 0,320 / 0,286 / 0,126 / 0,079 / −0,036 |
| Rest-SD von H | 5,79 | 5,86 |
| R² der Lauf-Differenz ΔH auf die Kriterien-Differenzen | 0,735 | |

H ist praktisch eine lineare Formel aus E, F, R (D fast ohne Gewicht). Das bestätigt den Befund 4. **Aber:** Der Rest ist reproduzierbar: Korrelation der Residuen zwischen F1 und R2 **0,536**; auf den 70 Karten von G1 (andere Familie) korrelieren die Residuen G1–F1 0,601 und G1–R2 0,773 (F1–R2 auf denselben Karten 0,648). Dieser Rest kann echte ganzheitliche Information sein oder gemeinsames Modellwissen (auch Beliebtheit; nicht trennbar, AGENTS.md §3). Verlässlichkeit: Die Formel-H (Gewichte von F1) hat zwischen F1 und R2 ICC **0,868** gegen **0,818** beim freien H. Auf den 70 G1-Karten: Formel-H ICC G1–F1 0,933, G1–R2 0,963; freies H 0,905 und 0,966.

Entscheidung für v4 (Plan §4): Der veröffentlichte Wert ist H aus den Kriterien (transparent, verlässlicher). Das freie H bleibt ein **Nebenfeld** mit eigener Streuung, damit die Frage „trägt der Rest Information?“ messbar bleibt und nicht per Setzung entschieden ist.

### 3.5 Befund 5: Anker

| Messung | Anker-MAE H | Quelle |
|---|---|---|
| v2.1, T1/T2 (Mittel zweier Rater, 10 Anker) | **10,35** | `pilot_ratings.jsonl` |
| v2, S1/S2 (große Stufe) | 10,75 | dto. |
| Vollauf F1 (ein Lauf) | 9,10 | `fullrun_ratings.jsonl` |
| R2 (blind) | 7,60 | `pooled.jsonl` |

Fehlerträger (alle Zeilen der großen Stufe, S1, S2, T1, T2; Mittel je Karte): Counterspell (Rater 38,8 gegen fest 67), Command Tower (75 gegen 100), Cultivate (57,5 gegen 44); zusammen **63,2 %** des Gesamtfehlers (MAE aller zehn Anker 10,56), ohne sie MAE 5,56. Je Ratersatz getrennt (`p1_verify_claims.json`, `anchors_h_fixed_v1.split_*`): T1/T2 60,9 %, ohne die drei 5,79; S1/S2 65,6 %, ohne die drei 5,29. Der Wert 10,35 ist reproduziert, die Schwelle 3a (10) knapp verfehlt; die Vollläufe liegen darunter, messen aber anders (F1 sah bei 36 von 46 Ankerzeilen die eigene Zeile, v3-Bericht A1). Die drei Abweichungen sind in `PILOT_REPORT.md` §3 Chulane-spezifisch begründet (Counterspell: UU in drei Farben und kein Planbezug; Command Tower: kein Motorteil). Die „festen“ v1-Werte sind Konsens dreier v1-Rater auf der alten Skala (H 1 bis 10), also beliebtheitsnah und auf der Skala des freien H. Entscheidung zu Frage 7: Plan v4 §7.

### 3.6 Weitere Unterlagen-Befunde

- **Unabhängigkeit von Lauf 2:** In den Quellberichten durchgehend „UNKNOWN“ (Modellfamilie und Dateizugriff nur Selbstauskunft, A3/A3w); ein Beliebtheitsleck über Webzugriff ist bei R2 möglich (v3-Bericht A1). Das Repo kann es nicht klären.
- **Chargen zu 7 Karten (F1):** 132 Chargen, Ankerzeile der eigenen Karte sichtbar bei 36 von 46 Ankerkarten (v3 A1); ein Chargen-Effekt auf F1 ist nicht gemessen. R2: 88 bis 100 Karten je Instanz, leichter Positionseffekt (ρ −0,35 in Charge 6, A1 §2.4).
- **Regelclaims:** 100 von 100 Zufallsstichproben richtig (Wilson 96,3 bis 100 %); in der Handprüfung 38 von 40, ein Fehler. Das Zitat-Verfahren trägt.
- **Blindheit:** Rater sahen nur Fakten, Muster, Guide. Beliebtheitssprache: kleine Stufe 5 von 126 (v2-Pilot), große Stufe 0 von 126; Gesamtscan der Läufe 3 echte Aussagen in 922 Ausgaben (Gutachten C). Modellwissen über Beliebtheit lässt sich nicht ausschließen.

## 4. Verdikt je Befund des Owners

| Nr | Befund | Verdikt | Wo |
|---|---|---|---|
| 1 | F1↔R2: mittlere \|ΔH\| 9,2, Median 10, 29 % ≥ 15, Maximum 40, Lauf 2 −4,7; Drift-Test zu freundlich | **bestätigt**; Drift-Test misst Wiederholung unter gleichen Bedingungen, nicht die Reproduzierbarkeit über Verfahren | §2.1 |
| 2 | Mitte am unschärfsten (36 bis 44 %), Länder 9 %, Spells 30 % | **zum Teil bestätigt**: Band 30 bis < 45 am unschärfsten (39,9 %); die Mitte 30 bis 65 insgesamt (35 bis 42 % je nach Binnung) liegt im Intervall des Bands 10 bis < 30 (32,6 %); Länder 9 % und Spells 30 % bestätigt; Boden-Effekt unten | §2.2 |
| 3 | systematische Überbewertungen „in beiden Läufen“; v2.2 überkorrigiert Kontrollen (17 % gegen 6 %) | **Überbewertung teils bestätigt** (F1: 26 von 26, R2: 3 von 26, nicht „beide Läufe“); **Überkorrektur nicht gezeigt** (falscher Vergleichswert, n = 35) | §3.1, §3.2 |
| 4 | R² 0,905, H fast redundant | **Zahlen bestätigt** (R² 0,905, D-Gewicht 0,018); „fast redundant“ **nur mit Einschränkung**, weil der Rest zum Teil reproduzierbar ist (r 0,54 bis 0,77); Formel-H verlässlicher (0,868 gegen 0,818) | §3.4 |
| 5 | Anker-MAE 10,35 durch drei Anker; Lauf 2 ungeprüft; Chargen zu 7 | **bestätigt** (10,35 = T1/T2; drei Anker 61 bis 66 % je Ratersatz, 63,2 % über alle Zeilen der großen Stufe); Unabhängigkeit ungeprüft belegt | §3.5, §3.6 |

## 5. Grenzen dieser Nachrechnung

- Die Nutzungsdatei (`usage_holdout.jsonl`) liegt nicht im Repo; Aussagen zur Nutzungs-Korrelation (v3-Plan S7) sind hier nicht neu gerechnet, sondern aus `v3_baselines.json` übernommen und gelten als Quelle der Zahlen im Plan v4. Den Ersatzmaßstab aus der eingecheckten Inklusions-CSV legt `p3_usage_measure.py` fest (Plan v4, E6; 414 von 922 Karten gedeckt).
- Die R2-Kriterien von Welle 2 sind rekonstruiert (§1); H und die Differenzen beruhen auf Rohwerten.
- Die Prüfer-Spannen des Audits sind Modellurteile. Sie dienen als Hinweis, nicht als Maßstab; „zu hoch“ heißt hier „über der Spanne eines Prüfers“.
- Alle Stichproben der Evidenz-Läufe (G1, v2.2-Test) sind nicht zufällig; ihre Intervalle sind breit und werden so genannt.

## 6. Reproduktion

```
python3 data/research/chulane_rubric_v4_20261204/scripts/p1_verify_claims.py
sha256sum data/research/chulane_rubric_v4_20261204/p1_verify_claims.json
```

Zweiter Lauf: byte-gleich (geprüft am 2026-12-04). Das Skript importiert `icc21_k` und die Bootstrap-Hilfen aus `scripts/analysis/rating_v3_eval.py` (Wiederverwendung) und ändert keine Schwelle.
