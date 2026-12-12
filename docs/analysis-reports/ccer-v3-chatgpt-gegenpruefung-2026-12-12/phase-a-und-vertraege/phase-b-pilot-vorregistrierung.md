# CCER/Deck-Fit Phase B — Pilot-Vorregistrierung (Hybrid)

**Status:** Ausarbeitung zur Vorregistrierung, **nicht gestartet, keine
Produktion, keine Bewertung erhoben.** Verbindlich erst nach Freeze
(§10) vor der ersten Bewertung.
**Basis:** `pilotvertrag-phase-b.md` (Vertragswerte) und
`phase-a-bericht.md` (Stand 2026-12-12) in diesem Verzeichnis.
**Hybrid-Definition (Auftrag):** Deck-Fit-Δ mit Kappe **±4**, **H
unverändert**, **V3-Governance** (Datenvertrag, Statusmodell,
Pilotvertrag, Gates, Holdout-Vergleich).
**Keine personenbezogenen Daten:** Rater nur als Pseudonyme
(R1, R2, R3, H1), Rollen statt Namen.
**Herkunftsdisziplin:** Jede Zahl ist *Vertragswert* (Pilotvertrag),
*Phase-A-belegt/nachgerechnet*, *Vorschlag/Setzung* (vor Freeze zu
entscheiden, kein Messwert) oder **UNKNOWN**. Nichts Unbelegtes wird
als belegt ausgegeben. **NOT_RUN ≠ PASS, UNKNOWN ≠ PASS.**

---

## 0. Geltungsbereich — was dieser Pilot prüfen kann und was nicht

1. **H bleibt unverändert.** Die eingefrorene H-Tabelle (Version +
   Hash im Freeze-Protokoll) wird weder neu erhoben, neu berechnet
   noch durch Pilotwerte ersetzt. Die offene H-Koeffizientensumme
   1,30 (Phase-A-Bericht §2.2) wird hier **nicht** still aufgelöst
   und für die Pilot-Referenz nicht gebraucht (§7.1).
2. **Δ ist die einzige geprüfte Neuerung:**
   `Δ = clip(−4, +4, 1,5·U + 2,0·P + 0,5·Q)` (Phase-A-Bericht §5),
   `G = clip(0, 100, H + Δ)`. Kanaldefinitionen, Skalen von U/P/Q,
   Mindest-n, L95-U, Kontextfaktoren und Lineage-Regeln kommen aus
   der einzufrierenden Deck-Fit-Δ-Spezifikation (Version + Hash);
   diese Vorregistrierung erfindet sie nicht neu. Ist die
   Δ-Spezifikation nicht vollständig dokumentiert, ist das ein
   Freeze-Blocker (§10).
3. **Die Pilot-Gates (§7.2) gelten für die blinden Pilotbewertungen**
   (Reproduzierbarkeit des Bewertungsverfahrens und der
   Referenzbildung). Ein bestandener Pilot macht das bestehende H
   **nicht rückwirkend gate-geprüft**: Dessen Gates bleiben
   NOT PASSED / NOT_RUN (TAM-ICC 0,751267 < 0,80 als Angabe ohne
   Rohdaten, Einzel-Modellfamilie, kein Human-Holdout; Phase-A §0,
   §3.4). Der Pilot kann nur entscheiden, ob Δ auf diesem H
   einen nachgewiesenen Mehrwert hat — nicht, ob H selbst trägt.
4. **Keine Gate-Senkung.** Alle Schwellen aus dem Pilotvertrag §8
   gelten wörtlich und unverändert (§7.2). Ausformulierungen
   (Nenner, Population, Reihenfolge) sind als Setzung markiert und
   vor dem Freeze zu bestätigen; sie dürfen die Schwellen nicht
   faktisch absenken.
5. **Index-Verbot bleibt:** Weder H+Δ noch Pilotwerte fließen in den
   Stärke-Index. Ob ein separater Gesamtscore überhaupt angezeigt
   werden darf, ist nicht Gegenstand dieses Piloten und bleibt
   Owner-Entscheid (Phase-A §1.3, §7).

### 0.1 Entscheidungslogik (vorregistriert)

Δ wird nur dann zur Übernahme vorgeschlagen, wenn **alle** folgenden
Bedingungen erfüllt sind; sonst bleibt es bei H allein (Δ nicht
übernommen) bzw. der Pilot wird als FAIL/UNKNOWN berichtet:

| # | Bedingung | Wo definiert |
|---|---|---|
| E1 | Alle Gates G1–G6 je Commander bestanden (Kalibrierung und Holdout, §7.2) | §7.2 |
| E2 | Δ-Mehrwert im unberührten Holdout nach vorregistriertem Kriterium | §7.3 |
| E3 | Human-Holdout vollständig und blind erhoben | §5.4 |
| E4 | Kein ungelöstes HOLD-/Abbruch-Ereignis, keine Blindheitsverletzung | §8 |
| E5 | Δ-Abdeckung im Holdout über der eingefrorenen Mindestabdeckung | §7.3 |

„Nicht schlechter“ ist kein Mehrwert. Ein verfehltes Gate wird als
FAIL berichtet, nicht durch Schwellen-, Stichproben- oder
Ausschlussänderungen geheilt (Pilotvertrag §1.3).

---

## 1. Stichprobenstufen je Commander (Vertragswerte)

Commander: **TAM** und **Chulane**, getrennt gezogen, getrennt
ausgewertet, Gates je Commander (§7.2). Alle Umfänge je Commander:

| Stufe | Umfang | Zweck | Gate-/Auswertungsrolle |
|---|---:|---|---|
| Regelkontrollen | 24 | materielle Regel-Falschaussagen | G6, Stopp vor Kalibrierung (§6) |
| Methodenpilot | 48 | Verfahrensprüfung (Formular, Prompt, Ablauf) | keine Gates; Items danach verbrannt |
| Kalibrierung | 120 | Reproduzierbarkeit, Δ-Diagnostik ohne Tuning | G1–G3 primär |
| Holdout | 120 | unberührt bis zur einmaligen Entblindung | G1–G3 bestätigend, E2/E5 |
| Paare | 60 Paare | paarweiser Vergleich H vs. H+Δ (sekundär) | kein Gate |
| Retest | ≥ 12 Items | Wiederholung, Abstand ≥ 24 h | G4, G5 |

Festlegungen:

- **Disjunktheit (Vorschlag, Pilotvertrag §2):** Regelkontrollen,
  Methodenpilot, Kalibrierung und Holdout sind paarweise disjunkt:
  24 + 48 + 120 + 120 = **312 verschiedene Items je Commander**,
  624 über beide Commander (Arithmetik). Paare werden aus der
  Kalibrierung gebildet (§3.4), Retest ist Teilmenge der
  Kalibrierung (§3.5); beide erzeugen keine neuen Items.
- **Rahmenanteile (nachgerechnet aus Phase-A-Rahmengrößen):**
  TAM-Rahmen 1.649 Karten, Chulane-Rahmen 6.329 Karten (Phase-A
  §3.1). 312 Items sind 18,9 % des TAM-Rahmens und 4,9 % des
  Chulane-Rahmens. Die Rahmengrößen sind vor dem Freeze am
  eingefrorenen Rahmen neu zu zählen; weichen sie ab, gilt der
  eingefrorene Rahmen, nicht diese Prozentzahlen.
- **Kontextbindung (Freeze-Blocker):** Jedes Item ist an genau
  einen Kontext gebunden (Commander × Bracket × Tischgröße ×
  Strategie × Snapshot; Pilotvertrag/Datenvertrag). Welcher
  Kontext je Commander pilotiert wird, ist vor dem Freeze
  schriftlich zu benennen — die Basisdateien lassen offen, ob der
  H-Kontext (V2C-Tischkontext) und der Δ-Kontext (B3-Usage-Kohorte)
  derselbe ist (Phase-A §4.4: externe Evidenz trägt keinen
  Tischbezug). **H und Δ eines Items müssen denselben eingefrorenen
  Kontext adressieren; ein Kontext-Mismatch ist ein HOLD-Ereignis
  (§8), keine stillschweigende Übertragung.** Keine Interpolation
  zwischen Tischgrößen, keine Bracket-Poolung.
- **Überschneidung TAM ∩ Chulane:** Dieselbe Oracle-ID kann für
  beide Commander gezogen werden (815 Überschneidungen sind nur
  arithmetisch exakt, empirisch nicht nachgezählt; Phase-A §5).
  Ziehung erfolgt unabhängig je Commander (kein Ausschluss);
  Rater-Gedächtnis über Commander hinweg wird durch getrennte
  Sitzungen und unabhängige Reihenfolgen gemindert (§5) und als
  Restrisiko offengelegt. Sensitivität ohne Überschneidungs-Items:
  §7.5.

## 2. Stratifizierung

### 2.1 Schichten (Pilotvertrag §3.1)

Rollenschichten: **Länder, Ramp, Schutz, Removal, Engines,
Finisher**. Querschnittsmerkmale: **schwache Karten, neue Karten,
seltene Mechaniken**.

- **Primärschicht (Vorschlag):** Jedes Item erhält genau eine
  Primär-Rollenschicht nach einer vor der Ziehung eingefrorenen
  Zuordnungsregel (Regeltext + Version + Hash; Zuordnung vor und
  unabhängig von jeder Pilotbewertung). Karten ohne der sechs
  Rollen fallen in eine **Restschicht „Übrige“** — ohne sie wäre
  der Rahmen unvollständig und die Ziehung selektiv. Die
  Restschicht ist eine notwendige Ergänzung des Pilotvertrags und
  vor dem Freeze zu bestätigen.
- **Querschnittsmerkmale** werden als zusätzliche Flags geführt
  (Mehrfachzählung nur für Quotenprüfung, nicht für die
  Primärschicht-Besetzung).
- **Definitionen sind offen und Freeze-Blocker** (Pilotvertrag
  §3.2). Vorschläge, jeweils als Setzung zu entscheiden:
  - *Schwache Karten:* nicht über Pilotbewertungen definieren.
    Falls über das bestehende H-Band definiert (z. B. D/F), ist
    das eine Selektion auf H und muss als solche offengelegt und
    schichtgetrennt berichtet werden; die gepoolte Auswertung
    braucht dann die Gewichtung aus §7.5. Eine H-unabhängige
    Definition ist vorzuziehen, liegt aber nicht belegt vor
    (**UNKNOWN**, vor Freeze zu liefern).
  - *Neue Karten:* Erscheinungsdatum innerhalb eines eingefrorenen
    Fensters vor dem Rahmen-Snapshot (Fensterlänge = Setzung,
    z. B. 12 Monate; unbelegt).
  - *Seltene Mechaniken:* Mechanik-Liste oder Häufigkeitsschwelle
    im Rahmen (z. B. < 1 % der Rahmen-Items; Setzung, unbelegt),
    Liste vor der Ziehung eingefroren.
- Keine Schicht darf nach Einsicht in Bewertungen umdefiniert,
  zusammengelegt oder gestrichen werden (nur Amendment +
  Zusatzbericht unter alter Definition; Pilotvertrag §3.2).

### 2.2 Zielbesetzung (Vorschlag/Setzung, vor Freeze als Tabelle einfrieren)

Ohne eingefrorene Besetzungstabelle ist keine Schichtung
behauptbar (Pilotvertrag §3.2). Da die Schichtgrößen im Rahmen
nicht belegt vorliegen (**UNKNOWN**), wird die Besetzung als
Regel vorregistriert und nach Rahmen-Freeze als Tabelle mit
Ist/Soll eingefroren:

1. **Rollenschichten proportional + Minimum:** Zielbesetzung
   `n_h` je Primärschicht `h` proportional zur Schichtgröße
   `N_h` im Rahmen, mit Mindestbesetzung je benannter
   Rollenschicht (nicht Restschicht): Regelkontrollen ≥ 2,
   Methodenpilot ≥ 4, Kalibrierung ≥ 8, Holdout ≥ 8.
   Rechenweg: Mindestbesetzungen zuerst, Rest
   (`n − Σ Minimum`) proportional zu `N_h` verteilen,
   Largest-Remainder-Rundung, Kappung `n_h ≤ N_h` mit
   Umverteilung des Überschusses auf nicht gekappte Schichten
   nach demselben Verfahren. Alle Schritte deterministisch und
   im Ziehungsskript implementiert (§3.2).
2. **Querschnittsquoten (Mindestzahlen je Stufe und Commander,
   Setzung):**

   | Stufe | schwache Karten | neue Karten | seltene Mechaniken |
   |---|---:|---:|---:|
   | Regelkontrollen (24) | ≥ 4 | ≥ 3 | ≥ 3 |
   | Methodenpilot (48) | ≥ 8 | ≥ 6 | ≥ 6 |
   | Kalibrierung (120) | ≥ 20 | ≥ 15 | ≥ 15 |
   | Holdout (120) | ≥ 20 | ≥ 15 | ≥ 15 |

   Machbarkeit hängt an den unbekannten Rahmen-Flagzahlen
   (**UNKNOWN**). Ist eine Quote im Rahmen nicht erreichbar, wird
   die Ist-Zahl berichtet und die Quote **nicht** still gesenkt;
   die Entscheidung (Quote ändern per Amendment vor Ziehung oder
   Unterbesetzung akzeptieren) fällt vor der Ziehung.
3. **Δ-Verfügbarkeit im Holdout (Vorschlag):** Zusätzlich wird der
   Holdout nach Δ-Status (bestimmbar / unbekannt, §7.3)
   substratifiziert, mit eingefrorener Mindestzahl bestimmbarer
   Items (E5), damit der Mehrwert-Vergleich nicht an einer Handvoll
   Items hängt. Begründung aus Phase-A-Zahlen: Δ ≠ 0 bei nur
   115/1.649 TAM-Karten (7,0 %) und 1.028/6.329 Chulane-Karten
   (16,2 %; nachgerechnet). In einem einfachen Zufalls-Holdout von
   120 wären im Erwartungswert nur ≈ 8 (TAM) bzw. ≈ 19 (Chulane)
   Items mit Δ ≠ 0 — für einen Mehrwert-Nachweis absehbar zu
   wenig (Poweranalyse offen, §7.6). Die Substratifizierung
   verändert die Zielpopulation des Primärvergleichs auf die
   Δ-bestimmbaren Items; das wird ausdrücklich so berichtet,
   ergänzt um die populationsgewichtete Sekundärauswertung (§7.5).
   Rater sehen den Δ-Status nie (§5.2); die Ziehung nach Δ-Status
   erfolgt durch die Stichproben-Verwahrung (§4), nicht durch
   Rater oder Analysten. Mindestzahl bestimmbar: Setzung vor
   Freeze (Vorschlag ≥ 60/120 je Commander, falls der Rahmen es
   hergibt; Machbarkeit **UNKNOWN**, weil „bestimmbar“ ≠ „Δ ≠ 0“
   und die Bestimmbarkeits-Zahlen je Commander nicht belegt
   vorliegen).

### 2.3 Unterbesetzung und Ersetzungen

Unterbesetzung wird mit Ist/Soll je Schicht und Stufe berichtet.
Ersetzungen nur aus der vorab gezogenen Ersatzliste derselben
Primärschicht (und, im Holdout, desselben Δ-Status), in
eingefrorener Reihenfolge, protokolliert mit Grund (Pilotvertrag
§3.2, §4). Kein Auffüllen aus anderer Schicht oder anderem
Commander. Erschöpfte Ersatzliste = HOLD (§8).

## 3. Stichprobenziehung, Seed, Determinismus

### 3.1 Rahmen-Freeze

Vor jeder Ziehung wird der Rahmen je Commander eingefroren:
Quelle, Stand/Datum, Einschluss-/Ausschlusskriterien, Kontext
(§1), Itemliste als stabile Oracle-IDs mit Primärschicht und
Querschnitts-Flags, Anzahl je Schicht. Hash (SHA-256) der
Rahmenliste ins Freeze-Protokoll. Änderungen am Rahmen nach
Freeze = Amendment; bereits gezogene Stichproben werden dann
nicht still weiterverwendet.

### 3.2 Seed und Ziehungsalgorithmus (Vorschlag, vor Freeze fixieren)

Ziel: reproduzierbar, sprach-/versionsunabhängig, kein
Seed-Shopping (Pilotvertrag §4).

1. **Master-Seed-Ableitung:** Das Ableitungsverfahren wird in
   dieser Vorregistrierung festgelegt, **bevor** der Rahmen
   eingefroren ist:
   `master_seed = SHA-256("ccer-phase-b-v1|" || rahmen_hash || "|" || vertrags_hash)`,
   wobei `vertrags_hash` der Hash dieser Datei ohne die
   Seed-Wert-Zeile im Freeze-Protokoll ist. Damit kann der Seed
   nicht nach Ansehen einer Stichprobe gewählt werden; wer Rahmen
   oder Vertrag ändert, ändert sichtbar den Seed (Amendment).
2. **Hash-Rang-Ziehung:** Jedes Item erhält je Ziehungskontext
   einen Rangschlüssel
   `key = SHA-256(master_seed || "|" || commander || "|" || stufe || "|" || oracle_id)`.
   Innerhalb jeder Primärschicht (im Holdout zusätzlich je
   Δ-Status-Substratum) werden die Items nach `key` aufsteigend
   sortiert; die ersten `n_h` sind die Stichprobe, die folgenden
   in gleicher Ordnung die **Ersatzliste** (Länge je Schicht
   eingefroren, Vorschlag: mindestens `n_h` weitere oder alle
   verbleibenden, je nachdem, was kleiner ist).
3. **Stufenreihenfolge ohne Überlappung:** Gezogen wird ohne
   Zurücklegen in fester Reihenfolge: zuerst **Holdout**
   (versiegelt, §4), dann Kalibrierung, Methodenpilot,
   Regelkontrollen — jeweils aus den noch nicht gezogenen Items
   derselben Schicht. So kann keine spätere Stufe den Holdout
   aushöhlen oder nachträglich „verbessern“.
4. **Quoten-Korrektur (deterministisch):** Verfehlt die gezogene
   Stufe eine Querschnittsquote (§2.2), wird iterativ das
   rangniedrigste gezogene Item ohne das fehlende Flag, dessen
   Entfernung keine Schicht-Mindestbesetzung verletzt, durch das
   ranghöchste nicht gezogene Item mit dem Flag aus derselben
   Primärschicht ersetzt; Reihenfolge der Flags und Abbruchregel
   im Skript eingefroren, jeder Tausch protokolliert. Ist kein
   Tausch möglich, bleibt die Unterbesetzung bestehen und wird
   berichtet (§2.3) — kein manueller Eingriff.
5. **Reproduktionsprüfung:** Vor der ersten Bewertung wird die
   Ziehung aus (Rahmen-Hash, Master-Seed, Skriptversion/Hash)
   unabhängig wiederholt; identische Stichprobenlisten (Hash-
   Vergleich) sind Voraussetzung für den Start. Abweichung =
   HOLD (§8).
6. **Kein Seed-Shopping:** Ein Seedwechsel ist ein Amendment mit
   Begründung und macht bereits erfolgte Bewertungen für die neue
   Stichprobe wertlos (Pilotvertrag §4).

### 3.3 Reihenfolgen-Randomisierung

Item-Reihenfolge je Rater unabhängig randomisiert über
Hash-Rang mit rater-spezifischem Label
(`SHA-256(master_seed || "|order|" || rater_id || "|" || oracle_id)`),
Seed/Label protokolliert. Kalibrierungs- und Holdout-Items werden
für die Primärrater **vermischt** in einer Welle bewertet (§6),
damit kein Verfahrensdrift zwischen Kalibrierung und Holdout
entsteht; die Stufenzugehörigkeit ist für Rater unsichtbar (§5.2).

### 3.4 Paare (60 je Commander, Vorschlag)

- Gebildet aus den 120 Kalibrierungs-Items: disjunkte Paare
  (120 Items = 60 Paare), Paarung innerhalb derselben
  Primärschicht, wo möglich, nach Hash-Rang
  (`"|pair|" || oracle_id`); schichtübergreifende Restpaarung nach
  eingefrorener Regel, protokolliert.
- A/B-Position je Paar und Rater randomisiert (Hash-Rang mit
  Rater-Label). Raterurteil je Paar: A stärker / B stärker /
  Gleichstand, plus optionale Margin-Angabe (Skala vor Freeze
  fixieren). Gleichstand wird als Tie gezählt und getrennt
  ausgewiesen, nicht als halber Treffer (Pilotvertrag §7.3).
- Paaraufgabe in getrennter Sitzung nach der Einzelbewertung,
  Abstand und Reihenfolge protokolliert; Erinnerungs-Kontamination
  wird als Limitation berichtet, nicht wegdefiniert.
- Auswertung sekundär (§7.4): Konkordanz der Paarurteile mit der
  H-Ordnung vs. der (H+Δ)-Ordnung. Paare ersetzen kein Gate und
  berühren den Holdout nicht.

### 3.5 Retest (≥ 12 je Commander)

- **Vorschlag:** exakt 12 Items je Commander aus der Kalibrierung
  (nicht aus dem Holdout), stratifiziert: mindestens 1 je
  benannter Rollenschicht, Rest proportional; Ziehung per
  Hash-Rang (`"|retest|" || oracle_id`) vor der Erstbewertung,
  Liste versiegelt bis zur Retest-Welle.
- Dieselben ≥ 3 Primärrater, **Abstand ≥ 24 h** zur Erstbewertung
  desselben Items durch denselben Rater, Zeitstempel beider
  Bewertungen protokolliert. Kürzerer Abstand macht die
  Retest-Bewertung für G4/G5 ungültig (Abweichungsbericht, kein
  PASS; Pilotvertrag §6).
- Retest-Paket in neuer, unabhängig randomisierter Reihenfolge,
  ohne Retest-Kennzeichnung und ohne Erstbewertung.

## 4. Holdout-Versiegelung und Rollentrennung

Rollen (Pseudonyme/Funktionen, keine Personendaten):
**Stichproben-Verwahrung** (Rahmen, Ziehung, Listen),
**Δ-Verwahrung** (H-/Δ-Tabellen), **Rating-Koordination**
(Pakete, Rater), **Analyse** (Auswerteskripte, Berichte),
**Adjudikation** (Regelfragen, §5.5). Eine Person/ein System darf
nicht zugleich Verwahrung und Analyse sein (Vorschlag; konkrete
Besetzung vor Freeze protokollieren).

1. **Hash-Commitments im Freeze-Protokoll:** Rahmenliste,
   Stichprobenlisten je Stufe, Holdout-ID-Liste (nur Hash
   veröffentlicht, Liste selbst versiegelt), H-Tabelle, Δ-Tabelle,
   Rating-Pakete, Prompt-/Instruktionsversion, Auswerteskripte.
2. **Versiegelung:** Holdout-ID-Liste, Holdout-Rohbewertungen
   (nach Erhebung, §6) und die H/Δ-Werte der Holdout-Items liegen
   verschlüsselt bzw. zugriffsbeschränkt bei der Verwahrung;
   Schlüssel/Zugang nicht bei der Analyse. Jeder Zugriff wird mit
   Zeitstempel und Rolle protokolliert (Access-Log). Das konkrete
   Verfahren (Werkzeug, Schlüsselverwahrung) ist vor Freeze zu
   benennen — hier **UNKNOWN**, keine Erfindung.
3. **Kein Rückfluss (Leakage-Verbot):** Informationen aus dem
   Holdout (Items, Bewertungen, Zwischenergebnisse, Δ-Status-
   Verteilung über das eingefrorene Design hinaus) fließen nicht
   in Kalibrierung, Gewichte, Prompts oder Auswahlentscheidungen
   zurück. Verstoß macht den Holdout für den Mehrwert-Vergleich
   wertlos (§8).
4. **Einmalige Entblindung:** Der Holdout wird genau einmal
   entblindet, wenn (a) Kalibrierungs-Auswertung abgeschlossen und
   der Kalibrierungsbericht eingefroren ist, (b) Auswerteskripte
   in der eingefrorenen Version vorliegen und an synthetischen
   Daten geprüft sind (§7.1), (c) H-/Δ-Tabellen-Hashes gegen das
   Freeze-Protokoll verifiziert sind. Entblindungsprotokoll:
   Datum/Zeit, Rollen anwesend, Hashes vor/nach, Access-Log-
   Auszug. Danach keine Änderung an Δ, H, Skripten oder Gates
   ohne Amendment + Zusatzbericht unter ursprünglichem Vertrag.
5. **Kalibrierungs-FAIL:** Verfehlt die Kalibrierung ein Gate,
   wird der Holdout **nicht** für eine Übernahmeentscheidung
   entblindet. Vorregistrierte Optionen (vor Freeze eine wählen):
   (i) Holdout bleibt versiegelt für einen Neuanlauf mit neuer
   Verfahrensversion und frischem Rater-Set (alte Holdout-
   Rohbewertungen werden unanalysiert vernichtet bzw. bleiben
   versiegelt; Items sind für die alten Rater verbrannt, für
   neue Rater unberührt), oder (ii) Entblindung nur für einen
   diagnostischen FAIL-Bericht, womit der Holdout für jede
   spätere Übernahmeentscheidung verbraucht ist. Empfehlung:
   (i), weil sie die einzige unberührte Auswertungsbasis erhält.

## 5. Rater-Protokoll (blind)

### 5.1 Rater-Set (Vertragswerte + Vorschläge)

- **≥ 3 Primärrater** bewerten jede Stufe; **≥ 2 Modellfamilien**,
  sofern Modell-Rater eingesetzt werden (Pilotvertrag §6).
  Vorschlag: genau 3 Primärrater (2 aus Familie A, 1 aus
  Familie B oder umgekehrt), damit ICC(2,1) und paarweise
  Differenzen einen festen Nenner haben. Mehr Rater sind vor
  Freeze möglich, ändern aber Nenner und Power und müssen dann
  in §7 festgeschrieben werden.
- **Human-Holdout:** ein menschlicher Rater (H1) bewertet den
  Holdout blind unter denselben Bedingungen (§5.4).
- Exakte Modellversionen, Generierungsparameter und
  Prompt-/Instruktionsversion (mit Hash) werden eingefroren.
  Modell-/Versionswechsel mitten in Phase B = Amendment;
  Bewertungen vor/nach getrennt ausgewiesen.
- Rater, die an Δ-Gewichten oder Stichprobenauswahl beteiligt
  waren, werden gekennzeichnet; Sensitivitätsauswertung ohne sie
  (§7.5). Für Modell-Rater heißt das: keine Feinabstimmung auf
  Pilot-Items, kein Retrieval auf Pilot-Daten.
- **Provenienz-Protokoll je Bewertung:** Rater-ID, Art
  (Mensch/Modell), Modellfamilie + exakte Version, Prompt-Hash,
  Generierungsparameter, Paket-ID/Hash, Item-ID (Oracle-ID),
  Start-/Endzeit, Werkzeugzugriffe (Soll: keine, §5.3),
  Rohantwort unverändert (Hash). Ohne vollständiges Protokoll
  zählt eine Bewertung nicht für die Gates.

### 5.2 Blindheitsvertrag

Rater sehen **ausschließlich**: Commander, eingefrorenen Kontext
(Bracket, Tischgröße, Strategie), Karten-Regelfakten (Name,
Manakosten, Typ, Oracle-Text, Stärke/Widerstand o. Ä. aus der
eingefrorenen Faktenquelle), Rubrik mit Ankern. Rater sehen
**niemals**:

- Usage-Daten, Preise, Besitz-/Sammlungsstatus, Altwerte
  (H, Bänder, frühere Ratings), Δ-Werte oder Δ-Status, Guides,
  Simulationsergebnisse (Pilotvertrag §5.2),
- Bewertungen anderer Rater, Stufenzugehörigkeit
  (Kalibrierung/Holdout/Retest/Regelkontrolle), Schicht/Flags,
  Gate-Schwellen im Detail, Paarungs- oder Ersatzstatus.

Feldliste des Rating-Pakets wird vor Freeze eingefroren; jedes
Paket trägt ID + Hash. **Restleckage, ehrlich:** Der Kartenname
ist sichtbar (für die Bewertung nötig); Modell-Rater können aus
Trainingswissen Popularität o. Ä. erinnern. Das ist nicht
eliminierbar und wird als Limitation berichtet. Gegenmaßnahmen:
Instruktion, nur Regelfakten und Rubrik zu verwenden;
Begründungspflicht (§5.3); Begründungen werden auf Verweise auf
verbotene Informationen geprüft — ein solcher Verweis ist ein
Blindheitsvorfall (HOLD-Prüfung, §8), auch wenn er folgenlos
erscheint.

### 5.3 Bewertungsformular und Ablauf je Item

- **Ein Item pro Sitzung/Kontext** (Vorschlag): kein sichtbarer
  Verlauf früherer Items, keine Rückmeldung, keine Werkzeuge,
  kein Browsing, kein Retrieval. Ist das technisch nicht
  umsetzbar, wird die tatsächliche Sitzungsstruktur vor Freeze
  protokolliert und als Limitation berichtet (**UNKNOWN** bis
  dahin).
- **Urteile je Item (Vorschlag, Skalen vor Freeze fixieren):**
  holistisches Urteil 0–100 (ganzzahlig) als Primärurteil;
  zusätzlich K1 Rollenwirkung, K2 Ressourceneffizienz,
  K4 Floor/Robustheit (je 0–100) und K3 Zusatz-Fit (−40 bis +40)
  als diagnostische Komponenten (Phase-A §2.2) — **ohne**
  H-Formel-Anwendung (§0.1). „Unbeurteilbar“ ist je Komponente
  als `null` mit Grundcode möglich; ein fehlendes holistisches
  Urteil ist ein fehlender Wert (§7.1), keine 0.
- **Begründungspflicht:** Freitextbegründung je Item mit den
  tragenden Regel-/Wirkungsaussagen; sie ist die Grundlage der
  Regelprüfung (G6, §5.5). „Keine Bewertung“ nur mit vorab
  definiertem Grundcode.
- Kein 5er-Raster-Zwang für Piloturteile (Vorschlag): ganzzahlige
  Skala, damit Differenzen nicht künstlich gerastert werden.
  Vergleich mit dem gerasterten H in §7.3 inkl. Sensitivität mit
  auf 5 gerundeter Referenz (half-up).

### 5.4 Human-Holdout

- H1 bewertet **alle 120 Holdout-Items je Commander** (240 Items;
  Vorschlag zur Schließung des im Pilotvertrag offenen Umfangs),
  blind nach §5.2/§5.3, in randomisierter Reihenfolge, vor der
  Entblindung. H1 weiß unvermeidlich, dass es sich um die
  Holdout-Menge handelt (nur diese Items werden vorgelegt), kennt
  aber weder H/Δ noch andere Bewertungen.
- Human-Bewertungen fließen **nicht** in Kalibrierung oder
  Primär-ICC ein. Auswertung: Übereinstimmung H1 vs.
  Modell-Referenz im Holdout (Median-Differenz, Anteil ≥ 15,
  Spearman/Kendall, Bland-Altman; §7.4) und Sensitivität der
  Mehrwert-Rechnung mit H1 als Referenz (§7.5).
- Fehlt der Human-Holdout oder ist er unvollständig, ist E3
  nicht erfüllt: Status UNKNOWN, keine Übernahmeempfehlung —
  kein Ersatz durch einen weiteren Modell-Rater.
- Zeitaufwand für H1: **UNKNOWN** (§9); die 240 Items sind die
  ehrliche Mengenangabe, keine Zeitbehauptung.

### 5.5 Regelkontrollen und Adjudikation (G6)

- Die 24 Regelkontroll-Items je Commander tragen vorab versiegelte
  Regel-Checkpoints (zu prüfende Regelfakten je Item, Antwort-
  schlüssel bei der Adjudikation, nicht bei Ratern/Analyse).
  Zusätzlich werden beanstandete Regelaussagen aus allen anderen
  Stufen geprüft.
- **Materielle Regel-Falschaussage (Definition vor Freeze
  fixieren, Vorschlag):** eine Aussage in Begründung oder Urteil,
  die eine Regel, Kartenwirkung oder Interaktion sachlich falsch
  darstellt und bei Korrektur das Urteil plausibel verändern
  könnte. Reine Wertungsdifferenzen sind keine Regelfehler.
- **Adjudikation:** unabhängige Prüfung jeder beanstandeten
  Aussage gegen den Regeltext/Oracle-Text, blind gegenüber Rater
  und Stufe, Entscheidung mit Begründung protokolliert.
  Strittige Fälle zählen bis zur Klärung als **offen**, nicht als
  0; G6 ist dann UNKNOWN, nicht PASS (Pilotvertrag §8).
  Einspruchsregel und Zweitprüfung vor Freeze fixieren.
- Nenner-Bericht: geprüfte Aussagen und Items je Stufe/Commander,
  beanstandet / materiell / offen als Zähler/Nenner.

## 6. Ablauf und Stufen-Gates (Reihenfolge vorregistriert)

| Schritt | Inhalt | Weiter nur wenn |
|---|---|---|
| 0 | Freeze (§10): Rahmen, Ziehung, Pakete, Rater, Skripte, Gates, Δ-/H-Hashes, Poweranalyse-Ergebnis | Freeze-Protokoll vollständig |
| 1 | Regelkontrollen (24/Commander, ≥ 3 Rater) + Adjudikation | G6 = 0 und keine offenen Fälle; sonst HOLD/Stopp (§8) |
| 2 | Methodenpilot (48/Commander): Formular, Prompt, Sitzungsablauf, Zeitmessung (§9) | Verfahrensfehler behoben; danach Prompt/Formular erneut einfrieren (Version + Hash). Methodenpilot-Bewertungen gehen in **keine** Gate-Auswertung ein; Items verbrannt |
| 3 | Hauptwelle: Kalibrierung + Holdout vermischt (240/Commander, ≥ 3 Rater), blind | Vollständigkeit/Provenienz geprüft; Holdout-Rohdaten sofort versiegelt (§4), nur Kalibrierung an die Analyse |
| 4 | Retest (12/Commander, ≥ 24 h Abstand), Paare (60/Commander) | Abstände/Provenienz protokolliert |
| 5 | Human-Holdout (120/Commander, H1) | vor Entblindung abgeschlossen und versiegelt |
| 6 | Kalibrierungs-Auswertung + Bericht eingefroren | G1–G5 Kalibrierung berichtet; bei FAIL §4.5 |
| 7 | Einmalige Holdout-Entblindung (§4.4), Holdout-Auswertung | E1–E5 entschieden, Status-Report (§7.7) |

Verfahrensänderungen nach Schritt 2 (Prompt, Formular, Rubrik,
Sitzungsstruktur) sind Amendments; sie machen bereits erhobene
Hauptwellen-Bewertungen für die geänderte Verfahrensversion
wertlos. Kein Tuning von Δ-Gewichten, Kontextfaktoren oder
Schwellen an Kalibrierungs- oder Holdout-Ergebnissen innerhalb
von Phase B; wer Gewichte ändern will, definiert eine neue
Variante und braucht eine neue unberührte Auswertungsbasis
(Pilotvertrag §9 sinngemäß).

## 7. Auswertung (vorregistriert)

### 7.1 Allgemeines

- **Referenzurteil:** `R_i = Median` der holistischen Urteile der
  Primärrater zu Item `i` (bei 3 Ratern der mittlere Wert).
  R ist eine Pilot-Referenz, **kein neues H** und kein
  Produktionswert. Komponenten K1–K4 nur diagnostisch.
- **Skripte:** versioniert, Hash im Freeze-Protokoll, Eingaben =
  unveränderte Rohdaten (Hash), Ausgaben mit Skriptversion und
  Eingabe-Hash. Vor erster Bewertung an synthetischen Daten mit
  bekanntem Ergebnis geprüft (inkl. Tie-/Grenzfälle); synthetische
  Daten fließen nie in die echte Auswertung. Keine händischen
  Korrekturen; Datenfehler nur über protokolliertes
  Korrekturverfahren (Original bleibt), sonst fehlender Wert.
- **Rundung:** Rechnung mit voller Präzision, Gate-Vergleiche
  ungerundet, Schwellen wörtlich („≥“/„≤“ schließt die Grenze
  ein). Anzeige: Koeffizienten/Anteile 2 Dezimalstellen,
  Punktwerte 1 Dezimalstelle, half-up (Vorschlag, Pilotvertrag
  §7.2). Prozentangaben immer als Zähler/Nenner.
- **Median bei gerader Anzahl:** Mittel der beiden mittleren
  Werte. **Rang-Ties:** mittlere Ränge (Spearman), Kendall als
  Tau-b. **Paar-Ties:** getrennt ausgewiesen (§3.4).
- **Fehlende Werte:** keine Imputation. Fehlende Bewertungen
  reduzieren den Nenner der betroffenen Auswertung und werden je
  Rater, Stufe, Schicht gezählt berichtet. **Vorschlag/Setzung:**
  > 5 % fehlende holistische Urteile je Stufe und Commander oder
  je Rater = HOLD (§8); die Grenze ist vor Freeze zu bestätigen
  (im Pilotvertrag offen). ICC rechnet auf Items mit vollständigen
  Primärrater-Urteilen; die Zahl ausgeschlossener Items wird
  berichtet — Ausschluss ist keine Heilung, bei Überschreitung
  der Fehlend-Grenze gilt HOLD statt PASS.

### 7.2 Gates G1–G6 (Schwellen unverändert, keine Senkung)

**Geltung (Vorschlag, strenger als gepoolt):** Jedes Gate muss
**je Commander** bestehen. G1–G3 werden primär auf der
Kalibrierung (120) und bestätigend auf dem Holdout (120)
geprüft; beide müssen bestehen (E1). G4/G5 auf dem Retest,
G6 über alle Stufen (§5.5). Gepoolte Werte (beide Commander,
Kalibrierung+Holdout) nur deskriptiv — Poolung darf ein
Commander-FAIL nicht verdecken. (Begründung: TAM-ICC lag als
Angabe bei 0,751, Chulane bei 0,904; Poolung würde genau das
verdecken, was das Gate prüfen soll.)

| Gate | Definition (vorregistriert) | Schwelle |
|---|---|---|
| G1 ICC(2,1) | Zwei-Wege-Zufallseffekte, absolute Übereinstimmung, Einzelmessung, auf holistischen Urteilen, je Commander und Stufe (Kalibrierung/Holdout). Formel unten. 95 %-KI berichtet | **≥ 0,80** (Punktschätzer) |
| G2 Median-Differenz | Je Item Median der absoluten paarweisen Rater-Differenzen (3 Paare), danach Median über Items | **≤ 10** |
| G3 Differenzen ≥ 15 | Anteil aller paarweisen absoluten Differenzen (Nenner 3·n Items) mit Wert ≥ 15 | **≤ 20 %** |
| G4 Retest-Median | Median der absoluten Retest-Differenzen `\|x_retest − x_erst\|` über alle Rater×Item-Retests je Commander | **≤ 5** |
| G5 Retest in ±10 | Anteil der Rater×Item-Retests mit `\|x_retest − x_erst\| ≤ 10` | **≥ 10/12** (bei 12 Items × 3 Ratern: ≥ 30/36), Zähler/Nenner berichtet |
| G6 Regelfehler | Materielle Regel-Falschaussagen nach Adjudikation (§5.5) | **0** |

Ausformulierungs-Entscheide, vor Freeze zu bestätigen (keine
Schwellenänderung):

- **G1-KI:** Berichtet wird das 95 %-KI (Methode im Skript
  eingefroren, Vorschlag: F-basiert nach Shrout–Fleiss/
  McGraw–Wong, ergänzt um Item-Bootstrap §7.4). Gate-Kriterium
  ist der Punktschätzer ≥ 0,80 wie vorgegeben; eine zusätzliche
  KI-Untergrenzen-Bedingung wäre eine Verschärfung und müsste
  vor Freeze ausdrücklich beschlossen werden — sie wird nicht
  nachträglich erfunden und nicht nachträglich fallen gelassen.
- **G5-Nenner:** 10/12 als Anteil aller Rater×Item-Retests
  (Pilotvertrag-Vorschlag). Zusätzlich Bericht je Rater; ob
  zusätzlich jeder Rater einzeln ≥ 10/12 erreichen muss
  (Verschärfung), ist vor Freeze zu entscheiden.
- **G2/G3-Population:** holistische Urteile. Komponenten-ICC/
  -Differenzen (K1–K4) nur diagnostisch, keine eigenen Gates.

**ICC(2,1)-Formel:** Mit `n` Items, `k` Ratern, `MSR` = mittleres
Quadrat der Items (Zeilen), `MSC` = mittleres Quadrat der Rater
(Spalten), `MSE` = Residual-MS der Zwei-Wege-ANOVA ohne
Replikation:

```
ICC(2,1) = (MSR − MSE) / (MSR + (k−1)·MSE + (k/n)·(MSC − MSE))
```

Negative Schätzwerte werden als solche berichtet, nicht auf 0
geklemmt. Items mit fehlenden Urteilen: §7.1.

### 7.3 Δ-Mehrwert im Holdout (E2, E5) — nur dort

Vergleich ausschließlich im Holdout, genau einmal nach
Entblindung (§4.4). Keine Abstimmung von H oder Δ an
Kalibrierung, Methodenpilot oder Regelkontrollen.

- **Analysepopulation primär:** Holdout-Items mit bestimmbarer
  Δ (Δ-Status bestimmbar nach eingefrorener Δ-Spezifikation;
  „unbekannt“ wird ausgelassen, nie als Δ = 0 eingesetzt) und
  vorhandener Referenz R. Abdeckung als Zähler/Nenner je
  Commander berichtet (bestimmbar x/120, Δ ≠ 0 y/120).
  **E5:** Liegt x unter der eingefrorenen Mindestabdeckung
  (§2.2 Nr. 3), ist der Mehrwert **UNKNOWN**, nicht PASS und
  nicht FAIL — die Datenlage trägt dann keine Entscheidung.
- **Primärmetrik (Vorschlag):** mittlere absolute Abweichung von
  der Referenz,
  `MAE_H = mean|H_i − R_i|`,
  `MAE_HΔ = mean|clip(0,100,H_i+Δ_i) − R_i|`,
  `Mehrwert = MAE_H − MAE_HΔ` (positiv = Δ hilft).
- **Mehrwert-Kriterium (Setzung, vor Freeze zu beschließen,
  unbelegt):** Vorschlag: `Mehrwert ≥ 1,0` Punkt **und**
  untere Grenze des 95 %-Bootstrap-KI (§7.4) > 0, je Commander.
  Begründung der Größenordnung: Δ ist auf ±4 gekappt, der
  Median-Differenz-Gatewert ist 10; ein Mehrwert unter 1 Punkt
  wäre gegenüber dem Rauschmaß praktisch bedeutungslos. Diese
  Begründung ist eine Setzung, kein Messwert. Wird ein anderes
  Kriterium beschlossen, ersetzt es diesen Vorschlag vor Freeze
  vollständig — nicht nach Entblindung.
- **G-Semantik:** Ob bei fehlender Evidenz `G = H` (Status
  unbekannt) oder `g = null`/`MISSING` gilt (Phase-A §2.4,
  Entweder-oder (d)), muss vor Freeze festgelegt sein, weil
  Anzeige und Statusmodell davon abhängen. Für die
  Mehrwert-Rechnung gilt unabhängig davon die Primärpopulation
  oben; eine Sensitivität über alle 120 Items mit Δ-unbekannt
  als Δ = 0 wird ausdrücklich als verdünnte Rechnung
  gekennzeichnet (§7.5).
- **Richtung ehrlich:** Kein Mehrwert = H bleibt, auch wenn Δ
  aufwendig gebaut wurde. Negativer Mehrwert wird mit denselben
  Zahlen berichtet wie positiver.

### 7.4 Ergänzende Auswertungen (verpflichtend, ohne eigene Schwelle)

- **Bland–Altman** je Rater-Paar und Commander/Stufe: Bias
  (Mittel der vorzeichenbehafteten Differenzen) und
  Übereinstimmungsgrenzen Bias ± 1,96·SD.
- **Spearman** (mittlere Ränge) und **Kendall Tau-b** zwischen
  Ratern; zusätzlich H vs. R und (H+Δ) vs. R im Holdout.
- **Cluster-Bootstrap** für Unsicherheit: Resampling-Einheit
  **Item** innerhalb Commander (Vorschlag; Cluster-Einheit im
  Pilotvertrag offen), 10.000 Replikationen (Setzung), Seed per
  Hash-Ableitung aus Master-Seed + Label, Perzentil-KI 95 %.
  Gilt für ICC, MAE-Mehrwert, Konkordanzen.
- **Paar-Konkordanz:** Anteil der 60 Paare je Commander, in denen
  die H-Ordnung bzw. die (H+Δ)-Ordnung mit dem Mehrheits-
  Paarurteil der Rater übereinstimmt; H-Gleichstände (5er-Raster)
  und Rater-Ties getrennt ausgewiesen; Δ als Tie-Breaker bei
  H-Gleichstand gesondert gezählt. Nur Kalibrierung, sekundär.
- **Human-Übereinstimmung** (§5.4) mit denselben Maßen.
- **Benjamini–Hochberg:** Testfamilie und Niveau vor Freeze
  einfrieren (Vorschlag: alle sekundären Signifikanztests dieser
  Vorregistrierung als eine Familie, q = 0,05); unkorrigierte und
  korrigierte Ergebnisse beide berichtet. Gates und
  Mehrwert-Kriterium sind keine BH-Tests, sondern
  Schwellenentscheide.
- **Gewichtssensitivität:** Δ-Gewichte (1,5/2,0/0,5) und Kappe
  (±4) nur **deskriptiv auf der Kalibrierung** variieren
  (Variationsgitter vor Freeze einfrieren); im Holdout wird
  ausschließlich das eingefrorene Δ ausgewertet. Sensitivität
  ersetzt kein Gate und wählt keine Gewichte aus.

### 7.5 Sensitivitäten (vorregistriert, ersetzen keine Gates)

1. Populationsgewichtung nach Primärschicht
   (`w_h = (N_h/N) / (n_h/n)`) für G2/G3 und Mehrwert, falls
   Mindestbesetzungen/Quoten/Δ-Substratifizierung die
   Stichprobe gegenüber dem Rahmen verzerren.
2. Mehrwert über alle 120 Holdout-Items mit Δ-unbekannt als 0
   (verdünnt, gekennzeichnet) und nur auf Items mit Δ ≠ 0.
3. Referenz auf 5er-Raster gerundet (half-up) statt ganzzahlig.
4. Referenz = Mittelwert statt Median der Raterurteile;
   Referenz = H1 (Human) im Holdout.
5. Ausschluss der TAM∩Chulane-Überschneidungs-Items;
   Ausschluss gekennzeichneter Rater (§5.1), falls anwendbar.
6. G2/G3 gepoolt über alle paarweisen Differenzen statt
   Item-Median-Kaskade (G2).

Abweichungen zwischen Primär- und Sensitivitätsergebnissen werden
berichtet, nicht durch Auswahl des günstigeren Werts aufgelöst.

### 7.6 Poweranalyse (offen — Freeze-Blocker)

Ob 120/120/60/12 für die Gates und das Mehrwert-Kriterium
ausreichend gepowert sind, ist **UNKNOWN** und vor dem Freeze zu
prüfen (Pilotvertrag: keine Power-Aussage bis dahin). Zu liefern
sind mindestens: erwartete ICC-KI-Breite bei n = 120, k = 3 unter
expliziten Annahmen; Nachweisbarkeit des Mehrwert-Kriteriums
unter der erwarteten Δ-Abdeckung (§2.2 Nr. 3: erwartungsgemäß
≈ 8 bzw. ≈ 19 Items mit Δ ≠ 0 in einem Zufalls-Holdout — ohne
Substratifizierung ist ein Mehrwert-Nachweis für TAM absehbar
nicht tragfähig). Annahmen der Poweranalyse werden als Annahmen
gekennzeichnet, nicht als Befunde. Ergibt die Poweranalyse, dass
ein Gate/Kriterium mit den Vertragsumfängen nicht entscheidbar
ist, ist das vor dem Freeze zu eskalieren (Umfang ändern =
Amendment vor Ziehung; Schwelle senken = ausgeschlossen).

### 7.7 Status-Report je Stufe

Nach jeder Stufe (§6) ein Bericht mit: Vertragsversion,
Freeze-Hash, Skriptversionen, Datenstand; Ist/Soll je Commander
und Schicht inkl. Ersetzungen und fehlender Werte;
Rater-Provenienz in Kurzform (Anzahl, Modellfamilien,
Human-Holdout, Retest-Abstände); Gate-Tabelle
(PASS / FAIL / NOT_RUN / UNKNOWN je Gate mit Zähler/Nenner bzw.
Schätzer + KI); ergänzende Auswertungen (§7.4); Abweichungen,
Amendments, HOLD-/Abbruch-Ereignisse, Blindheitsvorfälle — oder
ausdrücklich „keine“. Negative und Null-Ergebnisse mit denselben
Zahlen wie positive.

## 8. Abbruch- und HOLD-Kriterien

**HOLD** = Bewertung/Auswertung pausiert, Ursache geklärt,
Weiterarbeit nur nach protokollierter Entscheidung.
**Abbruch** = Phase B in dieser Form beendet; Ergebnisse als
abgebrochen berichtet, nicht als PASS/FAIL der Gates.
Kein stiller Neustart unter demselben Vertrag; Neustart = neuer
Freeze, neue Version, offengelegte Vorgeschichte.

### 8.1 HOLD-Ereignisse

- Bruch oder Verdacht auf Bruch der Blindheit (§5.2), inkl.
  Begründungen mit Verweis auf verbotene Informationen,
  Werkzeugzugriff auf verbotene Daten, Absprache zwischen Ratern.
- Holdout berührt, eingesehen oder für Entscheidungen genutzt,
  bevor die Entblindung anstand (§4); Access-Log-Lücke.
- Rahmen-, Seed-, Skript- oder Tabellen-Hash stimmt nicht mit
  dem Freeze-Protokoll überein; Ziehung nicht reproduzierbar.
- Provenienz eines Raters unvollständig; Modellversion
  unbekannt oder ohne Amendment gewechselt.
- Retest-Abstand < 24 h bei einem für G4/G5 vorgesehenen Retest
  (betroffene Bewertung ungültig, §3.5).
- Fehlende holistische Urteile über der eingefrorenen Grenze
  (§7.1, Vorschlag > 5 % je Stufe/Commander oder Rater).
- Schicht/Quote nicht besetzbar und Ersatzliste erschöpft (§2.3).
- Kontext-Mismatch zwischen H, Δ und Rating-Paket eines Items
  (§1); Δ- oder H-Tabelle nach Freeze verändert.
- Offene Adjudikationsfälle zu G6 (§5.5) — G6 bleibt UNKNOWN,
  Weiterarbeit in Folgestufen nur nach protokollierter
  Entscheidung.

### 8.2 Abbruch-Kriterien

- Blindheits- oder Holdout-Verstoß, der die betroffene
  Stichprobe unwiederbringlich kontaminiert (keine unberührte
  Ersatzbasis; Holdout für E2 wertlos).
- Materielle Regel-Falschaussagen (G6 > 0) mit systematischer
  Ursache, die ohne Verfahrensänderung nicht behebbar ist.
  Einzelner G6-Verstoß in den Regelkontrollen stoppt den
  Übergang zur Hauptwelle (§6 Schritt 1); Wiederaufnahme nur
  nach Ursachenklärung, Verfahrenskorrektur und neuen
  Regelkontrollen an unberührten Items per Amendment — die
  ursprünglichen 24 bleiben als FAIL berichtet.
- Rahmen oder Ziehung fehlerhaft (falsche Items, falsche
  Commander-/Kontextzuordnung), sodass Bewertungen nicht zur
  vorgesehenen Stichprobe gehören.
- Kalibrierungs-Gate-FAIL ohne tragfähige Korrekturhypothese:
  Pilot endet als FAIL-Bericht, Holdout nach §4.5 behandelt —
  keine Schwellen- oder Stichprobenheilung.
- Human-Holdout nicht erhebbar: E3 dauerhaft UNKNOWN; Pilot kann
  als Verfahrensstudie berichtet, aber nicht als
  Übernahmeentscheidung abgeschlossen werden.

Jedes HOLD-/Abbruch-Ereignis steht mit Ursache, betroffenen
Stichproben und Entscheidung im Status-Report (§7.7), auch bei
Abbruch.

## 9. Zeit- und Kostenrahmen — ehrlich UNKNOWN, wo unbelegt

Belegt sind nur die **Mengen** (Arithmetik aus den
Vertragsumfängen). Zeit je Bewertung, Modellkosten und
Human-Zeit sind in den Basisdateien nicht belegt und werden hier
**nicht erfunden**.

### 9.1 Mengengerüst (nachgerechnet)

| Posten | Rechnung | Menge |
|---|---|---:|
| Verschiedene Items | 312 × 2 Commander | 624 |
| Primärrater-Einzelbewertungen | 312 × 3 Rater × 2 Commander | 1.872 |
| Paarurteile | 60 × 3 × 2 | 360 |
| Retest-Bewertungen | 12 × 3 × 2 | 72 |
| Human-Holdout-Bewertungen | 120 × 2 | 240 |
| **Urteile gesamt** | | **2.544** |

Dazu kommen ohne Mengenangabe: Adjudikation (§5.5, Anzahl
beanstandeter Aussagen **UNKNOWN**), Rahmen-/Ziehungs-/
Paketbau, Skriptbau + synthetische Tests, Berichte je Stufe.
Regelkontroll-Checkpoints (§5.5) müssen vor Freeze erstellt
werden; Aufwand **UNKNOWN**.

### 9.2 Zeit

- **Gesamtdauer: UNKNOWN.** Keine belegte Zeit je
  Einzelbewertung (Modell oder Human), keine belegte
  Sitzungs-/Durchsatzannahme in den Basisdateien.
- **Einzige harte Zeitbedingung:** Retest-Abstand ≥ 24 h (§3.5);
  die Hauptwelle muss daher mindestens 24 h vor der
  Retest-Welle abgeschlossen sein. Stufenreihenfolge §6 erzwingt
  zusätzlich sequenzielle Blöcke (Regelkontrollen und
  Methodenpilot vor der Hauptwelle, Entblindung zuletzt).
- **Formel statt Scheinzahl:** Kalenderzeit ≈
  Σ (Urteile je Rater × Zeit je Urteil) über die sequenziellen
  Blöcke + Adjudikations- und Auswertungszeit. Alle Faktoren
  außer den Urteilszahlen sind **UNKNOWN**.
- **Messplan (vorregistriert):** Der Methodenpilot (§6 Schritt 2)
  protokolliert Start-/Endzeiten je Bewertung; erst daraus wird
  eine Zeitprognose für Hauptwelle/Retest/Paare abgeleitet und
  im Methodenpilot-Bericht mit Ist-Zahlen berichtet. Human-Zeit
  wird erst durch den Human-Holdout selbst bekannt; eine
  vorherige Zusage an H1 über die Dauer wäre unbelegt und ist zu
  vermeiden bzw. als Schätzung ohne Grundlage zu kennzeichnen.

### 9.3 Kosten

- **Gesamtkosten: UNKNOWN.** Modell-Rater: Anbieter, exakte
  Versionen, Tokenmengen je Bewertung (Paketgröße, Begründung-
  länge) und Preise sind nicht eingefroren/belegt. Human-Rater:
  keine Vergütungsannahme belegt. Infrastruktur
  (Versiegelung, Ablage): Verfahren offen (§4.2).
- **Formel:** Kosten = Σ über Rater (Bewertungen × Kosten je
  Bewertung) + Human-Aufwand + Infrastruktur. Erst nach
  Rater-Festlegung und Methodenpilot-Messung (Token/Zeit je
  Bewertung) ist eine Zahl seriös nennbar; sie gehört dann als
  Ist-Prognose in den Methodenpilot-Bericht, nicht in diese
  Vorregistrierung.
- Keine bezahlten Dienste werden durch diese Vorregistrierung
  beauftragt; Kostenfreigabe ist eine eigene Entscheidung vor
  Freeze.

## 10. Freeze-Checkliste (alles vor der ersten Bewertung)

Keiner dieser Punkte darf erst nach Einsicht in Bewertungen
entschieden werden. „Vorschlag“ oben ist erst mit Freeze bindend.

- [ ] Kontext je Commander (Bracket, Tischgröße, Strategie,
      Snapshot) benannt; H-/Δ-/Paket-Kontext identisch (§1).
- [ ] H-Tabelle und Δ-Spezifikation (Kanaldefinitionen, Skalen,
      Mindest-n, Kontextfaktoren, Lineage) versioniert + Hash;
      G-Semantik (Entweder-oder (d)) festgelegt (§0, §7.3).
- [ ] Rahmen eingefroren: Quelle, Stand, Kriterien, Oracle-IDs,
      Primärschicht-Regel inkl. Restschicht, Flag-Definitionen
      (schwach/neu/selten) (§2).
- [ ] Besetzungstabelle Ist/Soll je Schicht/Stufe inkl.
      Querschnittsquoten und Δ-Mindestabdeckung im Holdout;
      Machbarkeit am Rahmen geprüft (§2.2).
- [ ] Ziehung: Seed-Ableitung, Hash-Rang-Algorithmus,
      Quoten-Korrektur, Ersatzlisten, Skriptversion/Hash,
      Reproduktionsprüfung bestanden (§3).
- [ ] Holdout-Versiegelung: Rollenbesetzung, Verfahren,
      Schlüsselverwahrung, Access-Log, Entblindungs- und
      Kalibrierungs-FAIL-Option (§4).
- [ ] Rater-Set: ≥ 3 Primärrater, ≥ 2 Modellfamilien, exakte
      Versionen/Parameter, Prompt-Hash, Sitzungsstruktur,
      Paket-Feldliste, Formular/Skalen, Grundcodes (§5).
- [ ] Human-Holdout: Umfang 120/Commander bestätigt oder
      ersetzt, Blindheit, Reihenfolge (§5.4).
- [ ] Regel-Checkpoints versiegelt, Materialitäts-Definition,
      Adjudikations-/Einspruchsverfahren (§5.5).
- [ ] Auswertung: Skripte + synthetische Tests, Rundung,
      Tie-Regeln, Fehlend-Grenze, Gate-Ausformulierungen
      (G1-KI-Rolle, G5-Nenner/Pro-Rater), Mehrwert-Kriterium,
      Bootstrap-Parameter, BH-Familie/Niveau,
      Sensitivitätsgitter (§7).
- [ ] Poweranalyse durchgeführt, Ergebnis und Annahmen
      protokolliert; Eskalation falls nicht entscheidbar (§7.6).
- [ ] HOLD-/Abbruch-Kriterien bestätigt (§8).
- [ ] Zeit-/Kostenrahmen: weiterhin UNKNOWN oder mit belegten
      Faktoren ersetzt; keine Scheinzahlen (§9).
- [ ] Freeze-Protokoll (Pilotvertrag Anhang A) vollständig:
      Version, Datum/Zeit, alle Hashes, offene Punkte = keine
      oder mit Begründung, Amendments = keine.

Erst wenn diese Checkliste geschlossen und der Freeze vor der
ersten Bewertung erfolgt ist, gilt Phase B als vorregistriert
gestartet. Bis dahin: **NOT_RUN**, keine Produktion, kein
Gesamtscore, H unverändert.

---

*Ende der Vorregistrierung. Nächster Schritt ist die
Freeze-Entscheidung über die markierten Vorschläge/Setzungen und
die Poweranalyse — nicht die erste Bewertung.*
