# Rating v4 Final — Einarbeitung (Schritt 1 von 3)

Refs #2108. Abschlussstand: Verfahrensfestlegung, Guide, Auswertungen und ausgewiesene Rohdatenstichproben gelesen. Keine Methodenbewertung, keine Änderungen an eingefrorenen Daten, keine Lektüre der Prüf-/Gegenprüfungskommentare.

## Gegenstand und Zweck

Bewertet wird der funktionale Beitrag jeder Karte zu einem optimierten Chulane-Commander-Deck an einem Vierertisch in Bracket 3 (maximal drei Game-Changer-Karten, keine schnellen unendlichen Kombos in Zug 3). Kein allgemeines Kartenranking, kein Preis-, Beliebtheits- oder Spaßurteil. Referenz: 99 Karten neben dem Commander, 36 Länder, 41 Kreaturen und 22 sonstige Sprüche; 30 Nichtländer mit Mana Value höchstens 2. Der Spielplan ist frühe Beschleunigung/Farbkonsistenz (Züge 1–3), Aufbau und Schutz des Cast-/Land-Engines (4–6), dann redundante Engines und gegen drei Gegner skalierende Abschlüsse (6+). Der Commander zieht beim Wirken eines Kreaturenspruchs eine Karte und erlaubt einen Landdrop aus der Hand; für drei Mana und Tappen kann eine eigene Kreatur auf die Hand zurückkehren. Die Cast-Fähigkeit löst vor Eintritt der Kreatur auf, Blink ist kein erneutes Wirken.

Das vorgesehene Studio-Feld ist ein URTEIL mit Hauptwert H und Schärfeangabe, kein Indexgewicht und kein Preis-, Nutzungs- oder Simulationsinput. Übernahme nur nach bestandenem Vollauf; archivierte Vorversionen bleiben erhalten.

## Festgelegtes Verfahren

Die endgültige Fassung ersetzt die frühere komprimierende Formel und die eigenständige Mehrspielerachse; Mehrspielerwirkung steckt jetzt in K1. Bewertet werden je Karte unabhängig:
- K1: funktionale Rollenwirkung am Vierertisch, einschließlich Skalierung.
- K2: tatsächliche Mana-/Tempoeffizienz inklusive zusätzlicher Kosten und Geschwindigkeit.
- K3: spezifische Synergie bzw. Anti-Synergie mit dem Commander, −40 bis +40, neutral exakt 0 (auch universelle Nichtkreaturen und Länder ohne spezielle Synergie).
- K4: Bodenwert und Verlässlichkeit ohne Commander und Nischenpakete.
- K5: Stärke relativ zu realistischen Alternativen desselben Deckslots.
- N_risk: aktive Kosten/Nachteile (z. B. Farbstrain, Symmetrie, Wipe-Risiko, getappter Eintritt), nur Abzug.
- G_hol: freies Gesamt-Bandurteil zuletzt, unabhängig von Formel, diagnostisch.

Alle außer K3 auf 0–100; Einzelwerte in Fünferschritten. Erst alle Kartenflächen, Regeltexte und Rulings lesen, dann je Kriterium kurze Notiz vor der Zahl; konkrete Funktion statt bloßer Körpergröße. Eingabe besteht aus Kartenblock, Guide und allgemeinem Spielwissen; keine Preise, Nutzung, Altwerte, Ranglisten oder chargeninternen Vergleiche. Regelbehauptungen mit wörtlichem Zitat (Kartenblock/Commander/Guide-Zähl- oder Timingregel), Musterhinweise einzeln als korrekt/falsch/irrelevant einstufen, Unsicherheit ausdrücklich markieren statt mit Standardwert ersetzen. Ausgabe JSONL je Karte in Eingabereihenfolge: oracle_id, reason, confidence, uncertainty, rule_claims, pattern_check, notes, scores.

Bänder des freien Urteils: S 90–100, A 75–89, B 60–74, C 45–59, D 25–44, F 0–24. Reine Körper ohne Funktion: K1 ≤20, K2 ≤40, K3=0, K5 ≤25, G_hol ≤25 (MV≤2) bzw. ≤30. Nicht nutzbarer Text zählt nicht. Einmaliger Nichtkreaturen-Handbounce: K3 ≤10, K5 ≤50, G_hol ≤50; Blink K3 ≤0, G_hol ≤45. Mehrflächenkarten mit unabhängiger Kreaturenseite werden als Ganzes beurteilt, nicht pauschal als Einmal-Bounce gekappt. Textzwillinge sollen identisch bewertet werden. Zweite eigene gezogene Karte pro Zug ist kein Pro-Cast-Engine (K3 ≤15, K1/G_hol ≤60); Pro-Draw-Trigger können deutlich höher liegen, mit Manakosten K3 ≤20. Tatsächlich zahlbare Fallback-Kosten verwenden. Symmetrie nur bei zwangsweiser Wirkung auf alle; keine Aufwertung allein durch frühe Zweikarten-Infinite-Kombo. K4-Zielverfügbarkeit für alle Kartentypen: dauerhafte breite Entfernung 85–100, Einmal-Bounce 65–75, bedingungslose Gegenzauber 75–85.

### Aggregation

Drei unabhängige frische Instanzen derselben Familie auf hoher Stufe, getrennt zufällig zusammengesetzte und sortierte Chargen; Zwillinge und Dominanzpaare getrennt. Keine drei unterschiedlichen Stufen oder Familien. Kriteriumsweise Panel-Mediane:
- Sprüche: G_core = 0,30 K1 + 0,25 K2 + 0,20 K4 + 0,25 K5.
- Länder: G_core = 0,30 K1 + 0,30 K2 + 0,15 K4 + 0,25 K5.
- Δ_syn = 0,45 K3 bei K3 ≥0, sonst 0,80 K3.
- G_raw = clip(G_core + Δ_syn − 0,18 N_risk, 0, 100).
- Veto 1: K3 ≤−30 oder K1=0 → höchstens 15.
- Veto 2: Kreatur K1 ≤20 und K3 ≤0 → höchstens 25 bei MV≤2, sonst 30.
- H = round(G_ref), ganzzahlig; G_hol-Median minus G_ref bleibt Konsistenzdiagnose.

### Versuchsanordnung und Abnahme (Soll)

P-A: 100 Karten (16 verdeckte Anker, 84 Nichtanker); P-B: Retest der 84 Nichtanker, nur nach Bestehen, neue Chargen. Pilot: 7 bzw. 6 Chargen à 14–15 pro Rater. Stratifizierung der 84: FM1 8, FM2 6 (inkl. echtem Blink), FM3 4, Zwillinge 6, Dominanz 14, Mehrflächen 4, Länder 10, Spitze 8, neutrale Kontrolle 12, Mitte 12. 16 verdeckte Anker über sechs Bänder (12 Sprüche, 4 Länder); 16 harte Dominanzpaare ohne Nutzungsdaten, mindestens 8 im Pilot abgedeckt. Keine Poolkartennamen im Guide außer Commander. Pilotseed aus ersten acht Hex-Zeichen des Merge-SHA der Vorabfestlegung. Vollauf 922, 58 Chargen je Rater (174 Instanzen); Retest 93, sechs Chargen je Rater (18 Instanzen), Seed 20261207.

| Gate | Vorab festgelegtes Soll |
|---|---|
| G1 | Nichtanker-SD ≥18, max ≥90, min ≤5 |
| G2 | ICC(2,1) ≥0,88, 95%-UG ≥0,82; mittlerer Spearman ≥0,89, Minimum ≥0,85 |
| G3 | Paarmittel großer Differenzen (≥15 bzw. ≥0,75 SD) jeweils ≤8%; Einzelpaar max 10% |
| G4 | ICC ≥0,94, Sprünge ≥15 ≤3%, absoluter Versatz ≤2 |
| G6 | Anker-MAE ≤6, Maximalfehler ≤15, keine Guide-Lecks |
| G7 | FM1–3 alle vertreten, Gesamtverstoß ≤10%, Zwillinge Δ≤10 (keine >15), null Dominanzinversionen |
| G8 | Kartenart-Versatz ≤0,15 SD oder absolut z≤2,5; Positionsdrift ≤1,5/10 (absolut t≤2,44) |
| G9 | Adventure-Kontrolle G_ref≥55; G_hol−G_ref berichtet |
| G10 | Keine Popularitäts-/Verweistreffer oder Schemafehler, wörtliche Zitate ≥98% |
| G11 | Nur Vollauf: ΔSpearman vs. v2.1 ≥−0,05, 95%-UG ≥−0,15 |

G5 ist in dieser Festlegung nicht aufgeführt. Alle Gates vor Adjudikation. A8 verlangt Manifest-, Eingabe- und Prompt-Hashes vor Lauf, Ausgabe-Hashes und fixierte Abweichungsliste vor Auswertung. Vollauf: Bei Einzelrater-Spannweite ≥15 blinder Schiedslauf in Gruppen bis 10; nur objektiv belegter Fehler streicht eine Bewertung, echter Ermessensdissens bleibt unscharf. Regelclaim-Audit 80 zufällige Claims (Seed 20261208). Absicherung laut Plan: vorangegangener Fremdfamilienlauf X1, Konkordanz mit eingefrorenen Altwerten und Frozen Usage Holdout nach Freeze, anschließend unabhängige Schlussgegenprüfung. Soll-Übernahme: deterministischer Bau von `data/card_understanding/card_understanding_v4.jsonl` (922, scharf/mittel/unscharf) und Integration in `card_understanding.py`, `understanding_field.py`, Studio-UI.

## Quellen für diesen Zwischenstand

- `docs/analysis-reports/rating_v4_plan_nachtrag4_final_20261205.md` (gesamte Festlegung, §§1–3)
- `data/research/chulane_rubric_v4_20261204/final/GUIDE_v4_final.md` (gesamter Guide)

## Ist-Stand des Vollaufs (Auswertung und Laufprotokoll)

Die Ergebnisdatei liegt tatsächlich unter `data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_run/auswertung/result_fullrun.json`. Sie wurde als JSON gelesen; 922 Kartenobjekte, 16 Anker, 906 Nichtanker, 11 Streitfälle vor Schiedslauf. Schärfe vor und nach: 853 scharf, 58 mittel, 11 unscharf. Die Datei enthält je Oracle-ID Kartenart, MV, Kriterienmediane, Einzelrater-G_ref, Streuung/Spannweite, H, G_raw, G_ref, G_hol-Median, Konsistenzdelta, repräsentative Begründung/Notizen/Regelzitate, Konfidenz, Unsicherheit, Veto- und Adjudikationsfelder sowie Vorher-Werte.

| Gate | Gespeicherter Ist-Wert (keine eigene Nachrechnung) |
|---|---|
| G1 | Nichtanker-SD 22,847; min 0, max 100; Gesamtmittel 28,49 |
| G2 | ICC 0,9823 (95% 0,9798–0,9844); Spearman Mittel 0,9746, min 0,9736 |
| G3 | Sprünge ≥15 im Paarmittel 0,52%, max 0,66%; SD-skaliert 0,26%, max 0,44% |
| G4 | 93 Karten; ICC 0,9892; null Sprünge ≥15; Versatz −0,67 |
| G6 | 16 Anker; MAE 2,969, max 10; keine Guide-Lecks |
| G7 | FM1/2/3: 44/10/6, null Verstöße; 16 Dominanzpaare, null Inversionen; 7 Zwillingspaare, keines >10 |
| G8 | Kartenartkontraste −0,0273 bis +0,0275 SD; Positionssteigungen −0,2067 / +0,1485 / +0,584 pro 10; t 1,1272 / 0,7134 / 3,0922 |
| G9 | Adventure-Kontrolle 66,85; Konsistenz-MAD 4,663, mittleres Delta 1,573; 54 Fälle >12 laut Feld consistency_gt12_n |
| G10 | 0 Schema-/Verweisfehler; 6053/6053 wörtliche Zitate |
| G11 | 414 Nutzungs-Matches; Spearman 0,6483 vs. 0,6095; Delta +0,0388 (95% 0,0072–0,0687) |

Alle zehn erforderlichen Gates stehen auf erfüllt, failed_gates und unknown_required_gates sind leer. Trotzdem ausdrücklich **passed=false**, decision **kein Schluss (Sperre: A8)**. Das numerische Ergebnis ist daher nicht gleichbedeutend mit einer Freigabe. Die dokumentierte Ist-Panelbesetzung weicht von der geplanten Einfamilienbesetzung ab: Familie A R1:1–58, R2:1–58, R3:1–23; Familie B R3:24–58 und alle 18 Retestchargen. Vier Sitzungsabschnitte. Sieben A8-Abweichungen: zwei ID-Übertragungsfehler mit blindem Neustart, ein Fehlalarm der Sprachprüfung mit blindem Neustart, zwei vor Ausgabe abgebrochene Chargen, Sitzungsübergabe in derselben Familie, Familienwechsel, Umgebungsneustart vor Ausgabe. Drei ungültige Erstversuche separat archiviert. Transkripte nicht im Repo, atime-Kontrolle nicht auswertbar; Blindheit im Protokoll als Indiz, nicht als kryptografischer Beweis bezeichnet.

Laut Laufprotokoll 174 Haupt- und 18 Retest-Ausgaben eingefroren; separate und gemeinsame SHA256-Listen vorhanden. Keine eigene Hashprüfung in diesem Schritt. Verzeichnis der Auswertung enthält außerdem Claim-Audit und Familien-/Sitzungssplits. Ein Schieds-Eingabeverzeichnis existiert; die 11 Streitfälle und unveränderten Schärfezahlen belegen noch keinen abgeschlossenen Schiedslauf.

Quellen: `data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_run/auswertung/result_fullrun.json`, `data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_run/run_log_fullrun.json`, Verzeichnislisten unter `data/research/chulane_rubric_v4_20261204/final/fullrun/` und `data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_run/`.

## Pilot, weitere Auswertungsartefakte und Rohdatenstichproben

P-A: 100 Karten, 97 scharf/3 mittel/0 unscharf, ICC 0,9901 auf 84 Nichtankern, keine großen Sprünge, Anker-MAE 2,65, 11 Dominanzpaare geprüft. Alle acht erforderlichen Gates erfüllt, dennoch passed=false/A8-Sperre. P-B: 84 Retestkarten, ICC 0,991, null Sprünge ≥15, MAD 2,452, Versatz −0,218; alle neun erforderlichen Gates erfüllt, ebenfalls passed=false/A8-Sperre. G11 in beiden Pilotauswertungen nicht erforderlich und unbekannt. P-A wurde nach Sitzungsabbruch vollständig neu ausgeführt; P-B hatte Übergabe, Familienwechsel bei R3, angepasste Werkzeugbezeichnungen und drei Schema-Reruns mit zusätzlichem Schema-Lesehinweis, nachdem das erste G4-Ergebnis bereits bekannt war. Dies ist der dokumentierte Ablauf, keine eigene Beurteilung.

Quellen:
- `data/research/chulane_rubric_v4_20261204/final/pilot/pilot_a_run/auswertung/result_pilot_a.json`
- `data/research/chulane_rubric_v4_20261204/final/pilot/pilot_b_run/auswertung/result_pilot_a_mit_retest_b.json`
- `data/research/chulane_rubric_v4_20261204/final/pilot/pilot_b_run/run_log_pilot_b.json`

Der Claim-Audit enthält 80 verschiedene Karten, maximal ein Claim pro Karte, stratifiziert 27/27/26 nach Rater, zwei blind prüfende Instanzen à 40 Claims und manuelle Bestätigung der nicht korrekten Fälle. Ergebnis: 80 wörtliche Zitate, 76 korrekt, 2 unpräzise, 2 falsch. Das ist eine Stichprobe, keine Vollprüfung aller Claims. Die Familien-/Sitzungsauswertung enthält unter anderem R3-Teilmengen 368/554 Karten, Panel-ICC 0,9839/0,9834; Retest-Aufteilung 45/48 Karten mit ICC 0,9889/0,9898. Konkordanz mit eingefrorenem v2.1 auf 922: Spearman 0,816 zu H_pooled, 0,8599 zu H_R2, MAD zu H_pooled 10,27. Ein Abgleich mit H_frei ist in dieser gelesenen Split-Datei nicht ausgewiesen.

Quellen:
- `data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_run/auswertung/claim_audit_fullrun_80.json`
- `data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_run/auswertung/family_session_splits.json`

### Rohdaten: gezielte, nicht repräsentative Stichprobe

Jeweils erste JSONL-Zeile aus R1-Charge 1 in P-A, P-B, Vollauf und Vollauf-Retest (vier Eingabe-/Ausgabepaare, drei unterschiedliche Karten). Eingaben haben seq, oracle_id, card, card_block. Der Block enthält Kosten, Typ, Farbidentität, Werte, Game-Changer-Status, Layout, Oracle-Text, Rollenhinweise, On-time-Cast-Wahrscheinlichkeiten (Landdrops, Farben bedingt auf Länder, gemeinsam), Peerzahlen/MV-Verteilung, ggf. Körpervergleich, Rulings, Musterhinweise und Commandertext. Ausgaben enthalten die im Guide beschriebenen Felder; die ID stimmt in den vier gelesenen Paaren überein. Kein Anspruch auf Repräsentativität oder vollständige Validierung.

| Phase | Karte | K1/K2/K3/K4/K5/N_risk/G_hol |
|---|---|---|
| P-A | Call to Heel | 35/45/10/55/30/20/35 |
| P-B | Solemn Offering | 35/30/0/60/15/10/30 |
| Vollauf | Call to Heel | 35/45/10/55/30/20/35 |
| Vollauf-Retest | Llanowar Elves | 75/90/25/70/85/15/85 |

Die Bounce-Karte zeigt wörtliche Claims zum Kartentext, Ruling und Commander sowie einen bestätigten Musterhinweis; das P-B-Beispiel hat keine Musterhits und eine leere pattern_check-Liste. Der Retest zeigt zusätzlich Körper-Peers im Input. Die genannten Werte sind einzelne Raterwerte, keine Panelwerte.

Exakte Stichprobenpfade (je Zeile 1):
- `data/research/chulane_rubric_v4_20261204/final/pilot/pilot_a_inputs/input_pilot_a_R1_1.jsonl`
- `data/research/chulane_rubric_v4_20261204/final/pilot/pilot_a_run/raterdir/output_pilot_a_R1_1.jsonl`
- `data/research/chulane_rubric_v4_20261204/final/pilot/pilot_b_inputs/input_pilot_b_R1_1.jsonl`
- `data/research/chulane_rubric_v4_20261204/final/pilot/pilot_b_run/raterdir/output_pilot_b_R1_1.jsonl`
- `data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_inputs/input_fullrun_R1_1.jsonl`
- `data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_run/raterdir/output_fullrun_R1_1.jsonl`
- `data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_retest_inputs/input_fullrun_retest_R1_1.jsonl`
- `data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_run/retestdir/output_fullrun_retest_R1_1.jsonl`

Weitere Stichprobe aus result_fullrun.json (erste drei Kartenobjekte): Storm Crow H=10/G_ref=9,55 (Kreatur), Veil of Summer H=79/G_ref=78,6 (Nichtkreatur), Escape Tunnel H=51/G_ref=51,45 (Land); alle drei scharf, n_rater=3, keine gestrichenen Rater. Damit sind unterschiedliche Kartenklassen und die Trennung von Einzelwert, Median und gerundetem Hauptwert sichtbar.

## Arbeitsstand und Grenzen

Vorliegend: verbindlicher Plan, Guide, Anker/Dominanzdateien, Schema, getrennte Eingaben und Ausgaben beider Piloten sowie Hauptlauf/Retest, Freeze-Listen, Auswertungen, Claim-Audit und Split-Auswertung. Die drei Auswertungsdateien melden trotz erfüllter erforderlicher numerischer Gates keine Freigabe wegen A8. Offen bzw. anhand dieser Unterlagen nicht als abgeschlossen belegt: Aufhebung der A8-Sperre, Schiedslauf der 11 Fälle, vollständiger H_frei-Abgleich, unabhängige Schlussgegenprüfung und Studio-Übernahme. Der vorgesehene Zielpfad `data/card_understanding/card_understanding_v4.jsonl` war auf diesem Branch beim direkten Abruf nicht vorhanden (404). Keine Aussage über andere Branches. Die Prüf-/Gegenprüfungskommentare auf #2108 wurden ausdrücklich nicht abgerufen. Keine Gate-Neuberechnung, keine vollständige Rohdaten-/Hashprüfung und keine Bewertung des Verfahrens.

Einarbeitung Schritt 1 abgeschlossen im beschriebenen Leseumfang. 
