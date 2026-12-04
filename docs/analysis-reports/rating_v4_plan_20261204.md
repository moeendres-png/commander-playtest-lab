# Kartenverständnis H: Vorab-Plan „Bewertung v4“ (Chulane, 2026-12-04)

- **Stand:** gebaut auf `main` @ `e3c5e923`. Refs #2108 (Tracking), #1404, #1167. Grundlage: [Bestand und Nachrechnung](rating_v4_phase1_bestand_20261204.md), [eigenes Bewertungsmodell](rating_v4_phase1_bewertungsmodell_20261204.md), der nie ausgeführte [Plan v3](rating_v3_plan_20261123.md) mit Generator v2 und Auswerteskript.
- **Owner-Auftrag (2026-12-04):** Die Karten werden so solide, reliabel und valide bewertet, wie es mit Modell-Ratern geht; eigene Entscheidungen im Rahmen des Auftrags (einschließlich der Anker-Frage 7) sind freigegeben und werden hier begründet.
- **Was dieser Plan tut:** Er legt Verfahren, Mengen, Formeln, Gates und Entscheidungsregeln fest, **bevor** es einen v4-Lauf gibt. Es gibt hier keinen Lauf, keine neue Bewertung und keine Änderung am Produkt. Schwellen, Mengen, Formeln und Regeln werden nach dem Öffnen der ersten v4-Ausgabe **nicht mehr geändert**. Abweichungen stehen nur in der Abweichungsliste (§12) und heißen „explorativ“. Schwellen werden nie gesenkt.
- **Verhältnis zu v3 (Reuse-first, AGENTS.md §9):** v4 **übernimmt** den Plan v3 (Ziele, Eingriffe I1 bis I6, Pilot, Vollauf, Kriterien S1 bis S9, Formel, Kettenregeln A1 bis A11) und das Auswerteskript v3. Was dieser Plan **ändert oder ergänzt**, steht in §11 (Änderungstabelle). Was dort nicht steht, gilt wie in v3. Auf v3-Abschnitte wird als „v3 §n“ verwiesen.
- **Modellnamen** stehen nicht im Repo (AGENTS.md §12). Rater heißen A, B, C (Panel) und X (andere Familie); Familie, Stufe und Modell-ID stehen im Laufprotokoll, dessen Inhalt und SHA-256 vor dem ersten Start als datierter Kommentar in #2108 gepostet werden (Belegpflicht; dort dürfen Modell-IDs stehen).

## Kurzfassung

1. **Ziel:** Ein Wert je Karte, der über Rater, Wiederholung und Chargen **reproduzierbar** ist, dessen Unsicherheit mitgeliefert wird und der von einem Rater einer **anderen Modellfamilie** bestätigt wird. „Richtiger“ ist nicht belegbar (v3 §0); belegt werden Verlässlichkeit, Konsistenz mit dem Guide, Verankerung, Blindheit und externe Nicht-Unterlegenheit.
2. **Verfahren:** Raster v4 mit den Kriterien E, F, T, R, K, **N** (Nachteil/Risiko, ersetzt D); **H wird aus den Kriterien berechnet** (v3 V3b: H = 0,3·E + 0,3·F + 0,2·R + 0,1·T + 0,1·K − 0,2·N), das freie H bleibt Nebenfeld. Panel A, B, C aus drei Modellstufen **einer** Familie, je Charge eine frische Instanz; Median je Kriterium. Dazu **X**, ein Rater einer anderen Familie, als Pflicht-Prüfung. Chargen zu höchstens 20 Karten mit vier verdeckten Ankerplätzen; Zusammensetzung und Reihenfolge werden randomisiert, Chargeneffekte ausgewiesen.
3. **Gates (Muss, alle vorab):** S1 ICC ≥ 0,87 (untere Grenze ≥ 0,80); **S2a** Anteil großer Sprünge (|Δ| ≥ 15) im Mittel der Raterpaare ≤ 5,0 %; **S2b** Spearman im Mittel ≥ 0,87, kleinster Wert ≥ 0,83; S3 kein Kartenart-Versatz; S5 verdeckte Anker MAE ≤ 6; S6 keine Positionsdrift; S8 Blindheit; S9 keine Doppelmessung; **R1** Test-Retest des Panel-Medians ICC ≥ 0,94 und große Sprünge ≤ 3 %; **K1** Kontrollkarten verschieben sich nicht (kein Überkorrigieren); **FM** benannte Fehlermodi werden vom Guide beherrscht. Im Vollauf zusätzlich S7 (Nutzung nur als eingefrorener Maßstab, Nicht-Unterlegenheit) und **X1** (Übereinstimmung mit Rater X).
4. **Pilot vor Vollauf:** 100 Karten (90 Nicht-Anker in Problemklassen, 10 verdeckte Anker), zweistufig: Stufe P-A (18 Instanzen plus X), nur bei bestandenen Gates Stufe P-B (Wiederholung, 18 Instanzen). Besteht der Pilot nicht, wird der **Guide** (nie eine Schwelle) in höchstens **zwei** Anpassungsrunden geändert, jede mit vorab committetem Nachtrag und frischer Ziehung.
5. **Vollauf:** alle 922 Karten, 3 Rater (etwa 165 Instanzen) plus Wiederholung einer Zufallsstichprobe von 93 Karten (≥ 10 % des Pools), plus X auf einer geschichteten Stichprobe von mindestens 240 Karten, plus Schiedslauf für Karten mit Streuung ≥ 15.
6. **Unsicherheit als Ergebnis:** je Karte Streuung (max − min und SD über A, B, C), `n_rater`, Marke `scharf` (< 10), `mittel` (10 bis < 15), `unscharf` (≥ 15, nach Schiedslauf unverändert). Keine Scheingenauigkeit: Werte werden nicht feiner als ganzzahlig gezeigt.
7. **Übernahme:** nur bei bestandenem Vollauf als **versionierter Datensatz** (`card_understanding_v4.jsonl`) mit Guide-Version, Läufen und Streuung je Wert; v2.1 bleibt als Version erhalten. Kein Gewicht im Stärke-Index. Simulationsdaten fließen nie in eine Bewertung.
8. **Offen genannt:** Ein guter Pilot wird auch zufällig verworfen (§9, Tabelle); die Rater sind eine Familie und das Harness liefert hier keine Transkripte, die Blindheit wird schwächer belegt als in v3 (§3).

## §0 Entscheidungen des Auftrags

| Nr | Frage | Entscheidung | Begründung |
|---|---|---|---|
| E1 | Anker-Frage 7: Abweichungen von den festen v1-Werten (Command Tower, Counterspell, Cultivate) als gewollte Chulane-Sicht akzeptieren oder Anker neu setzen? | **Abweichungen werden als gewollte Chulane-Sicht akzeptiert; die festen v1-H-Werte werden nicht mehr als Anker benutzt.** Anker gibt es nur je **Kriterium** (E, F, T, R, K, N), aus dem v2-Ankersatz (40 Karten mit Kriterienzeilen) plus Mittelfeld-Ankern, alle Ankerkarten **verdeckt** bewertet. Kein v1-Wert wird neu gesetzt. | Die drei Abweichungen tragen je Ratersatz 61 bis 66 % des Anker-Fehlers (Bestand §3.5), sind in `PILOT_REPORT` §3 Chulane-spezifisch begründet (UU in drei Farben, kein Motorteil, Handland mit Planbezug), und die festen H-Werte sind Konsens dreier v1-Rater auf der alten Skala, also beliebtheitsnah. Mit berechnetem H gibt es keinen freien H-Schritt mehr, der an einem H-Anker gemessen werden könnte. Anker neu zu setzen, würde sie aus v4-Ausgaben ableiten und S5 per Konstruktion bestehbar machen (v3 I2 Nr. 11). |
| E2 | Bleibt H ein eigenes Urteil? | **H wird aus den Kriterien berechnet (V3b) und nur diese Variante kann veröffentlicht werden.** `H_v4` bedeutet in diesem Plan überall V3b. Das freie H wird weiter erhoben (V3a, V3c), ist aber **Nebenfeld und Sensitivität**, nie Rückfall: Besteht V3b die Gates nicht, wird nichts veröffentlicht. S4 (V3a) wird berichtet, ist kein Gate. | R² 0,905, D ohne Gewicht (Bestand §3.4); Formel-H verlässlicher (ICC 0,868 gegen 0,818). Der Rest von H ist teils reproduzierbar (r 0,54 bis 0,77), darum wird er gemessen und nicht per Setzung ignoriert. Ein Rückfall auf andere Varianten würde nach dem Ergebnis wählen und die Chance auf ein Bestehen erhöhen; der Pilot prüft zudem nur V3b. |
| E3 | Andere Modellfamilie | **Pflicht:** Rater X bewertet alle Pilotkarten und eine geschichtete Vollauf-Stichprobe mit demselben Verfahren (§2). Ohne X-Gates wird nichts in den Studio-Datensatz übernommen. | Auftrag; Familien-Übereinstimmung ist die einzige Prüfung gegen geteilte Familienfehler. |
| E4 | Guide v2.2 | **Wird als zu prüfender Vorschlag übernommen**: Regeln A1 bis A3, B1 bis B4, C1 bis C4 und D1 bis D3 als Hypothesen im Guide v4; die H-Deckel A4 und A5 entfallen (H wird berechnet, D durch N ersetzt). Überkorrektur wird an Kontrollkarten gemessen (Gate K1) gegen das Panel, nicht gegen den Drift-Test. | Bestand §3.2: Überkorrektur nicht gezeigt, aber auch nicht widerlegt (n = 35). |
| E5 | Ein Skalar-Korrektur der Läufe-Verzerrung? | **Nein, nur nach Gültigkeitsprüfung** (§6.2): Versatz je Rater, Kriterium und Kartenart (Spell, Land) aus den verdeckten Ankern, Anwendung nur wenn das Intervall die 0 nicht enthält und die Leave-one-anchor-out-Prüfung den Ankerfehler senkt. | Verzerrung ist kartenartabhängig (Kreaturen −7,5, Nicht-Kreaturen −2,5, Länder +2,9; Bestand §2.2). |
| E6 | Nutzungsmaßstab für S7 | **Festgelegt durch `data/research/chulane_rubric_v4_20261204/scripts/p3_usage_measure.py`** (Ausgabe `p3_usage_measure.json`, SHA-256 der Datei und der abgedeckten Namen): Datei `data/research/chulane_decklist_inclusion_20261112.csv`, Zeilen `source = edhrec` und `bracket = 3`, Wert `share`; Namensabgleich NFKC, casefold, Leerraum vereinheitlicht, voller Name oder Vorderseite (Text vor „ // “), bei mehreren Treffern das Maximum; **fehlende Karte = 0**. Nur nach dem Einfrieren, nie in einer Rater-Eingabe. | Die Datei `usage_holdout.jsonl` von v3 liegt hier nicht vor. Die festgelegte Definition deckt **414 von 922 Karten** (44,9 %); lockerere Varianten (Bracket 3 aller Quellen 423, alle Zeilen 455) stehen nur zur Transparenz in der Ausgabe und gehen in kein Gate ein. S7 vergleicht nur **relativ** zu den alten Läufen unter demselben Maßstab (v3 §3), die Lücke gilt für alte und neue gleich. |
| E7 | Anzeige-Bedingung (v3 §6: höchstens 0,10 Spearman-Verlust gegen H_pooled) | **entfällt als Gate**; die Zahl wird berichtet. | Der Auftrag verlangt Übernahme bei bestandenen Gates; Nutzung ist nicht Qualität. Der Verlust von etwa 0,09 durch die Formel ist bekannt (v3 §6) und wird offen genannt. |

## §1 Verfahren (Kurzform der übernommenen v3-Teile)

- **Fakten und Kartenblock:** Generator v2 (`chulane_rubric_v3_20261123/`, G1 bis G12, gemergt in #1769) unverändert. Der feste Deck-Kontextabsatz (Zählwerte der Referenzliste, keine Kartennamen) kommt in den Guide v4 (PR-B, mit Skript und SHA-256).
- **Kriterien:** E, F, T, R, K, N (0 bis 100, Schritt 5), freies H als Nebenfeld. N = Nachteil/Risiko (v3 I2), zieht nur ab.
- **Formel:** `H_ref = 0,3·E + 0,3·F + 0,2·R + 0,1·T + 0,1·K − 0,2·N`, begrenzt auf 0 bis 100, ungerundet. Gleiche Gewichte (0,2 je Kriterium) laufen als Sensitivität. Die Gewichte sind aus F1 abgeleitet und gerundet, nicht aus dem Pilot (v3 I2).
- **`H_v4`** ist überall in diesem Plan das aus den Medianen berechnete H_ref (V3b).
- **Aggregation:** Median je Kriterium über A, B, C, **danach** die Formel; bei zwei gültigen Ratern das Mittel (`n_rater = 2`), bei einem keine Aggregation (v3 I5).
- **Chargen:** höchstens 20 Karten, davon 4 verdeckte Ankerplätze (3 Spells, 1 Land); ein Wert je Antwortzeile; in 10er-Blöcken lesen (v3 I3).

## §2 Rater, Eingaben, Protokoll

**Panel.** A (große), B (mittlere), C (kleine Stufe) derselben Familie, Owner-Entscheid 2026-11-23 („drei Stufen“, v3 §8). **Eine frische Instanz je Rater und Charge**, ohne Vorkontext, mit einem Satz Startanweisung; je (Rater, Charge) ein eigener Ordner mit unratbarem Namen, der **nur** Guide (mit entfernten Ankerzeilen der Ankerkarten dieser Charge), Anweisung, Schema und Eingabe dieser Charge enthält. Nach Abschluss wird die Ausgabe mit SHA-256 in den Analystenordner verschoben, bevor die nächste Instanz derselben Charge startet.

**Rater X (andere Familie).** Gleiche Eingabedateien, Anweisung, Schema und Validator wie das Panel; gleiche Chargenform. Die Route ist unabhängig vom Plan: entweder eine Instanz im Harness dieser Sitzung (kostenloser Zugang) oder ein Lauf auf dem Rechner des Owners, dessen Ausgabedateien in denselben Ordner gelegt werden; in beiden Fällen gelten dieselben Freeze-Regeln. X bewertet im **Pilot alle 100 Karten** und im **Vollauf** eine geschichtete Zufallsstichprobe von **mindestens 240 Karten** (alle Anker, mindestens 25 % der Nicht-Anker je Kartenart; Seed `random.Random(20261204)`).

**Protokoll vor dem Start (Pflicht).** Je Rater: Familie, Stufe, Modell-ID (wie vom Harness gemeldet, nicht Selbstauskunft), Aufwand, Temperatur oder „Voreinstellung, nicht setzbar“, Werkzeugliste, Ordnerschema, Seeds, SHA-256 von Guide, Schema, Anweisung, Eingaben und des **exakten Prompt-Textes** je Instanz. Inhalt und SHA-256 stehen als Kommentar in #2108 **vor dem ersten Start**. Je Instanz hält das Laufprotokoll zusätzlich: Reihenfolge, `agent_id`, Anzahl Werkzeugaufrufe laut Harness-Rückmeldung, Dauer, Ausgabe-SHA-256. Im Repo steht nur die Fassung ohne Modellnamen („Rater A/B/C = Stufe groß/mittel/klein, gleiche Familie; X = andere Familie“) mit Verweis auf den Kommentar. Fehlt das Protokoll, gilt A3 (keine Aussagen über Stufen).

**Randomisierung.** Die Zusammensetzung der Chargen wird je Phase (Pilot P-A, Pilot P-B, Vollauf, Wiederholung, X) mit eigenem Seed ausgelost, die Reihenfolge innerhalb der Charge je Rater mit `Seed + Rater-Index`. Das Panel A, B, C sieht innerhalb einer Phase **dieselbe Zusammensetzung** (wie v3 I3, damit das Auswerteskript v3 weiterverwendbar bleibt), die Wiederholung und X sehen jeweils eine **andere**. Chargeneffekte werden nach A6 (und je Rater über die Wiederholung) ausgewiesen; ein gemeinsamer Chargeneffekt des Panels ist damit nur über die Wiederholung trennbar, das steht in §10.

## §3 Blindheit (geändert gegenüber v3 I4 und S8)

Rater sehen **nur** Fakten, Muster, Guide und Schema. Nutzung, Beliebtheit, Preise, v1/v2-Werte, Bewertungen anderer Rater und die Namen der Ankerkarten der eigenen Charge (Ankerzeilen entfernt) sind nie Eingabe. v3 prüfte die Blindheit aus dem **Harness-Transkript** jeder Instanz (S8). In dieser Umgebung schreibt das Harness keine abrufbaren Transkripte und ein Rater-Agent mit nur Read und Write lässt sich nicht definieren (Agenten werden beim Sitzungsstart geladen). **v4 ersetzt das durch Belege, die hier prüfbar sind, und nennt die Lücke:**

1. **Verweis-Scan** der Rater-Texte nach der festen Liste von v3/#1761 (`EARLIER`, Zählregel #1761 §9; Treffer von Hand klassifiziert, Zweifelsfall zählt), vor jeder Auswertung.
2. **Zugriffsprobe (atime):** Vor jeder Welle werden `atime` und `mtime` aller geschützten Dateien (frühere Bewertungen, `pooled.jsonl`, `fullrun_ratings.jsonl`, Audit-Dateien, Analysen, fremde Instanzordner, bereits eingefrorene Ausgaben) gleichgesetzt; nach der Welle zählt jede Dateizeit-Änderung dort als Zugriff (Test: ein Lesezugriff einer Instanz änderte `atime` nachweislich). Ein Zugriff macht die Charge dieses Raters ungültig (A2).
3. **Werkzeugzahl:** Die Harness-Rückmeldung nennt die Zahl der Werkzeugaufrufe je Instanz. Erwartet sind höchstens 12 (Anweisung, Guide, Eingabe in Blöcken, Schreiben). Mehr ist eine Auffälligkeit (`werkzeug_auffaellig`): Charge einmal frisch neu; ein zweiter Fall ungültig.
4. **Anweisung** verbietet ausdrücklich Web, Suche, Bash und fremde Pfade; **UNBELEGT** bleibt, dass die Anweisung hält, und dass kein Webzugriff stattfand: Das Harness bietet einem Agenten Web-Werkzeuge an. Die Werkzeugzahl und der Verweis-Scan sind Indizien, kein Beweis.

Folge: **S8** zählt Verweis-Treffer **und** Zugriffsproben; sie ist schwächer als v3-S8 und wird als „Indiz, nicht Beweis“ berichtet. Eine Behauptung „blind“ im Abschlussbericht nennt diese Grenze. Modellwissen über Beliebtheit ist nicht ausschließbar (v3 §7).

## §4 Guide v4: verpflichtender Inhalt

Der Guide wird im PR-B geschrieben und per SHA-256 im Manifest festgelegt. Er muss enthalten (ein Reviewer prüft das gegen diese Liste):

1. Die feste **Prüfreihenfolge** des Bewertungsmodells §8 (Funktion, Auslösung, Peers, Mitbringsel), vor den Zahlen.
2. **N statt D** mit der Regel „eine Karte ohne Wirkung bekommt N nach ihren tatsächlichen Kosten und kann nur abgezogen werden“ (v3 I2).
3. Die **Fehlermodi FM1 bis FM10** des Bewertungsmodells §8, je mit der Gegenmaßnahme als Regel und mindestens einem **Kartenform-Schema** (Form, kein Kartenname) mit erwartetem Kriterien-Bereich.
4. Die **v2.2-Regeln** A1 bis A3, B1 bis B4, C1 bis C4, D1 bis D3 in der Fassung des Entwurfs, **ohne** die H-Deckel A4 und A5; der Guide-Text nennt sie „Regeln v4“ und kennzeichnet nichts als Beschluss.
5. Eine **funktionale Skala** (0 schadet oder wirkungslos, 25 unter Ersatzniveau, 50 auf Ersatzniveau, 75 klar darüber, 100 das Beste im Format für diesen Plan) **ohne** Beliebtheitssprache („played in most strong lists“, „staple“); die alten H-Bänder entfallen.
6. **Anker nur als Tabelle je Kriterium** (Wert, Funktionsbeschreibung aus dem Kartentext, keine Beliebtheit); getrennte Spell- und Land-Tabellen; Mittelfeld-Anker 30/40/60/70 nach v3 I2 (Auswahlverfahren unverändert, Seed `random.Random(20261128)`, höchstens 18 neue Kriterien-Anker plus höchstens 3 N-Anker).
7. Den **Deck- und Manabasis-Kontext** als festen Absatz (Zählwerte der Referenzliste, SHA-256 im Manifest).
8. Die Pflicht, **Zwischenwerte** zu benutzen (Schritt 5) und bei Zögern zwischen zwei Nachbarstufen die niedrigere zu wählen, ohne die Spitze zu sperren (D1).
9. Ausgabeformat nach v3 I3 (ein Wert je Zeile, Notiz vor dem Wert).

## §5 Pilot

**Menge: 100 Karten**, 90 Nicht-Anker (ohne Überschneidung, Ziehung aus der nach `oracle_id` sortierten Klassenliste, **nachdem** der Ankersatz festliegt) und 10 verdeckte Anker (v3 §3). **Seed der Ziehung:** die ersten 8 Hexstellen der Merge-Commit-SHA des **letzten** PR vor dem Freeze-PR, der Klassenregeln, Auswahlskript, Guide oder Ankersatz ändert (normalerweise PR-B), als ganze Zahl, `random.Random(int(sha[:8], 16))`. **Zwischen diesem PR und dem Freeze-PR ändert sich keine dieser Dateien; eine Ausnahme braucht eine begründete, committete Notiz, und der Seed ist dann die SHA des Änderungs-PR.** **Die Ziehung wird genau einmal ausgeführt, im Freeze-PR, und nie vorab für andere SHAs gerechnet;** die erste ausgeführte Ziehung gilt. Der Seed ist damit erst bekannt, wenn Klassenregeln und Skript gemergt und nicht mehr änderbar sind; ohne diese Regel ließen sich die Klassendefinitionen gegen eine vorab sichtbare Ziehung abstimmen. Die Ziehung läuft danach im Freeze-PR (nur Manifest, Seed-Beleg, gepinnte SHA-256), der vor der ersten Instanz gemergt ist.

| Schicht | n | Auswahl | Zweck |
|---|---|---|---|
| FM1 Körper ohne Funktion | 8 | Kreatur, nur Schlüsselwörter oder ohne Text, keine Fähigkeit | Überbewertung Körper |
| FM2 Einmal-Bounce/-Blink | 6 | Nicht-Kreatur, die eine eigene Kreatur einmal zurückholt oder blinzelt | Einmal-Effekt als Motor |
| FM3 „zweite Karte“-Zähler | 4 | Text mit Ziehzahl-Bedingung („second card each turn“ und Verwandte) | Zähler-Regel |
| Zwillings-Paare | 6 (3 Paare) | identischer Kartentext und Manakosten, verschiedene Karten | Gleichbehandlung |
| Skalen-Spitze | 8 | gepooltes H_alt ≥ 65 | Stauchung oben |
| Grenzbereich | 14 | gepooltes H_alt 40 bis 55, nicht in anderen Schichten | Mitte der Skala |
| Länder | 10 | Länder | Landanker getrennt |
| Kontrolle | 20 | \|d_alt\| < 5, keine Länder, nicht in anderen Schichten (10 Kreaturen, 10 andere) | Überkorrektur (K1) |
| schwer | 8 | \|d_alt\| ≥ 15, nicht in anderen Schichten | Streitfälle |
| kaum fair bewertbar | 6 | Karten der A2-Defektliste (`phaseA_unfair_cards.json`) | prüft, dass Generator v2 die Defekte behebt |

Ist eine Klassenliste kleiner als ihre Quote, wird aus „schwer“ aufgefüllt und das berichtet. Das Auswahlskript und die Klassendefinitionen kommen in PR-B; das Manifest kommt im Freeze-PR (§13, Nr 2a) und wird mit SHA-256 in das Auswerteskript gepinnt, **bevor** eine Ausgabe geöffnet wird.

**Chargen:** 6 Chargen zu 15 Nicht-Anker plus 4 Ankerplätze (v3 §3). Panel A, B, C: 18 Instanzen (Stufe P-A). X: dieselben 6 Chargen in eigener Reihenfolge, 6 Instanzen.

**Gates im Pilot** (Muss, für **V3b**, S-Werte auf den 90 Nicht-Anker-Karten vor jeder Adjudikation, Intervalle Bootstrap über Karten mit 2000 Ziehungen, `random.Random(20261127)`; Definitionen wörtlich v3 §3, wo nicht anders genannt):

| Nr | Kriterium | Schwelle | Herkunft der Schwelle (alte Läufe unter derselben H-Definition, Formel mit N = 100 − D) |
|---|---|---|---|
| S1 | ICC(2,1) A, B, C auf H | Punkt ≥ **0,87** und untere Grenze ≥ **0,80** | v3 §3: alt 0,868 auf 922; 3,5 % der alten pilotförmigen Ziehungen erreichen 0,87 |
| **S2a** | mittlerer Anteil \|Δ\| ≥ 15 über die drei Raterpaare | ≤ **5,0 %** | alt 7,6 % auf 922 (70/922); pilotförmig Median 10,0 %; **3,0 %** der 200 alten pilotförmigen Ziehungen erreichen ≤ 5,0 % (`p2_baselines.json`, Stichprobenfehler etwa ±1,2 Punkte); gleiche Schwelle im Vollauf |
| **S2b** | Spearman H zwischen den Raterpaaren | Mittel ≥ **0,87** und kleinster Wert ≥ **0,83** | alt 0,866 auf 922, pilotförmig p95 0,864 |
| S3 | differenzieller Versatz Kreatur gegen Nicht-Kreatur je Raterpaar | wörtlich v3 §3 (0,15 SD, Bonferroni) | v3 |
| S5 | MAE der Median-Aggregate gegen die verdeckten Anker, erste Platzierung | ≤ **6** | v3 §3 |
| S6 | Positionsdrift je Rater | wörtlich v3 §3 (1,5 je 10 Positionen, Bonferroni) | v3 |
| S8 | Blindheit nach §3 (Verweis-Treffer, Zugriffsproben, Werkzeugzahl) | **0** zählende | v3, abgeschwächt (§3) |
| S9 | höchste \|r\| zweier Kriterien | < **0,90** | v3 |
| **R1** (Stufe P-B) | Test-Retest des **Panel-Medians** auf den 90 Nicht-Anker-Karten (A, B, C bewerten dieselben Karten erneut, **andere** Chargen-Zusammensetzung, andere Reihenfolge, frische Instanzen) | ICC(2,1) ≥ **0,94** und Anteil \|Δ\| ≥ 15 ≤ **3 %** | Retest der Einzelrater in v2: ICC 0,93 (n = 49), 0,96 (n = 50; Bestand §2.1); der Median dreier Rater muss besser sein |
| **K1** | Kontrollkarten (20): Abweichung des Panel-Medians von H_alt (Mittel F1, R2 unter derselben Formel) | Anteil \|Δ\| ≥ 15 ≤ **15 %** und \|mittlere Verschiebung\| ≤ **4,0** | Kontrolle ist die Zielgruppe der Überkorrektur (Bestand §3.2) |
| **FM** | Regeltreue der Fehlermodi: FM1 (8): F ≤ 50, K ≤ 25, H ≤ 40; FM2 (6): K ≤ 30, F ≤ 60, H ≤ 50; FM3 (4): K ≤ 55, F ≤ 75, H ≤ 65; Zwillingspaare (3): \|ΔH\| ≤ 10; jeweils Panel-Median | höchstens **2** Verstöße von 21 Einheiten und kein Zwillingspaar mit \|ΔH\| > 15 | Regeln des Guide-Entwurfs v2.2 (B3, C3, A1 bis A3); prüft, dass der Guide **angewendet** wird, nicht dass er „richtig“ ist |

**Schwellen ohne gemessene Baseline (Setzungen, offen genannt):**

- **R1** (ICC 0,94, ≤ 3 %): Ein Retest misst nur **flüchtiges** Rauschen; gemeinsame, bei der Wiederholung gleichbleibende Fehler eines Raters erscheinen dort nicht. Im Power-Modell (§9) verfehlt R1 selbst bei wahrer ICC 0,87 nur etwa 0,1 % der guten Piloten, es ist also **kein trennscharfes Gate**, sondern ein Wächter gegen instabile Läufe. Gegen persistente Fehler schützen S1, S2a, S2b, S5 und X1. Die Zahlen stammen aus den Einzelrater-Retests von v2 (ICC 0,93 und 0,96), der Median dreier Rater soll darüber liegen.
- **K1** (≤ 15 %, ≤ 4,0): liegt zwischen dem Wert der v2.2-Rater gegen H_pooled (8,6 %) und dem Wert, der als Überkorrektur gelesen wurde (17,1 %; Bestand §3.2). Keine Falsch-Negativ-Rate geschätzt.
- **FM** (≤ 2 von 21; Obergrenzen je Einheit): die Obergrenzen stammen aus den Regeln des Guide-Entwurfs v2.2, nicht aus einer Messung; das Gate prüft, dass der Guide **angewendet** wird. Keine Falsch-Negativ-Rate geschätzt.
- **X1** (0,85 / 0,78 / 6,0 / 12 %): bewusst unter den G1-Werten auf 70 randlastigen Karten (§7); keine eigene Baseline auf einer Zufallsstichprobe.

Berichtet, nicht abbruchrelevant im Pilot: S2 (v3, |Δ|/SD), S4 (V3a), S7 (Frühwarnung), **X1** (Rater X gegen Panel-Median: ICC, Spearman, Versatz, Anteil ≥ 15), Chargeneffekte (A6), Rater-Versatz und Kartenart-Versatz gegen die Anker, Skalen-Spitze (kommt ein Panel-Median ≥ 75 vor?).

**Ablauf und Entscheidungsregel:**

1. Stufe P-A: 18 Panel-Instanzen (und 6 X) laufen, Freeze, Verweis-Scan, Auswertung. Erfüllt V3b nicht alle Muss-Gates **S1, S2a, S2b, S3, S5, S6, S8, S9, K1, FM**, ist der Pilot **nicht bestanden**.
2. Nur bei bestandener Stufe P-A läuft Stufe P-B (18 Instanzen Wiederholung, bei unverändertem Guide, Generator und Ankersatz). **R1** entscheidet die zweite Hälfte.
3. Nicht bestanden: **höchstens zwei Anpassungsrunden.** Jede beginnt mit einem im Repo committeten **Plan-Nachtrag** (Datei `rating_v4_plan_nachtrag<n>_*.md`) **vor** dem erneuten Bewerten, der nur den **Guide** ändert (Präzisierung, Beispiele, Fehlermodus-Regeln); danach eine **frische Ziehung** derselben Schichten (ohne die Nicht-Anker-Karten früherer Piloten), mit dem Seed `random.Random(int(sha[:8], 16))` aus der Merge-Commit-SHA des jeweiligen Nachtrags-PR (gleiche Begründung wie beim ersten Pilot). **Ankerkarten werden in Anpassungsrunden nicht gestrichen.** Ein objektiver Defekt einer Ankerzeile (der Ankerwert widerspricht dem Kartentext oder dem Guide-Wortlaut; wörtliches Zitat) wird nur durch einen **einmaligen Defekt-Scan über den vollständigen Ankersatz vor dem Pilot** gefunden: eine frische Instanz ohne Rater-Werte, Prompt und Ausgabe in PR-B committet, ein Versuch je Karte. Gestrichen (aus den Gates und der Guide-Ankertabelle genommen) werden nur dort geflaggte Anker, höchstens 3, kein Ersatz, kein gesetzter Wert; gestrichene Anker **behalten ihre verdeckten Plätze und werden mitbewertet**, zählen aber in keinem Gate; weitere geflaggte Defekte werden berichtet, die Karte bleibt. **Abweichung der Rater vom Ankerwert ist nie ein Defekt.** Damit steht der Ankersatz fest, bevor ein Ergebnis existiert; **S5 wird zusätzlich mit den gestrichenen Ankern berichtet.** Schwellen, Gewichte, Rater-Stufen und Chargenform ändern sich **nie**. Bestanden ⇒ Vollauf. Nach der zweiten Runde ohne Bestehen: Bericht „nicht erfüllt“, kein Vollauf, Entscheidung beim Owner.
4. Eine Anpassungsrunde ist keine unabhängige zweite Chance (dieselben Rater, derselbe Versatz); eine Gesamtrate wird nicht angegeben.

## §6 Test-Retest, Verzerrungs-Korrektur, Unsicherheit

### 6.1 Test-Retest

- **Pilot:** Stufe P-B (§5).
- **Vollauf:** zusätzlich eine **Zufallsstichprobe von 93 Karten** (10,1 % des Pools, Seed `random.Random(20261207)`, aus den 832 Nicht-Pilot-Nicht-Anker-Karten, nach Kartenart gezogen) wird von A, B, C in 6 weiteren Chargen mit **neuer** Zusammensetzung wiederholt. Dazu zählen die 90 Pilotkarten, die im Vollauf ohnehin erneut bewertet werden (v3 §4).
- **Gate R1 im Vollauf** auf der Zufallsstichprobe: ICC(2,1) des Panel-Medians ≥ **0,94**, Anteil \|Δ\| ≥ 15 ≤ **3 %**; je Rater berichtet (ICC, mittlere \|Δ\|, Anteil ≥ 15, Verzerrung). Pilotkarten-Wiederholung: berichtet.

### 6.2 Läufe-Verzerrung über die Anker

Jeder Rater bewertet im Vollauf alle Ankerkarten mindestens einmal verdeckt (4 Plätze je Charge, v3 I2/I3). Je Rater r, Kriterium c und Kartenart g (Spell, Land) ist der Versatz `b(r,c,g)` das Mittel von (Ratereintrag − Ankerwert) über alle verdeckten Ankerzeilen **nicht gestrichener** Anker. **Anwendung** (vor dem Median, auf die Kriterien dieses Raters) nur wenn (i) das 95-%-Intervall (Bootstrap über Ankerkarten) die 0 nicht enthält **und** (ii) die Leave-one-anchor-out-Prüfung den MAE der Anker um mindestens 0,5 senkt. Beide Fassungen (mit und ohne Korrektur) werden gerechnet; **S1 bis S3, S6 und R1 gelten für die veröffentlichte Fassung**, die Rohfassung wird daneben berichtet. **S5 wird für die veröffentlichte Prozedur mit Leave-one-anchor-out-Versätzen gerechnet** (für jede Ankerkarte werden **in ihrer Falte** die Versätze **und** die Anwendungsentscheidung (i) und (ii) ausschließlich aus allen **anderen** Ankerkarten bestimmt, die ausgelassene Karte geht in keinen der beiden Schritte ein; S5 ist der mittlere Fehler der ausgelassenen Karten über alle Falten, jede Falte mit ihrer eigenen Entscheidung; hat eine Zelle (Rater, Kriterium, Kartenart) in der Falte weniger als **3** Ankerkarten, wird dort **nicht** korrigiert); die In-Sample-Fassung, bei der die Anker ihren eigenen Versatz mitbestimmen, zählt für S5 **nicht**, weil sie ihre Fehler konstruktionsbedingt verkleinert. Die Rohfassung steht daneben; im Pilot gibt es keine Korrektur, dort ist S5 die Rohfassung. Ist die Korrektur angewendet, steht das je Wert im Datensatz (`korrigiert: true`, Betrag). Im Pilot wird nur berichtet (zu wenige Ankerzeilen: etwa 10 je Kriterium und Rater).

### 6.3 Unsicherheit je Karte und Schiedslauf

- Je Karte: `n_rater`, Spannweite (max − min über A, B, C auf H_v4), SD, Spannweite je Kriterium, Marke `scharf` (Spannweite < 10), `mittel` (10 bis < 15), `unscharf` (≥ 15).
- **Schiedslauf** (v3 I6): Karten mit Spannweite ≥ 15 gehen, in Gruppen zu höchstens 10, an eine frische Instanz der größten Stufe (Stufe von Rater A), die Kartenblock, Guide und die drei Bewertungen mit Begründungen **ohne Raterkennung** sieht und je Bewertung nur prüft, ob ein **objektiver Fehler** vorliegt (Text falsch gelesen, Regelfehler gegen Text oder Ruling, Kriterium gegen den Guide-Wortlaut falsch angewendet; wörtliches Zitat Pflicht). Eine Bewertung mit belegtem Fehler fällt aus der Aggregation (Mittel der zwei übrigen, Marke `adjudiziert`). **Einen Geschmacksunterschied entscheidet der Schiedslauf nicht**: Bleibt die Spannweite ≥ 15, bleibt die Karte `unscharf` und wird so ausgewiesen. Der Schiedslauf sieht die anderen Bewertungen und zählt darum in keinem S-Kriterium (S werden vor der Adjudikation gerechnet). Befunde der Stufe von Rater A über Rater A stehen in eigener Spalte.
- Veröffentlicht wird der ganzzahlig gerundete Median-Wert; Intervall und Marke gehören zum Wert.

## §7 Vollauf

- **Menge:** alle 922 Karten, Generator v2, Guide v4, Schema v4 und Ankersatz byte-gleich wie im bestandenen Pilot (SHA-256 im Manifest). Pilotbewertungen gehen **nicht** in H_v4 ein.
- **Chargen:** höchstens 20 Karten (16 Nicht-Anker plus 4 Ankerplätze); etwa 54 bis 56 Chargen × 3 Rater, dazu 6 Chargen × 3 Wiederholung, dazu X (mindestens 15 Chargen) und der Schiedslauf (etwa 10 bis 14 Instanzen): insgesamt etwa 210 Instanzen in Tranchen zu 18 mit Freeze und Wiederaufnahme an Chargengrenzen (v3 §4).
- **Gates im Vollauf (Muss)** für `H_v4` (V3b, E2), auf allen gültigen Zeilen: S1, S2a, S2b, S3, S5, S6, S8, S9, R1 (Zufallsstichprobe), FM (alle Einheiten des Vollaufs, die zu den Klassen gehören; Schwelle: höchstens 10 % Verstöße), **S7** (v3 §3 mit Maßstab E6: Punkt ≥ −0,05 und untere KI-Grenze ≥ −0,15 gegen die alten Läufe unter derselben H-Definition) und **X1**:

| Nr | Kriterium (Stichprobe von X, mindestens 240 Karten) | Schwelle |
|---|---|---|
| **X1** | ICC(2,1) zwischen X und Panel-Median (H_v4) | Punkt ≥ **0,85** und untere Grenze ≥ **0,78** |
| | Spearman X gegen Panel-Median | ≥ **0,85** |
| | \|mittlere Verschiebung\| X − Panel-Median | ≤ **6,0** |
| | Anteil \|Δ\| ≥ 15 | ≤ **12 %** |

  Herkunft von X1: Der unabhängige Rater G1 (andere Familie, 70 Karten, randlastig) lag mit der Formel-H bei ICC 0,933 (gegen F1) und 0,963 (gegen R2), bei freiem H 18,6 % und 5,7 % großer Sprünge (Bestand §3.4). Auf einer Zufallsstichprobe ist die ICC wegen der geringeren Streuung kleiner; 0,85 ist darum bewusst unter den G1-Werten gesetzt.
- **Keine Variantenwahl** (E2): Veröffentlicht werden kann nur `H_v4` (V3b), und nur wenn **alle** Muss-Gates des Vollaufs für V3b erfüllt sind. V3a und V3c laufen als Sensitivität (S4 berichtet) und sind nie Rückfall; die Rangfolge V3b, V3a, V3c aus v3 §4 entfällt.
- **Regelclaims:** 80 Claims (je 20 für A, B, C und X, höchstens einer je Karte, `random.Random(20261208)`), blind zur Herkunft von einer frischen Instanz der größten Stufe gegen Kartentext, Rulings und Regeln geprüft; ich prüfe alle als falsch gemeldeten von Hand nach. Grün ≤ 1 von 20 offensichtlich falsch je Rater, rot ≥ 3; nur berichtet, rot ⇒ Leave-one-rater-out als Sensitivität.
- **Sensitivitäten (berichtet):** Leave-one-rater-out, gleiche Gewichte, Mittel statt Median, mit und ohne Schiedslauf, mit und ohne Verzerrungs-Korrektur, V3a und V3c.

## §8 Übernahme in den Studio-Datensatz

Nur wenn alle Muss-Gates des Vollaufs (§7) für `H_v4` erfüllt sind:

1. Es entsteht `data/card_understanding/card_understanding_v4.jsonl` (Schema in PR-D, Tests): je Karte `oracle_id`, `card`, `H` (= `H_v4`), Kriterien-Mediane, `n_rater`, Spannweite, SD, Marke (`scharf`/`mittel`/`unscharf`), `adjudiziert`, `korrigiert`, `X_wert` und `X_abweichung` (nur wo X bewertete), `retest_wert` (nur wo wiederholt), `guide_version`, `guide_sha256`, `rubrik: chulane-rubric-v4`, die drei Rater-Rohwerte, Begründung des Medians (Text der Rater, die dem Median am nächsten liegen), `lauf_ids`. Alle Felder sind je Wert nachvollziehbar.
2. `card_understanding_v2_1.jsonl` und `pooled.jsonl` bleiben **unverändert** und als Version `v2.1` auswählbar; das Studio liest beide über dieselbe Ladeschicht (`card_understanding.py`), die Anzeige zeigt Version, Streuung und Marke. Die Umschaltung ist eine kleine, eigene Änderung (kein Umbau von `app.html` oder `web.py`), abgestimmt mit dem Thread „Projekt fertigstellen“.
3. **Kein Gewicht im Stärke-Index.** Simulationsdaten fließen nie in Bewertungen ein. Ob H_v4 in einen Index eingeht, entscheidet der Owner gesondert.
4. Die Streuungs-Untergrenze „mindestens ±8“ der Anzeige (E19) wird **nicht** automatisch ersetzt; der Bericht liefert die gemessene Streuung (Spannweite, SD, Retest) als Vorschlag.

Erfüllt der Vollauf die Gates nicht: Bericht „nicht erfüllt“ mit allen Kennzahlen; nichts geht in den Datensatz.

## §9 Risiko eines falsch negativen Pilots (offen genannt)

Synthetischer Pilot ohne Qualitätsdefekt (90 Karten, 1000 Wiederholungen je Zelle, `p2_power.json`, Rauschen aufgeteilt in kartenbezogen-persistent und flüchtig mit SD 3,5): Anteil der Piloten, die mindestens eines von S1, S2a, S2b, R1 verfehlen, nur durch Stichprobenrauschen:

| wahre ICC der Einzelrater | ohne Raterversatz | mit Raterversatz 0,1 SD |
|---|---|---|
| 0,87 (wie alt, mit Formel) | 89,6 % | 93,5 % |
| 0,90 | 28,3 % | 48,2 % |
| 0,93 | 0,7 % | 1,1 % |
| 0,95 | 0,0 % | 0,0 % |

Dazu kommen die v3-Raten für S3 (4,3 %) und S6 (5,3 %). **Nicht simuliert** sind S5, K1, FM und X1; die Gesamtrate eines guten Pilots ist darum **höher** als in der Tabelle. **Lesart:** Das Verfahren besteht den Pilot sicher erst, wenn die Rater untereinander zuverlässiger sind als die alten Läufe unter der Formel (0,868) und als es die ICC 0,90 beschreibt. Das ist die beabsichtigte Messlatte („besser als alt“, v3 §0). Ein „nicht erfüllt“ heißt darum nicht, dass v4 schlechter wäre als v2.1; es heißt, dass v4 den vorab gesetzten Gütegrad nicht belegt hat. Die Alternative, die Schwellen nach einem Fehlschlag zu senken, ist ausgeschlossen. Die Anpassungsrunden sind keine unabhängigen Chancen (§5).

## §10 Grenzen und Risiken

- **Kein Wahrheitsmaßstab.** S, R, K, FM und X1 messen Verlässlichkeit, Konsistenz mit dem Guide und Familien-Übereinstimmung, nicht Richtigkeit.
- **Panel aus einer Familie.** A, B, C können Familienfehler teilen; ihre ICC überschätzt dann die Übereinstimmung mit anderen Familien. X1 prüft das an einer Stichprobe; X ist selbst ein einzelner Rater und kein Wahrheitsmaßstab.
- **Gemeinsamer Chargeneffekt des Panels** (gleiche Zusammensetzung A, B, C): nur über die Wiederholung (andere Zusammensetzung) trennbar.
- **Blindheit schwächer als v3** (§3): kein Transkript; Indizien statt Beweis. Beliebtheitswissen im Modell bleibt möglich.
- **Gewichte aus alten Daten abgeleitet** (F1-OLS, gerundet); Gleichgewichts-Sensitivität läuft mit. Das Risiko, dass v4 das gemeinsame Urteil der alten Rater erbt (Konsens-Anker aus F1, R2, G1), bleibt.
- **Familie X** kann eine andere Skalenbenutzung haben (Versatz). X1 verlangt einen kleinen Versatz; fällt X1 daran durch, ist das ein Befund über die Skalenlage, kein Beleg gegen die Rangordnung (Spearman wird getrennt berichtet).
- **Kontingent und Dauer:** etwa 210 Instanzen im Vollauf; Dauer und Verbrauch je Instanz werden protokolliert und bestimmen die Tranchen. Eine Modellversion kann zwischen Tranchen wechseln (A9): Kennzahlen je Version getrennt.
- **Nutzungsmaßstab** deckt 414 von 922 Karten (E6, festgelegt); S7 ist nur relativ zu den alten Läufen aussagekräftig. Dass die Nutzung über S7 mitentscheidet, ob veröffentlicht wird, ist von v3 geerbt; da nur V3b veröffentlicht werden kann (E2), entscheidet sie nicht über die Variante.
- **Familie für den Schiedslauf** ist die von Rater A (Selbstpräferenz, v3 I6); die Befunde stehen deshalb in eigener Spalte.

## §11 Änderungstabelle gegenüber v3

| Punkt | v3 | v4 | Grund |
|---|---|---|---|
| Rater | A, B, C, eine Familie, „unabhängige Familie nicht beschaffbar“ | A, B, C **plus X** (andere Familie) als Pflicht-Prüfung, X1 als Vollauf-Gate | Auftrag |
| Blindheitsbeleg | S8 aus Harness-Transkript | Verweis-Scan, **Zugriffsprobe (atime)**, Werkzeugzahl, Anweisung; Lücke genannt | Transkripte hier nicht verfügbar; Rater-Agent mit nur Read/Write nicht definierbar |
| Großer-Sprung-Gate | S2 Soll (|Δ|/SD ≤ 0,39) | **S2a** Muss (Anteil ≥ 15 ≤ 5,0 %), S2 weiter berichtet | Auftrag („Anteil großer Sprünge als Gate“) |
| Spearman-Gate | keines | **S2b** Muss | Auftrag |
| Retest | 90 Pilotkarten im Vollauf, nur beschreibend | **R1** Muss im Pilot (Stufe P-B) und im Vollauf (93 Zufallskarten, ≥ 10 %) | Auftrag |
| Verzerrungs-Korrektur | nur Vorschlag, Owner-Go | angewendet, wenn Intervall ohne 0 und Leave-one-anchor-out verbessert; beide Fassungen berichtet | Auftrag („messen und korrigieren“) |
| Kontrollkarten | nicht als Gate | **K1** Muss im Pilot | Überkorrektur messen (E4) |
| Fehlermodi | Beispiele im Guide | **FM** Muss im Pilot, Klassen im Pilot-Design | Auftrag („benannte Fehlermodi mit Gegenmaßnahme“) |
| Pilot-Schichten | schwer 40, Kontrolle 30, Länder 10, kaum fair 10, Anker 10 | FM-Klassen 24, Spitze 8, Grenzbereich 14, Länder 10, Kontrolle 20, schwer 8, kaum fair 6, Anker 10 | Auftrag („Problemklassen“) |
| Pilot-Ablauf | 6 Chargen, eine Runde, eine Anpassungsrunde | zweistufig P-A/P-B, **zwei** Anpassungsrunden | Wiederholung nur nach bestandenem P-A; „nichts aufschieben“ |
| Nutzungsmaßstab S7 | `usage_holdout.jsonl` | eingecheckte Inklusions-CSV (E6) | Datei nicht verfügbar |
| Anzeige-Bedingung | Muss für die Variante | entfällt, wird berichtet (E7) | Auftrag |
| Übernahme | nur Vorschlag, Owner-Go | versionierter Datensatz bei bestandenem Vollauf (§8) | Auftrag |
| Chargen-Zusammensetzung | gleich für A, B, C | gleich für A, B, C, **anders** für Wiederholung und X | Chargeneffekte trennbar |
| Variantenwahl | Rangfolge V3b, V3a, V3c mit Rückfall | **nur V3b veröffentlichbar**, V3a/V3c nur Sensitivität (E2) | kein Rückfall nach dem Ergebnis; der Pilot prüft nur V3b |
| S5 mit Korrektur | nicht vorgesehen | S5 für die veröffentlichte Prozedur mit **Leave-one-anchor-out-Versätzen** (§6.2) | In-Sample-Korrektur würde S5 per Konstruktion bestehbar machen |
| Ankerkarten streichen | nicht geregelt | nur durch einmaligen Defekt-Scan vor dem Pilot (höchstens 3), in Anpassungsrunden nie; S5 zusätzlich mit den gestrichenen Ankern (§5) | kein Streichen nach Ergebnis |
| Seed der Pilot-Ziehung | fest im Plan | aus der Merge-Commit-SHA des letzten PR vor dem Freeze-PR, der Klassenregeln, Skript, Guide oder Anker ändert (normalerweise PR-B; bei Anpassungsrunden der Nachtrags-PR) | Klassendefinitionen lassen sich nicht gegen eine sichtbare Ziehung abstimmen (§5) |
| Nutzungsmaßstab S7 festgelegt | Datei, Filter nicht festgelegt | Filter, Namensabgleich, Fehlend = 0 per Skript und SHA-256 (E6) | keine Wahl nach dem Ergebnis |
| Alles übrige (Formel, Gewichte, S1 bis S9-Definitionen, A1 bis A11, Anker-Auswahl, I5, I6) | | unverändert | Reuse |

## §12 Abweichungsliste

Leer. Was nach dem ersten Öffnen einer v4-Ausgabe abweichen muss, steht hier mit Datum und Grund und heißt „explorativ“.

## §13 Schritte und Zuständigkeit

| Nr | PR | Inhalt | Review |
|---|---|---|---|
| 1 | **dieser PR** (Arbeitsbranch dieses PR) | Bestand, Bewertungsmodell, Plan v4, `p1_verify_claims`, `p2_baselines`, `p2_power` mit Ausgaben; Erweiterung des Modellnamen-Wächters auf v4 | MATERIAL Klasse B; Fresh-Context-Review, **vor jedem Lauf gemergt** |
| 2 | Guide v4, Auswahlskript, Eingaben, Auswertung v4 | `GUIDE_v4.md`, Ankersatz mit Defekt-Scan (Prompt, Ausgabe), Klassenlisten, Pilot-Manifest, Eingaben, Anweisung, Schema, `rating_v4_eval.py` (Gates R1, S2a, S2b, K1, FM, X1, Korrektur, Datensatz) mit Tests; Wächter für Zugriffsprobe | MATERIAL Klasse B; Fresh-Context-Review (Blindheit, Gate-Logik); **gemergt vor dem Öffnen** |
| 2a | Freeze-PR | Pilot-Ziehung mit dem Seed aus der Merge-Commit-SHA des letzten maßgeblichen PR (§5, normalerweise PR-B), Manifest, gepinnte SHA-256 im Auswerteskript, Laufprotokoll-Hash | MATERIAL Klasse B oder klein: Review der Ziehung gegen das Skript; **gemergt vor der ersten Instanz** |
| 3 | Pilotbericht | Ausgaben, Klassifikation, Bericht, Entscheidung nach §5 | Review |
| 3a | bei Bedarf Nachtrag 1 und 2 | vor der Anpassungsrunde | Review |
| 4 | Vollauf und Übernahme | Ausgaben, Bericht, Datensatz v4, Leseschicht | Review; Studio-Guards |

## §14 Herkunft und Reproduktion

```
python3 data/research/chulane_rubric_v4_20261204/scripts/p1_verify_claims.py   # Bestand, Befunde 1 bis 5
python3 data/research/chulane_rubric_v4_20261204/scripts/p2_baselines.py       # Basiswerte der alten Läufe für S2a, S2b
python3 data/research/chulane_rubric_v4_20261204/scripts/p2_power.py           # §9
python3 data/research/chulane_rubric_v4_20261204/scripts/p3_usage_measure.py    # E6, S7
```

Alle vier sind deterministisch (feste Seeds) und liefern byte-gleiche JSON-Dateien. Seeds dieses Plans: 20261204 (Basiswerte, Auswahl der X-Stichprobe), 20261207 (Wiederholung), 20261208 (Regelclaims), 20261127 (Bootstrap, v3), 20261128 (Anker-Auswahl, v3). Die Seeds der Pilot-Ziehungen (erster Pilot und Anpassungsrunden) stammen aus der Merge-Commit-SHA des jeweils vorangehenden PR (§5).
