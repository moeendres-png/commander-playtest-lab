# Verdikt zur Kartenbewertung v4 Final — Schritt 3
Refs #2108. Abschlussbericht Schritt 3, 07.12.2026. Nur neue Prüfdokumentation und abgeleitete Prüfextrakte; keine Änderung von Ratings, Guide, Evaluator oder eingefrorenen Daten.

## Verdikt — Nein zur nachgewiesenen Bestmöglichkeit, Ja zur Baseline

**Das aktuelle Verfahren ist eine sehr gut reproduzierbare und für den vorgesehenen Studio-Zweck plausibel geeignete Baseline. Es ist aber nicht die nachgewiesen beste verfügbare Methode.** Ich würde die vorhandene analytische Rubrik und die eingefrorenen 922 Bewertungen behalten und nicht pauschal durch eine Simulation, ein Popularitätsranking oder ein unstrukturiertes Urteil ersetzen. Methodisch besser begründet ist ein Hybrid aus der vorhandenen Rubrik, unabhängigen kontextuellen Slot-Paarvergleichen, gezielter Regelvalidierung und einem externen, zuvor unbenutzten Referenzdatensatz. Die tatsächliche Überlegenheit eines neuen Scores muss erst der direkte Vergleich zeigen. Der vorliegende Bericht ist kein neuer Ratinglauf und keine Freigabeentscheidung.

### Begründung in Kürze (eigene Rechnung)

- Alle 192 Hauptlauf-/Retest-Ausgabedateien eingelesen: 2.766 + 279 Einzelurteile. Sämtliche 922 Panel-G_ref exakt reproduziert. ICC(2,1) 0,98234 auf 906 Nichtankern, Retest-ICC 0,98924 auf 93 Karten; mittlere absolute Retestdifferenz 2,45323. Gute Wiederholbarkeit im beobachteten Design ist damit belegt.
- Gleichgewichtung der vier Kernkriterien ändert G_ref im Mittel nur um 0,54 Punkte, maximal 3,25. Median der Einzel-G_ref statt Kriterienmedian: 0,48 im Mittel, max. 4,90. Kleine Unterschiede im Kern- und Panelaggregationsdesign sind hier nicht das Hauptproblem.
- Die Stärke der Synergie- und Risiko-Terme ist dagegen relevant: Halbierung beider ändert 68 Bandzuordnungen, Verdoppelung 109; Verzicht auf den Risikoterm 160. Die harten Vetos ändern auf diesen Daten keinen einzigen Panelwert (Rubrik und übrige Formel halten die betroffenen Werte bereits unter der jeweiligen Grenze). Dies ist eine explorative Sensitivitätsrechnung, keine Änderungsempfehlung für konkrete Gewichte.
- Kriterienmediane K1/K5 korrelieren mit Spearman 0,95470, K2/K5 mit 0,94383, K1/K4 mit 0,90217. Das beweist keine Redundanz, macht eine inhaltliche Überlappungsprüfung aber besonders sinnvoll.
- G11 exakt in der präregistrierten Definition reproduziert: 0,64827 vs. 0,60947; Delta +0,03880, eigenes 95%-Bootstrap-Intervall [0,00810; 0,07025]. Das freie Gesamturteil erreicht auf demselben Nutzungsproxy 0,69623, und auf den 414 gematchten Karten 0,66075 statt 0,61592. Damit gibt es keine empirische Grundlage, die feste Formel allein wegen G11 als überlegen anzusehen. Nutzung ist nicht das Zielkonstrukt; das freie Urteil ist kein unabhängig erhobener Goldstandard.
- Das freie Gesamturteil hat ebenfalls sehr hohe Interrater-Reliabilität (0,97732) und Retest-Reliabilität (0,98725), aber einen großen Retestsprung; gegenüber G_ref wechseln 138 Karten mindestens ein Band, 30 weichen um mindestens 15 Punkte ab. Ein echter, unabhängig bewerteter Vergleich der beiden Methoden fehlt.
- G6 Anker-MAE 2,96875, 16 Dominanzpaare ohne Inversion, kleinste Marge 16,95. Gute interne Plausibilitätskontrollen, keine externe Ground Truth. Die zwei gezielt geprüften falschen Regelclaims aus dem Audit treten bei Spannweiten 4,40 und 6,75 auf, also gerade nicht im Streitbereich. Raterkonsens ist keine Garantie für korrekten Regelgehalt.

## Entscheidung: welches Verfahren ist vorzuziehen?

### 1. Konstrukt statt bloß Score

Der Zweck ist ein erklärbares Urteil über funktionalen Beitrag zu einem festgelegten Chulane-Referenzdeck und einer Bracket-3-Viererrunde. Es ist **nicht** das allgemeine Optimum einer Karte, keine Nutzungswahrscheinlichkeit und keine geschätzte Änderung der Siegquote. Die Interpretation sollte daher auf „bei diesem Referenzkontext und dieser Rollenannahme“ begrenzt bleiben. Der tatsächliche Austauschbeitrag hängt auch davon ab, welche Karte oder welcher Slot ersetzt wird und welche anderen Karten vorhanden sind (S2–S6). Ohne definierte Austauschoption ist ein exakt kausaler Marginalbeitrag nicht identifiziert. Ein eindimensionaler universeller Abstand ist ebenfalls nicht erwiesen. Das ist keine Abwertung des praktischen Nutzens als URTEIL.

Die Rubrik trägt dem Zweck besser Rechnung als eine kontextfreie Tierliste: eigener Synergieterm, getrenntes Landprofil, Rolleneffizienz, Zielverfügbarkeit, Regeln gegen funktionslose Körper und aktive Anti-Synergie, explizite Begründungen. Aber ein numerischer Abstand von etwa einem Punkt ist keine nachgewiesene gleich große Verbesserung an jeder Stelle der Skala. Deskriptive Bänder und Vergleichbarkeit in funktionalen Slots sind sinnvoller als die Interpretation von H als hochauflösende kardinale Messung (S1, S7–S14, S29).

### 2. Formel, Kriterien und Panel

Die Kernkriterien sind zum Teil inhaltlich nah: starke Wirkung wird in K1, Effizienz in K2 und Peer-Überlegenheit in K5 bewertet; Verfügbarkeit in K4 und teilweise K1, tatsächliche Kosten und Farbanforderungen in K2/K4/N_risk. Das kann denselben Effekt mehrfach gewichten. Die oben nachgerechneten Korrelationen sind eine Diagnose, nicht der Beweis der Doppelzählung: echte Rollenstärke kann legitimerweise mit Effizienz und Konkurrenzfähigkeit gemeinsam steigen. Kriterien müssen anhand von hypothetischen Trade-offs und konkreten Grenzfällen geprüft werden. Lineare additive Wertmodelle benötigen insbesondere begründete kardinale Teilskalen und präferenzielle Unabhängigkeit; Gewichte beziehen sich auf die Wertänderung über die jeweilige Skala, nicht bloß auf die Namen der Kriterien (S29, S30). Das Projekt besitzt transparent festgelegte Gewichte, jedoch keine externe Kalibrierung der Trade-offs. Die getrennten Profile und signed synergy können dabei bewusst als normative Setzungen bestehen bleiben, falls ihre Folgen gewünscht und robust sind.

Die Sensitivitätsrechnung spricht gegen eine bloße Jagd nach leicht anderen Kerngewichten: auf den vorhandenen Daten sind die Rangfolgen fast gleich. Sie spricht für die gezielte Überprüfung der Synergie-/Risikoregeln, Grenzwerte und Konstruktgrenzen. Ein neues Gewichtsmodell allein würde ohne unabhängig erhobene Ziele nur eine andere normative Skala erzeugen. Die höheren Nutzungs-Korrelationen einzelner explorativer Varianten dürfen nicht als Beweis benutzt werden, dass deren Gewichte richtig sind, und nicht zur Auswahl am gleichen Holdout dienen.

Der Median ist nachvollziehbar robust; die Rechnung zeigt, dass einfache alternative Aggregationen die meisten vorhandenen Scores kaum verändern. Ein Kriterienmedian kann dennoch einen synthetischen Vektor erzeugen und mit drei übereinstimmenden, aber gleichgerichtet falschen Urteilen keinen gemeinsamen Bias beseitigen. Abhilfe ist nicht mechanisch mehr vom gleichen Urteil, sondern gezielte zusätzliche unabhängige Information (S12–S19). Für eine wirkliche Generalisierbarkeitsanalyse müssen Familien/Instanzen, Karten und Chargen gekreuzt bzw. balanciert werden; das vorhandene R3-Früh/Spät-Design ist nicht vollständig gekreuzt, weil Kartenteilmengen und Sitzungen zugleich wechseln. Die gemessene geringe Differenz der Teilgruppen ist deskriptive Entlastung, kein kausaler Nachweis von Familieninvarianz.

### 3. Belegte Güte und Reichweite der Gates

G1–G4 belegen Skalenbreite und beobachtete Übereinstimmung. G1 verhindert grobe Kompression, garantiert keine sinnvolle Skalenabstandsinterpretation; ein breiter Pool erhöht den ICC. Auf den nach Panelwert eingegrenzten 121 Nichtankern von 45 bis unter 60 fällt ICC auf 0,48905 bei Paar-MAD 3,998; auf den 58 Nichtankern von 60 bis unter 75 auf 0,57246 bei Paar-MAD 3,998. Das ist **kein formales Gate-Versagen**: Range Restriction und die Auswahl nach Panelwert senken die Kennzahl. Es zeigt, warum globale Reliabilität für Feinsortierung im Auswahlbereich nicht ausreicht. Im gesamten Bereich ab 45 bei 215 Nichtankern beträgt ICC 0,92277, Paar-MAD 3,77085. In einem künftigen Test sind lokale Entscheidungsgüte, absolute Fehler und Unsicherheit neben globalem ICC zu berichten (S10–S12).

G6/G7/G9 sind sinnvolle Known-case-Kontrollen. Die verdeckten Zielwerte stammen aber aus dem normativen Bewertungsrahmen, und viele der gewünschten Beziehungen sind bereits im Guide angelegt. Bestehen beweist in erster Linie die Umsetzung der beabsichtigten Regeln. G8 prüft differenzielle Raterabweichung, nicht eine mögliche gemeinsam geteilte Über- oder Unterbewertung einer Kartenart. G10 prüft wörtliche Zitate/Schema/Verweise, keine logische Folgerichtigkeit der Behauptungen. Der Nutzungsabgleich G11 prüft einen realen, aber indirekten Proxy; er ist insbesondere kein kontrollierter Austauschversuch. Diese Unterschiede entsprechen den getrennten Evidenzarten aus S1, S8, S10–S14.

Die zwei falsch gelabelten Claims wurden als gezielte Fehlerstichprobe aus den jeweiligen ursprünglichen R3-Eingaben und -Ausgaben direkt geprüft. Bei Refute ist ein nicht neutralisierbarer Spruch nicht allein deshalb ein illegales Ziel; bei legalem Ziel wird der übrige Effekt ausgeführt (CR 101.2, 608.2b). Bei Spirit Mantle macht Schutz vor Kreaturen das Ziel für eine Fähigkeit mit einer Kreatur als Quelle unzulässig (CR 702.16b). Die letztere falsche Vorstellung erscheint sogar in der K3-Notiz, und die falsche Wechselwirkung ist in der Begründung enthalten. Materielle Auswirkung auf den aggregierten Wert folgt daraus nicht automatisch, muss einzeln geprüft werden. Beide Aussagen sind trotz wörtlicher Zitate falsch. Quelle: `../../data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_inputs/input_fullrun_R3_39.jsonl`, `input_fullrun_R3_32.jsonl` im selben Ordner; `../fullrun_run/raterdir/output_fullrun_R3_39.jsonl`, `output_fullrun_R3_32.jsonl` relativ zu fullrun_inputs, alle @ 6b88c8f2; S31. Die Audit-Zählung 76 korrekt, 2 unpräzise, 2 falsch aus 80 ist die Zählung der vorhandenen Audit-Einträge, nicht meine erneute Prüfung aller 80. Keine Extrapolation dieser Quote auf alle Claims.

### 4. Konkreter Alternativweg: Hybrid mit externem Vergleich, nicht Neubewertung um ihrer selbst willen

Der folgende Entwurf ist meine methodische Empfehlung, nicht ein bereits durchgeführtes Verfahren. Ich würde ihn vor einem etwaigen nächsten Ratingstand separat präregistrieren. Das gegenwärtige Rating bleibt unverändert.

1. **Baseline und Ziel einfrieren.** Aktuelles G_ref, G_hol und Kriterienprofile als Kandidaten; feste Deckkontexte und repräsentative Slot-/Austauschsituationen definieren, z. B. früh/late, Commander verfügbar/entfernt, typische Mehrspielersituation. Bei irrelevanten Kontextunterschieden gleiche Bewertung erwarten, bei nachweislich relevantem Kontext konditionale Aussagen statt vermeintlich universeller Reihenfolge.
2. **Unabhängige Referenzstichprobe.** Vorschlag als Startbudget: etwa 120–180 Karten, stratifiziert nach Typ, Rolle, Scoreband, wichtigen Mechaniken, problematischen Fällen und Cut-/Flex-Bereich. Zufalls- und Grenzfallteil getrennt ausweisen. Keine Offenlegung bisheriger Ratings, Ankerziele, Nutzungszahlen oder Guide-eigener Punktvorgaben an die Referenzratenden. Zwei oder mehr unabhängig urteilende sachkundige Personen plus frische automatisierte Ratende aus unterschiedlichen Familien (wenn verfügbar); gleicher Regeltext und neutrale Zielbeschreibung. Erst unabhängig urteilen, dann materiell falsche Fakten getrennt prüfen; echten Dissens erhalten. Stichprobengröße nach Pilotvarianz, minimal relevanter Fehlerdifferenz und verfügbarem Budget planen, nicht 120–180 als belegte Power ausgeben.
3. **Kontextuelle Paarvergleiche statt Vollmatrix.** Innerhalb realistischer Slots vergleichbare Karten paaren; einige Brückenpaare zwischen Rollen, wenn ein Tauschszenario in der Referenzliste tatsächlich sinnvoll ist. Vergleichsgraph verbunden, Reihenfolge A/B ausbalanciert, Wiederholung auf Zufallsteilmenge, Gleichwertigkeit/kontextabhängig/unentscheidbar zulassen. Schwerpunkt nahe relevanten Auswahlgrenzen; zusätzlich zufällige Paare zur Vermeidung selektiver Evaluierung. Probabilistisches Paarvergleichsmodell liefert Rang und Unsicherheit; bei deutlicher Nichttransitivität nicht zwanghaft auf eine einzige Skala reduzieren. Mit S2/S20–S24 begründet, nicht als direkte Evidenz für diese konkrete Anwendung.
4. **Regel- und Faktenebene separat.** Deterministische Oracle-/Ruling-/Legalitätsinformationen und überprüfbare Interaktionen vom Werturteil trennen; wörtliche Zitate plus semantische Prüfung. Gezielt Beispiele für Cast/ETB, Timing, Schutz/Targeting, mehrere Gesichter, Zähltrigger, Symmetrie, Alternativkosten; zufällige Kontrollen auch im Konsensbereich. Ein gemeinsamer Fehler lässt sich nicht durch zusätzliche gleichartige Rater allein ausschließen (S14, S17, S23–S28).
5. **Kalibrierung nur auf Entwicklungsdaten.** Vergleich G_ref, G_hol, einfache gleichgewichtete/robuste Baselines und paarweise bzw. hybride Modelle. Falls ein kombiniertes Urteil sinnvoll ist: Trade-off-/Swing-Elicitation, Gewichts-Sensitivität über plausible Bereiche, ggf. regularisierte Kalibrierung mit wenigen Parametern; keine automatische dimensionsreduzierende Gewichtung nur nach Korrelation. Nicht auf Nutzungsdaten optimieren. Ein nach Karten (gegebenenfalls nach Kartenfamilien/Mechaniken) strikt abgetrennter, ungeöffneter Testsatz bleibt bis zum Freeze gesperrt. Die Referenzpaare des Tests dürfen keine Kalibrierungsdaten sein (S1, S18–S22, S29–S30).
6. **Vergleich auf echter Zielnähe.** Vorab festlegen, welche Verbesserungsgröße zählt: Genauigkeit/Log-Loss auf blind erhobenen Slotpräferenzen inkl. Gleichstand, Rangübereinstimmung innerhalb von Rollen, Fehlentscheidungen an Cut-/Flex-Grenzen, absolute Differenz gegenüber unabhängigen Bandurteilen, Regelclaim-Fehlerrate und Kosten/Arbeitsaufwand. Paarweise Bootstrap-Differenzen bzw. Clusterung auf Karten/Paare, Unsicherheitsintervalle und Nachweise über Typen/Mechaniken statt nur Gesamtmittel. Kein Verfahren wird allein wegen größerer SD, höherer interner Übereinstimmung oder besserer Popularitätskorrelation Sieger. Bei keinem klaren Vorteil die bestehende Baseline behalten.
7. **Einsatz und gezielte Erweiterung.** Wenn der Hybrid auf dem neuen Testsatz nachweislich überlegen ist, zuerst auf strittige, mittlere, hoch relevante und regelsensitive Karten ausweiten; Unsicherheit in zwei Dimensionen: Raterstreuung und externe/semantische Evidenz. Sonst Baseline mit unveränderter Reichweite. Simulation/Playtests nur als zusätzlicher Verhaltensanker für eine überschaubare Zahl echter Tauschentscheidungen, sofern Regeln und Gegner-/Spielpolicy valide sind (S5, S6). Nicht als alleinige Scorequelle und nicht als Index-Input.

Das ist aus meiner Sicht der bessere **Entwicklungs- und Validierungsweg** pro Aufwand: Er nutzt die bereits vorhandenen Rohdaten, prüft die für den Zweck relevanten Entscheidungen direkt und kann gemeinsam falsche Urteile aufdecken. Eine reine Wiederholung des gleichen Panels verbessert vor allem Präzision, nicht nachgewiesenermaßen inhaltliche Richtigkeit. Eine vollständige Paarmatrix wäre unnötig; eine ausschließlich daten- oder simulationsbasierte Lösung hat hier keinen gezeigten Goldstandard. Welcher Schätzer letztlich gewinnt, ist offen und darf nicht vor der unabhängigen Prüfung festgelegt werden.

### 5. Abgleich mit den bisherigen Prüfungen auf #2108

Alle sechs vom Auftrag ausdrücklich bezeichneten Kommentare wurden im Original gelesen; außerdem die einschlägigen früheren Methodik-/Lead-Entscheide, finale Auswertung und A8-/Schiedsprotokolle. Quellen sind die Kommentar-IDs, ohne Namen der Verfassenden.

| Kommentar-ID | Position dieser Prüfung |
|---|---|
| 7438855308, 7441668522, 7441980286 | Der frühere Hinweis auf Kompression, problematische Achsen, Ankerlecks und Raterarchitektur ist für den Methodenwechsel nachvollziehbar; die frühere Verfahrenslinie wird hier nicht vollständig neu gerechnet. Die endgültige Rubrik löst beobachtete Kompressionsprobleme, aber dadurch ist keine generelle Optimalität bewiesen. |
| 7445148822 (P-A) | Zustimmung zur Unterscheidung zwischen bestandenen numerischen Gates, prozeduraler Adjudikation und begrenzter Familien-Evidenz. Früheres P-A-Driftproblem wurde für diesen Bericht nicht erneut aus Pilot-Rohdaten gerechnet; die Vollauf-Positionsregression ist hingegen exakt reproduziert. |
| 7445495632 (P-B/G4) | Zustimmung, dass Panelaggregation individuelle Abweichungen abmildern kann. Ein Retest mit Familienwechsel ist nicht einfach ein reiner Wiederholungstest desselben Instruments; die Aussage gilt für Stabilität der realisierten Prozedur unter dieser Änderung. Die P-B-Zahlen sind fremde Nachrechnung, nicht meine neue Pilot-Vollrechnung. |
| 7460226867, 7461225006, 7466251275 (Zwischenprüfungen) | Vereinbar mit der jetzt selbst nachgerechneten vollständigen Panel-/Split-Stabilität; Integritäts- und Wortlautprüfungen dieser Kommentare wurden nicht als eigene Hash-/Vollschema-Prüfung ausgegeben. Ein mechanischer Neustart kann sachlich gerechtfertigt sein, ohne vollständige Blindheit nachzuweisen. |
| 7481098942 (Schluss-Gegenprüfung) | Grundverdikt zur Reliabilität, begrenzten Validität, Gewichtssetzung und unabhängigen Referenzstichprobe wird geteilt. G1-Maximum 97,4 und 22 Karten ≥80 sind korrekt **für die 906 Nichtanker**; mit Ankern 100 und 28. G2/G3/G4/G6 stimmen mit eigener Rechnung. G8: offizielle Panelresidual-Definition liefert R3 +0,584/10, t=3,092; gegen das Mittel der beiden übrigen +0,924/10, t=3,546. Damit ist der genannte kleine positive Drift plausibel, kein Verstoß gegen das offiziell verwendete Effektgrößen-Gate. Die konkrete Behauptung, er sei vom Median abgefangen, ist kein Nachweis fehlenden Bias; Cluster-/Sitzungseffekte separat prüfen. Unsicherheit 857/64/1 wird **nicht** bestätigt: nach tatsächlicher Einzel-G_ref-Spannweite und Grenzen 10/15 sind es exakt 853/58/11; die elf Schiedsfälle folgen derselben Regel. G11-Dissens erklärt sich vor allem durch fehlende Karten: offiziell alle 922 inkl. Null-Imputation; auf 414 tatsächlich gematchten Karten ergibt sich 0,61592 vs. 0,48253, Delta +0,13339. Beide Fragen sind legitim, nicht austauschbar. Ein Familien-Absolutversatz von rund sieben Punkten ist aus meiner Vollauf-/Retestrechnung nicht belegt; kleine Durchschnittsversätze in diesen Splits sind kein Ausschluss lokaler oder gemeinsam geteilter Fehler. |
| 7481224639 (Auswertung) | Bestätigt durch eigene Rechnung: alle 922 G_ref, G1/G2/G3/G4, Ankerfehler, Dominanz, Kartenartkontraste, Positionssteigungen, Claim-Anzahlen und G11-Punktwerte. G7-FM-Gesamtprüfung, Wortlautprüfung sämtlicher Claims, vollständige Schema-/Hashprüfung und Gate-Intervalle G2/G4 wurden hier nicht separat neu ausgeführt. |
| 7481606079 (A8-Entscheid), 7481725746 (Schieds-Vorabprotokoll) | Wichtiges Update gegenüber Schritt 1: Die Leitung hat A8 explizit aufgehoben; der unveränderte Evaluator-Rohstatus bleibt gesperrt, die operative Freigabe ist eine separate dokumentierte Entscheidung. Ich stimme zu, dass dokumentierte mechanische Ausfälle nicht automatisch eine Neuauflage aller Bewertungen erfordern. Abweichung: Familienwechsel ist für die Generalisierung des Messinstruments methodisch relevant, auch wenn als Prozessabweichung akzeptiert. Retest-Familie laut Entscheidung nicht vorab deklariert; fehlende Transkripte/atime-Probe bleiben echte Beweisgrenzen. Der Schiedslauf wurde auf zwei auditierte Fehlerfälle im Konsensbereich erweitert: sinnvoll, aber kein Ersatz für breite semantische Stichproben. Zum gelesenen Branch-Stand ist keine Schiedsausgabe im Verzeichnis fullrun_arbitration belegt. Keine Änderung oder Aufhebung einer Freigabe durch diesen Bericht. |

Links: `https://github.com/moeendres-png/commander-playtest-lab/issues/2108#issuecomment-<ID>` (jeweilige ID in der Tabelle).

### 6. Zusätzliche Quellen für Schritt 3

Die nummerierten Quellen S1–S28 stehen im [Recherche-Dokument](rating_v4_methodenrecherche_20261207.md); direkte Draft-/Deckforschung ist von übertragener Messmethodik getrennt, Vorabveröffentlichungen als solche markiert. Ergänzend in diesem Schritt gelesen:

- S29 — An Introductory Guide to Multi-Criteria Decision Analysis (MCDA), 2024, Abschnitte The Value Model, Mutual Preferential Independence, Assessing component value, Swing weighting und Sensitivity analysis: https://analysisfunction.civilservice.gov.uk/policy-store/an-introductory-guide-to-mcda/
- S30 — Composite Indicators Toolkit, Step 6: Weighting, Abschnitte Equal weighting / Weights based on statistical models: https://knowledge-for-policy.ec.europa.eu/composite-indicators/toolkit_en/navigation-page/10-step-guide_en/step-6-weighting_en
- S31 — Comprehensive Rules, Regeln 101.2, 608.2b, 702.16b, online lesbare Regelabschrift: https://blogs.magicjudges.org/rules/comprehensive-rules/ ; primär die zum eingefrorenen Kartenblock gehörigen Regeltexte und Rulings. Die Online-Fassung ist kein nachgeprüfter historischer Freeze.

### 7. Grenzen der eigenen Prüfung und Sicherungsstatus

Vollzensus der 192 eingefrorenen Hauptlauf-/Retest-Ausgabedateien auf 6b88c8f2; numerische Felder aller Zeilen aus den JSONL-Originalen extrahiert, je Datei Git-Blob-SHA gesichert. Für Kartentyp, Mana Value und Schicht wurden Metadaten aus der Ergebnisdatei verwendet, nicht aus allen 192 Inputdateien neu hergeleitet. Keine vollständige SHA-256-Neuprüfung, kein Vollschema-/Wortlaut-Scan, keine erneute Vollprüfung der 80 semantischen Audit-Claims, keine eigene Pilot-Vollrechnung oder neue menschliche Validierungsstichprobe. G11 nutzt die vorgesehene eingefrorene v2.1-Poolbaseline, nicht einen neuen Altwert-Lauf; eigenes Bootstrap-Verfahren, nicht identisches RNG-Protokoll. Die Rohdatenrechnungen unten sind eigene, ungeänderte Vergleichsdiagnosen vor Adjudikation. Zusätzliche Gewichtsszenarien, Bandschwellen, lokale Diagnosen und Top-N-Mengen sind explorativ; keine nachträglich als präregistriert ausgegebenen Tests. Keine optimale Methodik aus dem Holdout abgeleitet. Keine alten Kommentare gelöscht, keine Ratingdateien verändert.

**Schluss: vorhandene Rubrik als brauchbare Baseline erhalten, kein blindes Re-Rating; ein unabhängiger, kontextueller Vergleich ist der nächste methodisch begründete Schritt. Die aktuelle Methode ist nicht als beste erwiesen. Ein neuer Hybrid ist eine begründete Hypothese, kein empirisch bereits bewiesener Sieger.**

## Vergleich der Verfahren
Quellen-IDs siehe [Methodenrecherche](rating_v4_methodenrecherche_20261207.md); Zweck und Verfahren siehe [Einarbeitung](rating_v4_einarbeitung_20261207.md), [Plan](rating_v4_plan_nachtrag4_final_20261205.md) und ../../data/research/chulane_rubric_v4_20261204/final/GUIDE_v4_final.md.

| Ansatz | Vorteil für diesen Zweck | Grenze |
|---|---|---|
| Analytische Rubrik (aktueller Ansatz) | erklärbare Funktion, konkrete Kriterien, reproduzierbare Rechenregel, flächendeckend auch für seltene Karten | Gewichte, Kriteriumsüberlappung, Veto und Skalenabstände sind normativ; gemeinsame Fehler möglich (S1,S7–S17) |
| Holistisches Urteil | erfasst Gesamtgestalt, weniger künstliche Zerlegung | weniger diagnostisch, gemeinsame Rubrik kann auch hier Fehler erzeugen; keine generelle Überlegenheit (S7–S9) |
| Kontextuelle Paarvergleiche | konkrete Wahl zwischen Karten im selben Slot, weniger numerische Kalibrierlast | relative Skala braucht Anker, Kontext und zusammenhängenden Graphen; Reihenfolgeeffekte (S2,S20–S24) |
| Facetten-/Varianzmodelle | schätzen Strenge, Charge, Zeitpunkt und Interaktionen bei geeignetem gekreuztem Design | korrigieren keine gemeinsam falsche Regelinterpretation; latente Eindimensionalität nicht voraussetzen (S12–S14) |
| Nutzungs-/Draftdaten | externes Signal, einfache Holdouts | Preis, Verfügbarkeit, Bekanntheit, anderes Format und Deckbaupräferenz können Proxy verzerren; keine Zieldefinition aus Nutzung (S1–S4) |
| Kontrafaktische Spielsimulation/Playtests | Verhalten bei konkret definiertem Kartentausch, Szenarien und Gegnern | Regeln, Policies, Gegner, Stichprobenvarianz; seltene Karten schwer zu messen, Siegquote allein nicht gleich Urteil (S5,S6) |

Der Zielwert ist ein redaktionelles, kontextspezifisches Urteil und kein kausal identifizierter universeller Karteneffekt. Ein einzelner Score ist nur bei fester Referenzumgebung interpretierbar; Slotbedarf, konkrete Deckliste und Austauschkarte können die Rangfolge verändern. Die additive Formel ist als Entscheidungsindex transparent, jedoch nicht automatisch eine empirisch kalibrierte Intervallskala. Der freie Gesamtwert wird nach den Einzelurteilen vergeben und ist keine unabhängige externe Validierung.

## Rechenprotokoll
Die folgenden Abschnitte enthalten die gesicherten eigenen Zwischenrechnungen in maschinenlesbarer Form; Methodik und Grenzen siehe jeweils davor. Keine nachträgliche Änderung von Gate-Schwellen.

## Eigene Rohdatenrechnung

Quelle: `data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_run/raterdir/output_fullrun_R{1..3}_{1..58}.jsonl` und `data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_run/retestdir/output_fullrun_retest_R{1..3}_{1..6}.jsonl` @ `6b88c8f2`; Typ, MV und Anker-Schicht aus `data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_run/auswertung/result_fullrun.json` (nur Metadaten; gespeicherte G_ref_pre für Vergleich). Kompakte Rohscore-Extrakte inkl. Git-Blob-SHA, Charge und ursprünglicher Reihenfolge: `rating_v4_verdikt_audit_20261207/scores_00.json` bis `scores_11.json` (je 16 Dateien). Alle Kennzahlen aus Einzel-Scores mit eigener Formel nach Plan in Ganzzahl-Hundertsteln; kein Evaluator. Populations-SD und zusätzlich Stichproben-SD; ICC(2,1) aus zweifaktorieller ANOVA, Spearman aus mittleren Rängen; Differenzen mit numerischer Toleranz 1e-8. Positionsregression unadjustiert auf 1-basierte Position mit zwei Residualdefinitionen (gegen Panel bzw. Mittel der anderen beiden); keine Cluster-Korrektur. Alternativen rein deskriptiv, keine externe Güteprüfung: gleiche Kerngewichte 25%, Mittel/Median der Einzel-G_ref statt Kriterienmedian, G_hol-Median; Bandwechsel an ungerundeten Grenzen 25,45,60,75,90. Hashprüfung nicht durchgeführt.

```json
{
  "files": 192,
  "claims": {
    "full": 6053,
    "retest": 566
  },
  "counts": {
    "full": [
      922,
      922,
      922
    ],
    "retest": [
      93,
      93,
      93
    ]
  },
  "n": 922,
  "n_non": 906,
  "n_retest": 93,
  "panel": {
    "mean": 28.48671,
    "sd_all": 23.58494,
    "sd_non": 22.84741,
    "sd_non_sample": 22.86003,
    "min": 0,
    "max": 100,
    "max_diff_saved": 0,
    "count_ge80": 28
  },
  "icc": 0.98234,
  "pairs": [
    {
      "pair": [
        1,
        2
      ],
      "n": 906,
      "mad": 3.16617,
      "shift": -0.11363,
      "jumps": 5,
      "max": 18.5,
      "rho": 0.97356,
      "jumps_scaled": 3
    },
    {
      "pair": [
        1,
        3
      ],
      "n": 906,
      "mad": 3.03825,
      "shift": -0.16164,
      "jumps": 3,
      "max": 16.35,
      "rho": 0.9751,
      "jumps_scaled": 0
    },
    {
      "pair": [
        2,
        3
      ],
      "n": 906,
      "mad": 3.1468,
      "shift": -0.04801,
      "jumps": 6,
      "max": 21.65,
      "rho": 0.97521,
      "jumps_scaled": 4
    }
  ],
  "range": {
    "sharp": 853,
    "medium": 58,
    "unclear": 11,
    "unclear_cards": [
      [
        "Treasure Hunt",
        17.15
      ],
      [
        "Staggering Insight",
        16.75
      ],
      [
        "Killer Service",
        15.25
      ],
      [
        "Splendid Reclamation",
        18.5
      ],
      [
        "Open the Armory",
        15.15
      ],
      [
        "Culling Dais",
        16.35
      ],
      [
        "Farewell",
        19.65
      ],
      [
        "Spider-Man, Web-Slinger",
        21.65
      ],
      [
        "Duelist's Heritage",
        18.35
      ],
      [
        "Micromancer",
        19.15
      ],
      [
        "Innocuous Researcher",
        17.15
      ]
    ]
  },
  "retest": {
    "n": 93,
    "mad": 2.45323,
    "shift": -0.67043,
    "jumps": 0,
    "max": 10.25,
    "icc": 0.98924,
    "rho": 0.98163
  },
  "alternatives": {
    "equal_core": {
      "n": 922,
      "mad": 0.54441,
      "shift": 0.3878,
      "jumps": 0,
      "max": 3.25,
      "rho": 0.99959,
      "band_changes": 22
    },
    "mean_individual": {
      "n": 922,
      "mad": 0.80987,
      "shift": -0.04107,
      "jumps": 0,
      "max": 4.05,
      "rho": 0.99788,
      "band_changes": 22
    },
    "median_individual": {
      "n": 922,
      "mad": 0.47663,
      "shift": 0.01795,
      "jumps": 0,
      "max": 4.9,
      "rho": 0.99858,
      "band_changes": 12
    },
    "holistic": {
      "n": 922,
      "mad": 4.66318,
      "shift": 1.57294,
      "jumps": 30,
      "max": 28.05,
      "rho": 0.94688,
      "band_changes": 138
    }
  },
  "positions": {
    "R1": {
      "panel_residual": {
        "slope10": -0.20674,
        "t": -1.12722
      },
      "other_mean_residual": {
        "slope10": -0.2386,
        "t": -0.92521
      }
    },
    "R2": {
      "panel_residual": {
        "slope10": 0.14852,
        "t": 0.71345
      },
      "other_mean_residual": {
        "slope10": 0.20397,
        "t": 0.73245
      }
    },
    "R3": {
      "panel_residual": {
        "slope10": 0.58401,
        "t": 3.09224
      },
      "other_mean_residual": {
        "slope10": 0.92366,
        "t": 3.54568
      }
    }
  },
  "by_type": {
    "land": {
      "n": 65,
      "icc": 0.98454,
      "sd": 22.40118,
      "hol": {
        "n": 65,
        "mad": 4.29692,
        "shift": 2.84923,
        "jumps": 2,
        "max": 20
      }
    },
    "kreatur": {
      "n": 478,
      "icc": 0.98482,
      "sd": 23.32911,
      "hol": {
        "n": 478,
        "mad": 4.50188,
        "shift": 1.95209,
        "jumps": 15,
        "max": 22.6
      }
    },
    "nicht_kreatur": {
      "n": 379,
      "icc": 0.98008,
      "sd": 22.80262,
      "hol": {
        "n": 379,
        "mad": 4.92942,
        "shift": 0.87586,
        "jumps": 13,
        "max": 28.05
      }
    }
  },
  "criterion_corr": {
    "K1": {
      "K1": 1,
      "K2": 0.89749,
      "K3": 0.4996,
      "K4": 0.90217,
      "K5": 0.9547,
      "N_risk": -0.05029
    },
    "K2": {
      "K1": 0.89749,
      "K2": 1,
      "K3": 0.49808,
      "K4": 0.86271,
      "K5": 0.94383,
      "N_risk": -0.27414
    },
    "K3": {
      "K1": 0.4996,
      "K2": 0.49808,
      "K3": 1,
      "K4": 0.46437,
      "K5": 0.52169,
      "N_risk": -0.14163
    },
    "K4": {
      "K1": 0.90217,
      "K2": 0.86271,
      "K3": 0.46437,
      "K4": 1,
      "K5": 0.88487,
      "N_risk": -0.19449
    },
    "K5": {
      "K1": 0.9547,
      "K2": 0.94383,
      "K3": 0.52169,
      "K4": 0.88487,
      "K5": 1,
      "N_risk": -0.14237
    },
    "N_risk": {
      "K1": -0.05029,
      "K2": -0.27414,
      "K3": -0.14163,
      "K4": -0.19449,
      "K5": -0.14237,
      "N_risk": 1
    }
  },
  "splits": {
    "R3early": {
      "n": 368,
      "icc": 0.98394,
      "R3_vs_R1": {
        "n": 368,
        "mad": 2.99959,
        "shift": 0.05938,
        "jumps": 0,
        "max": 13
      },
      "R3_vs_R2": {
        "n": 368,
        "mad": 3.10041,
        "shift": 0.13084,
        "jumps": 3,
        "max": 21.65
      }
    },
    "R3late": {
      "n": 554,
      "icc": 0.98343,
      "R3_vs_R1": {
        "n": 554,
        "mad": 3.01236,
        "shift": -0.31273,
        "jumps": 3,
        "max": 16.35
      },
      "R3_vs_R2": {
        "n": 554,
        "mad": 3.13114,
        "shift": -0.17013,
        "jumps": 3,
        "max": 19.65
      }
    }
  },
  "retest_by_rater": [
    {
      "r": 1,
      "n": 93,
      "mad": 3.2086,
      "shift": -0.7871,
      "jumps": 1,
      "max": 16
    },
    {
      "r": 2,
      "n": 93,
      "mad": 3.19677,
      "shift": -0.43011,
      "jumps": 1,
      "max": 15
    },
    {
      "r": 3,
      "n": 93,
      "mad": 3.72849,
      "shift": -1.25645,
      "jumps": 3,
      "max": 17.05
    }
  ],
  "identical_vectors": 12
}
```

## Eigene Nachrechnung Anker, Dominanz, externer Nutzungsabgleich und erweiterte Sensitivität

Aus Hauptlauf-Rohscores (Extrakte 00–10) wie oben; Anker- und Paar-Definitionen `data/research/chulane_rubric_v4_20261204/final/anchors_v4_final.json`, `data/research/chulane_rubric_v4_20261204/final/dominance_pairs_v4_final.json`. Externes Kriterium `data/research/chulane_decklist_inclusion_20261112.csv` (gefiltert source=edhrec, bracket=3, normalisierte Namen, Front-Fallback), Altwert gemäß vorgeschriebenem eingefrorenem `data/research/chulane_rubric_v2_20261118/second_run_full_20261122/pooled.jsonl` (H_pooled als Baseline, nicht neu aus alten Einzelratings aggregiert). Eigene Spearman-Berechnung mit mittleren Rängen. G11-Definition: maximaler Share pro Name, nicht gematchte Karten als 0. Sensitivität: Mittel statt Maximum sowie Ausschluss nicht gematchter Karten. Paired-Bootstrap 2.000 Ziehungen auf Kartenebene, LCG-Seed 20261207, empirische Quantile; kein exakter Nachbau des Bootstrap-RNG des Projekts. Die alternativen Formeln sind bewusst explorativ und nicht auf dem Holdout ausgewählt. No-synergy/no-risk/no-veto isolieren Komponenten; half/double skalieren positive/negative Synergie und Risiko gemeinsam, alle anderen Regeln unverändert. Kein neuer Ratinglauf.

```json
{
  "anchor": {
    "n": 16,
    "mae": 2.96875,
    "max": 10
  },
  "dominance": {
    "n": 16,
    "inversions": 0,
    "min_margin": 16.95
  },
  "usage": {
    "max_zero": {
      "n": 922,
      "old": 0.60947,
      "current": 0.64827,
      "holistic": 0.69623,
      "mean_individual": 0.64782,
      "median_individual": 0.64835,
      "equal_core": 0.64645,
      "no_synergy": 0.66602,
      "no_risk": 0.66194,
      "no_veto": 0.64827,
      "half_synergy_risk": 0.66718,
      "double_synergy_risk": 0.62725
    },
    "max_matched_only": {
      "n": 414,
      "old": 0.48253,
      "current": 0.61592,
      "holistic": 0.66075,
      "mean_individual": 0.61652,
      "median_individual": 0.61444,
      "equal_core": 0.61648,
      "no_synergy": 0.61247,
      "no_risk": 0.63703,
      "no_veto": 0.61592,
      "half_synergy_risk": 0.62897,
      "double_synergy_risk": 0.58973
    },
    "mean_zero": {
      "n": 922,
      "old": 0.60947,
      "current": 0.64827,
      "holistic": 0.69623,
      "mean_individual": 0.64782,
      "median_individual": 0.64835,
      "equal_core": 0.64645,
      "no_synergy": 0.66602,
      "no_risk": 0.66194,
      "no_veto": 0.64827,
      "half_synergy_risk": 0.66718,
      "double_synergy_risk": 0.62725
    },
    "mean_matched_only": {
      "n": 414,
      "old": 0.48253,
      "current": 0.61592,
      "holistic": 0.66075,
      "mean_individual": 0.61652,
      "median_individual": 0.61444,
      "equal_core": 0.61648,
      "no_synergy": 0.61247,
      "no_risk": 0.63703,
      "no_veto": 0.61592,
      "half_synergy_risk": 0.62897,
      "double_synergy_risk": 0.58973
    },
    "bootstrap_2000_delta_max_zero": [
      0.0081,
      0.07025
    ]
  },
  "concordance": {
    "n": 922,
    "pooled": 0.81598,
    "R2": 0.85995,
    "mad": 10.2699
  },
  "sensitivity": {
    "current": {
      "mad": 0,
      "max": 0,
      "ge15": 0,
      "rho": 1,
      "band_changes": 0
    },
    "holistic": {
      "mad": 4.66318,
      "max": 28.05,
      "ge15": 30,
      "rho": 0.94688,
      "band_changes": 138
    },
    "mean_individual": {
      "mad": 0.80987,
      "max": 4.05,
      "ge15": 0,
      "rho": 0.99788,
      "band_changes": 22
    },
    "median_individual": {
      "mad": 0.47663,
      "max": 4.9,
      "ge15": 0,
      "rho": 0.99858,
      "band_changes": 12
    },
    "equal_core": {
      "mad": 0.54441,
      "max": 3.25,
      "ge15": 0,
      "rho": 0.99959,
      "band_changes": 22
    },
    "no_synergy": {
      "mad": 2.6378,
      "max": 20,
      "ge15": 7,
      "rho": 0.9781,
      "band_changes": 94
    },
    "no_risk": {
      "mad": 4.59273,
      "max": 13.5,
      "ge15": 0,
      "rho": 0.99121,
      "band_changes": 160
    },
    "no_veto": {
      "mad": 0,
      "max": 0,
      "ge15": 0,
      "rho": 1,
      "band_changes": 0
    },
    "half_synergy_risk": {
      "mad": 2.58693,
      "max": 16.75,
      "ge15": 1,
      "rho": 0.99118,
      "band_changes": 68
    },
    "double_synergy_risk": {
      "mad": 4.01161,
      "max": 23.7,
      "ge15": 6,
      "rho": 0.98319,
      "band_changes": 109
    }
  }
}
```

## Ergänzende Diagnose: lokale Auflösung, holistischer Vergleich und Regelclaim-Stichprobe

Erneut aus allen Rohscore-Extraktionen. Lokale ICCs konditionieren auf das nachträgliche Panelband und sind deskriptiv (Range Restriction und Selektionswirkung); kein neues Gate. Top-N als reine Rangdiagnose, keine Deckempfehlung (bei Gleichstand Oracle-ID). Anker-MAE des freien Urteils nur gegen die für die Formel festgelegten numerischen Ankerziele; keine unabhängige Bevorzugung eines Verfahrens. Audit-Zählung aus einzelnen Audit-Einträgen, keine neue Vollprüfung ihrer semantischen Urteile. Zwei gezielt ausgewählte falsche Claims zusätzlich direkt in Eingabe/Ausgabe R3:39 und R3:32 @ 6b88c8f2 gelesen (keine repräsentative Stichprobe).

```json
{
  "non_anchor_range": {
    "min": 0,
    "max": 97.4,
    "ge80": 22
  },
  "holistic": {
    "icc": 0.97732,
    "retest_icc": 0.98725,
    "retest_diff": {
      "n": 93,
      "mad": 1.72043,
      "shift": -0.64516,
      "jumps": 1,
      "max": 15
    },
    "anchor_mae_vs_formula_targets": 3.53125,
    "dominance_inversions_or_ties": 0,
    "top_30_overlap": 24,
    "top_60_overlap": 54,
    "top_100_overlap": 90
  },
  "local": {
    "0-25": {
      "n": 490,
      "icc": 0.86849,
      "panel_sd": 7.01853,
      "mean_pair_mad": 2.6149,
      "span_ge15": 4
    },
    "25-45": {
      "n": 201,
      "icc": 0.73381,
      "panel_sd": 5.67047,
      "mean_pair_mad": 3.64196,
      "span_ge15": 4
    },
    "45-60": {
      "n": 121,
      "icc": 0.48905,
      "panel_sd": 4.09654,
      "mean_pair_mad": 3.99807,
      "span_ge15": 3
    },
    "60-75": {
      "n": 58,
      "icc": 0.57246,
      "panel_sd": 4.49766,
      "mean_pair_mad": 3.99828,
      "span_ge15": 0
    },
    "75-101": {
      "n": 36,
      "icc": 0.82485,
      "panel_sd": 5.5575,
      "mean_pair_mad": 2.64074,
      "span_ge15": 0
    },
    "45-101": {
      "n": 215,
      "icc": 0.92277,
      "panel_sd": 12.28383,
      "mean_pair_mad": 3.77085,
      "span_ge15": 3
    }
  },
  "card_type_contrast": [
    {
      "pair": [
        1,
        2
      ],
      "contrast": -0.62439,
      "contrast_sd": -0.02733,
      "z": 2.00994
    },
    {
      "pair": [
        1,
        3
      ],
      "contrast": 0.00424,
      "contrast_sd": 0.00019,
      "z": 0.01466
    },
    {
      "pair": [
        2,
        3
      ],
      "contrast": 0.62863,
      "contrast_sd": 0.02751,
      "z": 2.00881
    }
  ],
  "claim_audit_counts": {
    "correct": 76,
    "imprecise": 2,
    "wrong": 2
  },
  "wrong_examples": [
    {
      "card": "Refute",
      "span": 4.4,
      "panel": 50.35,
      "rater_scores": [
        48.45,
        50.6,
        52.85
      ]
    },
    {
      "card": "Spirit Mantle",
      "span": 6.75,
      "panel": 13.05,
      "rater_scores": [
        13.05,
        19.8,
        13.05
      ]
    }
  ]
}
```
