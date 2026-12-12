# CCER V3 — Vorregistrierter Pilotvertrag Phase B

**Status:** Entwurf, einfrierbar **vor der ersten Bewertung**.
**Geltung:** Dieser Vertrag wird erst mit dem Freeze-Protokoll (Anhang A)
verbindlich. Vor dem Freeze findet keine Bewertung statt, die in die
Phase-B-Auswertung eingeht.
**Keine erfundenen Zahlen:** Alle Stichprobenumfänge, Schwellen und
Gewichte unten sind die vorgegebenen Vertragswerte. Alles darüber hinaus
ist ausdrücklich als **Vorschlag** oder **offen** markiert.
**Poweranalyse: offen.** Ob die vorgegebenen Umfänge für die Gates
ausreichend gepowert sind, ist vor dem Freeze zu prüfen und das Ergebnis
im Freeze-Protokoll festzuhalten. Bis dahin ist keine Aussage über
statistische Power zulässig.

---

## 1. Zweck und Grundregeln

1. Phase B prüft, ob das CCER-V3-Ratingverfahren reproduzierbar,
   regelkorrekt und gegenüber den V2-Kontrollen tragfähig ist — bevor
   irgendeine produktive Verwendung erwogen wird.
2. **Einfrieren vor Bewertung:** Stichprobenrahmen, Auswahlverfahren,
   Seed, Rating-Pakete, Rater-Set, Auswerteskripte, Rundungsregeln und
   Gates werden vor der ersten Bewertung eingefroren (Version, Datum,
   Hash der Vertragsdatei und der Skripte im Freeze-Protokoll).
3. **Keine nachträgliche Gate-Absenkung.** Ein verfehltes Gate wird als
   FAIL berichtet, nicht durch Schwellenänderung, Stichprobenänderung
   oder Ausschluss unbequemer Fälle geheilt.
4. **Änderungen nach Freeze** sind nur als nummerierte Amendments mit
   Begründung, Zeitpunkt und Auswirkungsanalyse zulässig. Amendments,
   die nach Einsicht in Bewertungen oder Ergebnisse erfolgen, müssen
   genau das offenlegen; betroffene Ergebnisse werden zusätzlich unter
   dem ursprünglichen Vertrag berichtet.
5. **Holdout bleibt unberührt** (Abschnitt 3.4 und 11), bis die dafür
   vorgesehene Auswertung nach diesem Vertrag ansteht.

## 2. Stichproben je Commander

Alle Umfänge gelten **je Commander**:

| Stichprobe | Umfang je Commander | Zweck |
|---|---:|---|
| Regelkontrollen | 24 | Prüfung auf materielle Regel-Falschaussagen |
| Methodenpilot | 48 | Verfahrensprüfung vor der Kalibrierung |
| Kalibrierung | 120 | Kalibrierung des Verfahrens |
| Holdout | 120 | unberührt bis zur Holdout-Auswertung |
| Paare | 60 Paare | paarweiser Vergleich (Differenz-/Rangauswertung) |
| Retest | ≥ 12 | Wiederholungsbewertung derselben Items |

Festlegungen und offene Punkte:

- Die Umfänge werden **nicht** zu einer Gesamtzahl addiert, solange
  Überlappungen zwischen den Stichproben nicht eingefroren sind.
- **Vorschlag (vor Freeze zu entscheiden):** Holdout ist disjunkt zu
  Kalibrierung, Methodenpilot und Regelkontrollen; Retest ist eine
  Teilmenge bereits bewerteter Items; Paare werden aus einer vorab
  benannten Stichprobe gebildet. Jede Abweichung davon ist im
  Freeze-Protokoll zu begründen.
- **Vorschlag:** Ein Item, das in mehreren Stichproben vorkommt, wird
  in jeder Auswertung nur in der Rolle gezählt, für die es gezogen
  wurde; Mehrfachzählung über Rollen hinweg ist ausgeschlossen.
- Kann ein Umfang je Commander nicht erreicht werden (z. B. zu kleiner
  Rahmen), wird das als Abweichung mit Ist-Zahl berichtet — nicht durch
  stilles Auffüllen aus einer anderen Schicht oder einem anderen
  Commander.

## 3. Schichtung

### 3.1 Schichten

Die Auswahl wird über folgende Schichten stratifiziert:

- Länder
- Ramp
- Schutz
- Removal
- Engines
- Finisher
- schwache Karten
- neue Karten
- seltene Mechaniken

### 3.2 Regeln

- **Vorschlag:** Die Zielbesetzung je Schicht und Stichprobe wird vor
  der Ziehung als Tabelle eingefroren. Ohne eingefrorene Tabelle ist
  keine Schichtung behauptbar.
- **Offen:** Definitionen der Schichten (insbesondere „schwach",
  „neu", „seltene Mechaniken") und der Umgang mit Karten, die in
  mehrere Schichten fallen (Primärschicht vs. Mehrfachzählung), sind
  vor dem Freeze schriftlich festzulegen. Die Zuordnung erfolgt
  **vor** und **unabhängig von** jeder Bewertung.
- Unterbesetzung einer Schicht wird mit Ist-/Soll-Zahlen berichtet.
  Ersetzungen sind nur aus einer vorab gezogenen Ersatzliste derselben
  Schicht zulässig (Abschnitt 4) und werden protokolliert.
- Keine Schicht darf nach Einsicht in Bewertungen umdefiniert,
  zusammengelegt oder gestrichen werden, ohne Amendment (Abschnitt 1.4)
  und Zusatzbericht unter der ursprünglichen Definition.

## 4. Auswahlverfahren, Seed und Determinismus

- **Stichprobenrahmen:** Der Rahmen (Kartenpool je Commander) wird vor
  der Ziehung eingefroren: Quelle, Stand/Datum, Einschluss- und
  Ausschlusskriterien, Anzahl der Items je Commander und Schicht.
  Ein Hash der Rahmenliste wird im Freeze-Protokoll festgehalten.
- **Stabile Ordnung:** Items werden über eine stabile, eindeutige ID
  sortiert; die Ziehung erfolgt auf dieser Ordnung, nicht auf einer
  Anzeige- oder Dateireihenfolge.
- **Seed/Determinismus:** Verfahren (Algorithmus und Version),
  Seed und Ziehungsskript (Version/Hash) werden **vor** der Ziehung
  festgelegt und protokolliert. Dieselbe Eingabe (Rahmen-Hash, Seed,
  Skriptversion) muss exakt dieselbe Stichprobe reproduzieren; das
  wird vor der ersten Bewertung durch einen Wiederholungslauf geprüft
  und protokolliert.
- **Kein Seed-Shopping:** Ein einmal gezogener Seed wird nicht
  verworfen, weil die Stichprobe „ungünstig" aussieht. Ein Seedwechsel
  ist ein Amendment mit Begründung und macht bereits erfolgte
  Bewertungen für die neue Stichprobe wertlos.
- **Vorschlag:** Ersatzlisten je Schicht werden in derselben Ziehung
  mitgezogen (Reihenfolge eingefroren), damit Ersetzungen nicht
  nachträglich ausgewählt werden können.
- Die Zugehörigkeit eines Items zu Kalibrierung vs. Holdout wird bei
  der Ziehung festgelegt und den Ratern nicht offengelegt
  (Abschnitt 5.3).

## 5. Rating- und Retest-Pakete, Blindheitsvertrag

### 5.1 Pakete

- **Rating-Paket:** die eingefrorene Menge der Items je Commander mit
  exakt den Feldern, die ein Rater sehen darf. Feldliste und
  Paketformat werden vor dem Freeze festgelegt; jedes Paket trägt
  eine Paket-ID und einen Hash.
- **Retest-Paket:** die Retest-Items (≥ 12 je Commander) in neuer,
  unabhängig randomisierter Reihenfolge, ohne Kennzeichnung als
  Retest und ohne die Erstbewertung.
- **Vorschlag:** Die Item-Reihenfolge wird je Rater unabhängig
  randomisiert (Seed protokolliert), damit Reihenfolgeeffekte nicht
  mit Rater-Effekten konfundieren.
- **Vorschlag:** Das Rating-Formular erzwingt eine Bewertung je Item
  plus ein Freitextfeld für die Begründung; „keine Bewertung" ist nur
  mit vorab definiertem Grundcode möglich und wird als fehlender Wert
  ausgewertet (Abschnitt 7.4), nicht still ersetzt.

### 5.2 Blindheitsvertrag — verbotene Informationen

Rater erhalten **keine** der folgenden Informationen, weder im Paket
noch über Begleitmaterial, Prompt oder Werkzeuge:

- Usage-Daten (Einsatz-/Spielhäufigkeiten o. Ä.)
- Preise
- Besitz-/Sammlungsstatus
- Altwerte (frühere Ratings/Scores derselben Karten)
- Guides (Deck-Guides, Empfehlungslisten o. Ä.)
- Simulationsergebnisse

### 5.3 Weitere Blindheit

- Rater sind blind gegenüber: den Bewertungen der anderen Rater,
  der V3-Variante bzw. V2-Kontrolle (Abschnitt 9), der
  Stichprobenzugehörigkeit (Kalibrierung/Holdout/Retest) und den
  Gate-Schwellen im Detail, soweit das praktisch umsetzbar ist
  (**Vorschlag**, Umsetzbarkeit vor Freeze prüfen).
- Ein Bruch der Blindheit (versehentliche Offenlegung, Werkzeugzugriff
  auf verbotene Daten, Absprache zwischen Ratern) ist ein
  HOLD-Ereignis (Abschnitt 12) und wird im Status-Report offengelegt,
  auch wenn er folgenlos erscheint.

## 6. Rater-Provenienz

- **Mindestens 3 Rater** bewerten jede vorgesehene Stichprobe.
- **Mindestens 2 Modellfamilien** sind unter den Ratern vertreten,
  sofern Modell-Rater eingesetzt werden.
- **Human-Holdout:** Ein menschlicher Rater bewertet den Holdout
  (bzw. die dafür eingefrorene Teilmenge — **offen:** Umfang vor
  Freeze festlegen), blind unter denselben Bedingungen wie die
  übrigen Rater. Die Human-Bewertungen werden nicht zur Kalibrierung
  verwendet.
- **Retest-Abstand ≥ 24 h** zwischen Erst- und Retest-Bewertung
  desselben Raters; Zeitstempel beider Bewertungen werden
  protokolliert. Ein kürzerer Abstand macht die Retest-Bewertung für
  die Retest-Gates ungültig (Bericht als Abweichung, nicht als PASS).
- **Provenienz-Protokoll je Rater (Vorschlag zur Feldliste):**
  Rater-ID, Art (Mensch/Modell), Modellfamilie und exakte
  Modellversion, Prompt-/Instruktionsversion mit Hash,
  relevante Generierungsparameter, Paket-ID/Hash, Start-/Endzeit,
  Werkzeugzugriffe. Ohne vollständiges Provenienz-Protokoll zählt
  eine Bewertung nicht für die Gates.
- **Vorschlag:** Rater, die an der Entwicklung der V3-Gewichte oder
  der Stichprobenauswahl beteiligt waren, werden als solche
  gekennzeichnet; ihre Bewertungen werden in einer Sensitivitäts-
  auswertung getrennt ausgewiesen.
- Modellwechsel oder Versionswechsel eines Raters mitten in Phase B
  ist ein Amendment; Bewertungen vor und nach dem Wechsel werden
  getrennt ausgewiesen.

## 7. Auswerteskripte und Rundungsvertrag

### 7.1 Auswerteskripte

- Alle Auswertungen laufen über versionierte Skripte; Version und
  Hash stehen im Freeze-Protokoll. Eingaben sind die unveränderten
  Rating-Rohdaten (Hash protokolliert), Ausgaben werden mit
  Skriptversion und Eingabe-Hash abgelegt.
- Keine händischen Korrekturen an Rohdaten oder Zwischenergebnissen.
  Datenfehler werden über ein protokolliertes Korrekturverfahren
  behoben (Original bleibt erhalten, Korrektur mit Grund und
  Zeitpunkt), sonst gilt der betroffene Wert als fehlend.
- **Vorschlag:** Die Skripte werden vor der ersten Bewertung an
  synthetischen Testdaten mit bekanntem Ergebnis geprüft
  (inkl. Tie- und Grenzfälle aus 7.3); das Testergebnis wird
  protokolliert. Synthetische Daten fließen nie in die echte
  Auswertung ein.

### 7.2 Rundungsvertrag

- **Vorschlag:** Gerechnet wird durchgehend mit voller Präzision;
  gerundet wird nur bei der Anzeige. Gate-Vergleiche erfolgen auf
  den ungerundeten Werten.
- **Vorschlag:** Anzeigerundung auf zwei Dezimalstellen für
  Koeffizienten/Anteile und eine Dezimalstelle für Punktwerte,
  kaufmännisch (half up), einheitlich in allen Berichten.
  Die endgültigen Stellenzahlen sind vor dem Freeze festzulegen.
- Prozentangaben werden aus Zähler/Nenner berichtet (z. B. „x von n"),
  nicht nur als Prozentwert.

### 7.3 Tie-Cases und Grenzfälle

- **Gate-Grenzen:** „≥" und „≤" in Abschnitt 8 gelten wörtlich;
  ein Wert exakt auf der Schwelle erfüllt das Gate. Das ist keine
  Rundungsfrage: verglichen wird ungerundet (7.2).
- **Median bei gerader Anzahl:** **Vorschlag:** arithmetisches Mittel
  der beiden mittleren Werte. Vor Freeze festzulegen.
- **Rang-Ties (Spearman/Kendall):** **Vorschlag:** mittlere Ränge
  (average ranks) für Spearman; Kendall als Tau-b (tie-korrigiert).
  Vor Freeze festzulegen.
- **Paar-Ties:** Gleichstand in einem Paar wird als Tie gezählt und
  getrennt ausgewiesen — nicht als halber Treffer und nicht
  ausgeschlossen, sofern nicht vor dem Freeze anders festgelegt
  (**Vorschlag**).
- **Differenz exakt 15 / exakt ±10:** zählt gemäß wörtlicher
  Gate-Formulierung in Abschnitt 8 („≥ 15" schließt 15 ein,
  „in ±10" schließt die Grenze ein).
- **Konfidenzintervall exakt auf der Schwelle:** **Vorschlag:**
  Das Gate-Kriterium zum CI (Abschnitt 8) wird vor dem Freeze
  wörtlich ausformuliert, inkl. des Falls, dass eine CI-Grenze
  exakt auf der Schwelle liegt.

### 7.4 Fehlende Werte

- **Vorschlag:** Keine Imputation. Fehlende Bewertungen reduzieren
  den Nenner der betroffenen Auswertung und werden je Rater,
  Stichprobe und Schicht gezählt berichtet. Überschreitet der
  Anteil fehlender Werte eine vor dem Freeze festzulegende Grenze
  (**offen**), ist das ein HOLD-Ereignis (Abschnitt 12).

## 8. Gates (unverändert)

Die folgenden Gates gelten unverändert. Sie werden je Commander und
— **Vorschlag** — zusätzlich gepoolt berichtet; ob ein Gate je
Commander oder gepoolt bestanden werden muss, ist vor dem Freeze
festzulegen (**offen**), nicht nach Einsicht in die Ergebnisse.

| # | Gate | Schwelle |
|---|---|---|
| G1 | ICC(2,1) | ≥ 0,80, mit Konfidenzintervall berichtet |
| G2 | Median-Differenz | ≤ 10 |
| G3 | Anteil der Differenzen ≥ 15 | ≤ 20 % |
| G4 | Retest-Median (Differenz) | ≤ 5 |
| G5 | Retest-Treffer in ±10 | 10/12 |
| G6 | Materielle Regel-Falschaussagen | 0 |

Ergänzende, verpflichtend zu berichtende Auswertungen (ohne eigene
Schwelle, solange keine vor dem Freeze festgelegt wird):

- **Bland-Altman**-Analyse (Bias und Übereinstimmungsgrenzen)
  für die Rater-Paarvergleiche.
- **Spearman**- und **Kendall**-Korrelationen (Rangübereinstimmung).
- **Cluster-Bootstrap** für Unsicherheitsangaben; die
  Cluster-Einheit (z. B. Commander, Karte, Schicht) ist vor dem
  Freeze festzulegen (**offen**), ebenso Replikationszahl und Seed
  (**Vorschlag:** im Freeze-Protokoll fixieren).
- **Gewichtssensitivität:** Auswertung, wie empfindlich Ergebnisse
  und Rangfolgen auf die Gewichte der V3-Varianten reagieren
  (Abschnitt 9). Der Variationsbereich wird vor dem Freeze
  festgelegt (**offen**); Sensitivitätsergebnisse ersetzen kein Gate.
- **Benjamini-Hochberg**-Korrektur für multiples Testen; die
  Testfamilie und das Niveau werden vor dem Freeze festgelegt
  (**offen**). Unkorrigierte und korrigierte Ergebnisse werden
  beide berichtet.

Definitionsbedarf vor dem Freeze (keine Gate-Änderung, nur
Ausformulierung; alle Punkte **offen**):

- G1: CI-Niveau und CI-Methode; ob nur der Punktschätzer ≥ 0,80
  zählen muss oder zusätzlich eine CI-Bedingung gilt.
- G2: welche Differenzen (Rater-Paare? gegen Median?) und ob der
  Median der absoluten Differenzen gemeint ist. **Vorschlag:**
  Median der absoluten paarweisen Rater-Differenzen je Item,
  danach Median über Items.
- G3: Nenner (alle paarweisen Differenzen je Item).
  **Vorschlag** wie G2.
- G4/G5: Retest-Differenz je Rater und Item; Nenner von G5 bei
  mehr als 12 Retest-Items (10/12 als Anteil oder als Mindestzahl
  der ersten 12). **Vorschlag:** als Anteil ≥ 10/12 aller
  Retest-Bewertungen, mit Zähler/Nenner-Bericht.
- G6: Adjudikationsverfahren für „materiell": wer entscheidet,
  blind gegenüber Rater und Variante, nach welchen Kriterien,
  mit welcher Einspruchsregel. **Vorschlag:** unabhängige
  Zweitprüfung jeder beanstandeten Aussage gegen den Regeltext,
  Entscheidung protokolliert; strittige Fälle zählen bis zur
  Klärung als offen, nicht als 0.

## 9. V3-Varianten gegen V2-Kontrollen

| Variante | Gewichte |
|---|---|
| Balanced | 0.45 / 0.25 / 0.30 / 0.30 |
| Robustness | 0.40 / 0.25 / 0.35 / 0.25 |
| Synergy | 0.45 / 0.25 / 0.30 / 0.375 |

- **Offen:** Die Zuordnung der vier Gewichtswerte zu den
  Komponenten (Reihenfolge und Bedeutung) wird vor dem Freeze
  schriftlich fixiert; dieser Vertrag übernimmt die Werte in der
  vorgegebenen Reihenfolge, ohne Komponenten zu erfinden.
- Alle drei V3-Varianten laufen gegen die **V2-Kontrollen** auf
  derselben Stichprobe, mit denselben Ratern, Paketen und
  Auswerteskripten. Einziger Unterschied sind die Gewichte bzw.
  das Verfahren V2 vs. V3.
- Rater und Auswertung sind blind gegenüber der Variante
  (Abschnitt 5.3), soweit die Variante nicht aus dem Ergebnis
  selbst ablesbar ist; die Entblindung erfolgt erst nach
  abgeschlossener Auswertung aller Varianten.
- Keine Gewichtsnachjustierung an Kalibrierungs- oder
  Holdout-Ergebnissen innerhalb von Phase B. Wer Gewichte ändern
  will, definiert eine neue Variante und braucht eine neue,
  unberührte Auswertungsbasis.

## 10. Methodenauswahl-Kriterien

**Vorschlag** für die Auswahlreihenfolge (vor Freeze zu bestätigen
oder zu ersetzen; danach bindend):

1. **Gates zuerst:** Eine Methode/Variante, die ein Gate aus
   Abschnitt 8 verfehlt, wird nicht ausgewählt — unabhängig von
   sonstigen Vorzügen.
2. **Regelkorrektheit ist Vetokriterium:** G6 > 0 schließt die
   Variante aus, bis die Ursache behoben und an unberührten Daten
   erneut geprüft ist.
3. Unter den gate-bestehenden Varianten entscheidet das vor dem
   Freeze benannte Primärkriterium (**offen:** z. B. ICC(2,1) oder
   Median-Differenz), danach die vorab benannten Sekundärkriterien
   (z. B. Bland-Altman-Bias, Rangkorrelationen, Sensitivität).
4. **Tie-Regel (Vorschlag):** Bei Gleichstand nach Primär- und
   Sekundärkriterien bleibt es bei der V2-Kontrolle bzw. der
   einfacheren Variante; kein Wechsel ohne nachgewiesenen Vorteil.
5. Auswahlentscheidungen werden mit den Zahlen aller Varianten
   (auch der unterlegenen) berichtet, inkl. BH-korrigierter
   Vergleiche, wo Tests gefahren wurden.

## 11. H vs. H+U+P+E — nur im Holdout

- Der Vergleich **H** gegen **H+U+P+E** findet **ausschließlich im
  Holdout** statt. Keine der beiden Seiten wird an Kalibrierung,
  Methodenpilot oder Regelkontrollen abgestimmt oder ausgewählt.
- **Offen:** Die Definitionen von H, U, P und E werden vor dem
  Freeze schriftlich fixiert; dieser Vertrag erfindet keine
  Bedeutung für die Kürzel.
- **Externe Evidenz nur bei nachgewiesenem Mehrwert:** Die
  erweiterte Variante (H+U+P+E) wird nur übernommen, wenn sie im
  Holdout einen vor dem Freeze definierten Mehrwert gegenüber H
  nachweist. **Offen:** Primärmetrik, Mindest-Mehrwert und
  Unsicherheitskriterium (CI/Bootstrap, BH-Korrektur) sind vor der
  Holdout-Entblindung festzulegen. „Nicht schlechter" ist kein
  Mehrwert.
- Blindheitsvertrag (Abschnitt 5.2) gilt für die Rater-Seite
  unverändert; externe Evidenz darf nur über den definierten
  H+U+P+E-Pfad einfließen, nicht über die Rater-Pakete.
- **Leakage-Verbot:** Informationen aus dem Holdout (Items,
  Bewertungen, Zwischenergebnisse) dürfen nicht in Kalibrierung,
  Gewichte, Prompts oder Auswahlentscheidungen zurückfließen.
  Ein Verstoß macht den Holdout für diesen Vergleich wertlos
  (Abschnitt 12).
- Das Ergebnis wird in beiden Richtungen ehrlich berichtet:
  kein Mehrwert = H bleibt, auch wenn H+U+P+E aufwendiger gebaut
  wurde.

## 12. Abbruch- und HOLD-Regeln

**HOLD** = Auswertung/Bewertung pausiert, Ursache wird geklärt,
Weiterarbeit nur nach protokollierter Entscheidung.
**Abbruch** = Phase B wird in dieser Form beendet; Ergebnisse
werden als abgebrochen berichtet, nicht als PASS/FAIL der Gates.

HOLD-Ereignisse (**Vorschlag**, vor Freeze zu bestätigen):

- Bruch der Blindheit (Abschnitt 5.3) oder Verdacht darauf.
- Holdout wurde berührt, eingesehen oder für Entscheidungen
  genutzt, bevor die Holdout-Auswertung anstand.
- Seed-/Skript-/Rahmen-Hash stimmt nicht mit dem Freeze-Protokoll
  überein oder die Ziehung ist nicht reproduzierbar.
- Provenienz eines Raters unvollständig oder Modellversion
  unbekannt/gewechselt ohne Amendment.
- Retest-Abstand < 24 h bei einem für G4/G5 vorgesehenen Retest.
- Anteil fehlender Bewertungen über der eingefrorenen Grenze
  (Abschnitt 7.4, Grenze offen).
- Schicht kann nicht besetzt werden und die Ersatzliste ist
  erschöpft.

Abbruch-Kriterien (**Vorschlag**):

- Blindheits- oder Holdout-Verstoß, der die betroffene Stichprobe
  unwiederbringlich kontaminiert (keine unberührte Ersatzbasis).
- Materielle Regel-Falschaussagen (G6) mit systematischer Ursache,
  die ohne Verfahrensänderung nicht behebbar ist.
- Rahmen oder Ziehung erweisen sich als fehlerhaft (falsche Items,
  falsche Commander-Zuordnung), sodass Bewertungen nicht zur
  vorgesehenen Stichprobe gehören.

Regeln für beide Fälle:

- Kein stiller Neustart mit neuer Stichprobe unter demselben
  Vertrag; ein Neustart ist ein neuer Freeze mit neuer Version und
  offengelegter Vorgeschichte.
- HOLD/Abbruch, Ursache, betroffene Stichproben und die
  Entscheidung über das weitere Vorgehen stehen im Status-Report
  (Abschnitt 13), auch bei Abbruch.

## 13. Ehrlicher Gate-Status-Report pro Phase

Nach jeder Phase (Regelkontrollen, Methodenpilot, Kalibrierung,
Holdout, Paare/Retest) wird ein Status-Report erstellt mit:

- Vertragsversion, Freeze-Hash, Skriptversionen, Datenstand.
- Ist-Stichproben je Commander und Schicht gegen Soll
  (Abschnitt 2 und 3), inkl. Ersetzungen und fehlender Werte.
- Rater-Provenienz in Kurzform (Anzahl, Modellfamilien,
  Human-Holdout, Retest-Abstände).
- Gate-Tabelle mit Status je Gate:

  | Gate | Ergebnis (Zähler/Nenner bzw. Schätzer + CI) | Schwelle | Status |
  |---|---|---|---|
  | G1 ICC(2,1) | … | ≥ 0,80 | PASS / FAIL / NOT_RUN / UNKNOWN |
  | G2 Median-Differenz | … | ≤ 10 | … |
  | G3 Differenzen ≥ 15 | … | ≤ 20 % | … |
  | G4 Retest-Median | … | ≤ 5 | … |
  | G5 Retest in ±10 | … | 10/12 | … |
  | G6 Regel-Falschaussagen | … | 0 | … |

- Ergänzende Auswertungen: Bland-Altman, Spearman/Kendall,
  Cluster-Bootstrap, Gewichtssensitivität, Benjamini-Hochberg
  (unkorrigiert und korrigiert).
- Abweichungen vom Vertrag, Amendments, HOLD-/Abbruch-Ereignisse,
  Blindheitsvorfälle — oder ausdrücklich „keine".
- **Statusregeln:** NOT_RUN ist nicht PASS. UNKNOWN ist nicht PASS.
  Ein Gate ohne ausreichende Daten ist UNKNOWN, nicht bestanden.
  Teilweise erfüllte Gates werden als FAIL oder UNKNOWN berichtet,
  nie als „im Wesentlichen PASS".
- Negative und null Ergebnisse (kein Mehrwert, verfehltes Gate,
  unterlegene Variante) werden mit denselben Zahlen berichtet wie
  positive.

## 14. Offene Punkte vor dem Freeze (Checkliste)

Keiner dieser Punkte darf erst nach Einsicht in Bewertungen
entschieden werden:

- [ ] Poweranalyse zu den Umfängen in Abschnitt 2 (offen).
- [ ] Überlappungsregeln der Stichproben (Abschnitt 2, Vorschlag).
- [ ] Schichtdefinitionen und Zielbesetzung je Schicht
      (Abschnitt 3).
- [ ] Rahmenquelle/-stand, Ziehungsalgorithmus, Seed-Verfahren
      (Abschnitt 4).
- [ ] Feldliste der Rating-Pakete; Umsetzbarkeit der erweiterten
      Blindheit (Abschnitt 5).
- [ ] Human-Holdout-Umfang; Provenienz-Feldliste (Abschnitt 6).
- [ ] Rundungsstellen, Median-/Tie-Regeln, Grenze für fehlende
      Werte (Abschnitt 7).
- [ ] Gate-Ausformulierungen G1–G6: CI-Niveau/-Methode,
      Differenzdefinitionen, Nenner, Adjudikation; Gate-Geltung
      je Commander vs. gepoolt (Abschnitt 8).
- [ ] Cluster-Einheit und Replikationen (Bootstrap),
      Variationsbereich (Gewichtssensitivität), Testfamilie und
      Niveau (Benjamini-Hochberg) (Abschnitt 8).
- [ ] Komponenten-Zuordnung der V3-Gewichte (Abschnitt 9).
- [ ] Primär-/Sekundärkriterien der Methodenauswahl (Abschnitt 10).
- [ ] Definitionen H, U, P, E; Mehrwert-Metrik und
      Mindest-Mehrwert für H+U+P+E (Abschnitt 11).
- [ ] HOLD-/Abbruch-Kriterien bestätigen (Abschnitt 12).

## Anhang A — Freeze-Protokoll (Vorlage)

| Feld | Wert |
|---|---|
| Vertragsversion | |
| Datum/Uhrzeit des Freeze | |
| Hash dieser Vertragsdatei | |
| Rahmenquelle und -stand je Commander | |
| Hash der Rahmenliste | |
| Ziehungsalgorithmus + Version, Seed | |
| Hash der gezogenen Stichprobenlisten | |
| Rating-/Retest-Paket-IDs und Hashes | |
| Rater-Set (IDs, Modellfamilien, Versionen) | |
| Prompt-/Instruktions-Hashes | |
| Auswerteskripte (Versionen und Hashes) | |
| Poweranalyse (Ergebnis oder „offen" mit Begründung) | |
| Offene Punkte aus Abschnitt 14 (alle geschlossen? Liste) | |
| Amendments (Nummer, Datum, Grund) | |

Erst wenn dieses Protokoll vollständig ausgefüllt und der Freeze
vor der ersten Bewertung erfolgt ist, gilt Phase B als
vorregistriert gestartet.
