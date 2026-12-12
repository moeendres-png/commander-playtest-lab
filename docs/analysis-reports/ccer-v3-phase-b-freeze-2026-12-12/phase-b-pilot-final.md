# CCER/Deck-Fit Phase B — Pilot Finalwahl (Freeze B3 + B4)

> **SUPERSEDED IN UMFÄNGEN / SCOPE (Disposition 2026-12-12,
> `phase-b-disposition-superseded.md`):** Design B dieser Datei
> (48/24/≥48, Triaden-Gate ≥44/48, 1.506 Einheiten, nur 6P) ist
> durch Methodenfreeze v3 §10.2 (Design-A-Umfänge) und im Scope
> durch `phase-b-b5-scope-amendment.md` (BR3/BR4/BR5 × 5P/6P,
> BR2 raus) ersetzt. Diese Datei bleibt nur als Historie/
> Herkunft der Design-B-Zahlen im Paket; maßgeblich sind v3 +
> Scope-Amendment, Aktivierung erst als v4.0.0 nach Fresh-Eye +
> Hans-Go. Pilot NOT_RUN, Produktion BLOCKED.

**Status:** Finalwahl zur Vorregistrierung, **nicht gestartet, keine
Bewertung erhoben, keine Produktion.** Der Pilot startet erst,
wenn **Freeze B0–B4 vollständig geschlossen** ist. Diese Datei ist
ausschließlich:

- **Freeze B3:** Stichproben, Blindheit, Rater- und Ablaufvertrag;
- **Freeze B4:** Auswertungsvertrag, Gates und Entscheidungslogik.

B0–B2 werden hier nicht neu definiert. Ihre eingefrorenen
Ergebnisse (u. a. Kontext-, H-/Δ-, Daten- und Governance-Spezifikation
mit Version und Hash) sind Eingaben. Fehlt eine Eingabe oder
widerspricht sie dieser Datei, ist das ein Freeze-Blocker — kein
Anlass, sie im Pilot still zu ersetzen. „Freeze B3/B4“ ist nicht
mit Bracket 3/4 zu verwechseln.

**Basis:** `phase-b-pilot-vorregistrierung.md` (Governance,
Blindheit, Holdout-Versiegelung) und `phase-a-bericht.md`, beide **nicht** in diesem
Verzeichnis enthalten (externe Historie, s. Disposition), aktualisiert auf die Finalwahl. Die
frühere Umfangslogik (u. a. 120 Kalibrierung + 120 Holdout je
Commander) ist durch die untenstehenden Umfänge **ersetzt** und darf
nicht mit ihnen vermischt werden.

**Herkunftsdisziplin:** Zahlen sind Finalwahl/Setzung, nachgerechnete
Arithmetik oder **UNKNOWN**. Eine Setzung ist kein Messwert.
**NOT_RUN ≠ PASS, UNKNOWN ≠ PASS.** Keine Gate-Senkung nach
Einsicht in Ergebnisse.

---

## 1. Gegenstand und harte Grenzen

### 1.1 H Balanced und G

Primär-H ist **H Balanced**:

```text
H = clip(0, 100, 0,45·K1 + 0,25·K2 + 0,30·K4 + 0,30·K3)
K1 Rollenwirkung        0–100
K2 Ressourceneffizienz  0–100
K4 Floor/Robustheit     0–100
K3 Zusatz-Fit          −40 bis +40
```

Die Koeffizientensumme ist 1,30; der Clip bei 0/100 ist Teil der
Definition und wird nicht nachträglich „normalisiert“. Je Rater wird
`H_r` aus dessen K-Werten berechnet; der Kartenwert ist der Median
der drei `H_r`. Das holistische Urteil wird getrennt erhoben und
nicht in H hineingerechnet; es dient der Verfahrensvalidierung
(ICC, Abweichungen, Retest) und als Human-Referenz im Holdout.

`G = clip(0, 100, H + Δ)` mit der in B0–B2 eingefrorenen
Δ-Spezifikation (Kanaldefinitionen, Gewichte, Kappe, Mindest-n,
Lineage, Status „bestimmbar/unbekannt“). Diese Datei ändert Δ nicht.
Δ-unbekannt wird nie als Δ = 0 eingesetzt. Weder H noch G fließt in
einen Stärke-Index; ein separater Gesamtscore bleibt Owner-Entscheid
und ist nicht Gegenstand des Piloten.

### 1.2 Strikte Tischtrennung, 6P-Referenz

- Tischgrößen **4, 5, 6, 7 und 8 Spieler sind getrennte Kontexte**.
  Keine Poolung, keine Interpolation, keine Übertragung eines
  Urteils oder Gate-Ergebnisses von einer Tischgröße auf eine andere.
- **6P ist der Referenzkontext** des Piloten: Rubrik und Anker sind
  auf 6P kalibriert. Der Pilot validiert nur die tatsächlich
  pilotierten 6P-Kontexte (TAM und Chulane, jeweils mit dem in
  B0–B2 eingefrorenen Bracket/Strategie-/Snapshot-Kontext).
- Für 4P, 5P, 7P und 8P lizenziert ein bestandener 6P-Pilot **keine**
  Aussage. Jede weitere Tischgröße braucht eigene Urteile und
  eigene Gate-Prüfung nach demselben Vertrag oder bleibt
  ausdrücklich unvalidiert/`UNKNOWN`.
- Ebenso getrennt: Commander, Bracket, Strategie und Snapshot.
  Ein Kontextwechsel ist ein neuer Kontext, kein Diskontfaktor.

### 1.3 Entscheidungslogik

G wird für einen Kontext nur dann zur Übernahme vorgeschlagen, wenn
**alle** Bedingungen erfüllt sind:

| # | Bedingung |
|---|---|
| E1 | Freeze B0–B4 vor der ersten Bewertung geschlossen |
| E2 | Preflight-Gates je Rater bestanden (§3) |
| E3 | Blindpilot-Gates je Kontext bestanden (§4) |
| E4 | Retest-Gates bestanden (§5) |
| E5 | Human-Holdout vollständig, blind und unberührt erhoben (§6) |
| E6 | MAE-Mehrwert von G gegenüber H: Punktschätzer **≥ 1,0 Punkt** und untere Grenze des 95%-KI **> 0**, je Kontext (§7.3) |
| E7 | Robustheit bestanden (§8), kein ungelöstes HOLD-/Blindheitsereignis (§9) |

Sonst gilt: G nicht übernommen, Ergebnis als FAIL/UNKNOWN
berichtet. „Nicht schlechter“ ist kein Mehrwert. Ein Kontext kann
bestehen und der andere fallen; Poolung darf ein Kontext-FAIL nicht
verdecken.

---

## 2. Freeze B3 — Stichproben und Blindheit

### 2.1 Kontexte und Disjunktheit

Pilot-Kontexte: **TAM-6P** und **Chulane-6P** (Bracket, Strategie,
Snapshot aus B0–B2). Alle Umfänge unten gelten je Kontext, wo nicht
ausdrücklich „gesamt“ steht.

- Preflight-, Blindpilot- und Human-Holdout-Karten sind paarweise
  disjunkt. Ankerkarten sind ein eigener, bekannter Satz und zählen
  in keinem Gate-Nenner. Retest ist eine Teilmenge des Blindpiloten.
- Ziehung stratifiziert nach Primärrolle (Länder, Ramp, Schutz,
  Removal, Engines, Finisher, Übrige) und den Querschnittsmerkmalen
  schwache Karten, neue Karten, seltene Mechaniken; Definitionen,
  Besetzungstabelle (Ist/Soll), Rahmenliste und Hashes werden vor
  der Ziehung eingefroren. Unterbesetzung wird berichtet, nicht
  durch Umdefinition geheilt.
- Der Human-Holdout wird zusätzlich nach Δ-Status (bestimmbar /
  unbekannt) substratifiziert, damit der Mehrwert-Vergleich nicht
  an wenigen Δ-bestimmbaren Karten hängt. Zielpopulation des
  Primärvergleichs sind die Δ-bestimmbaren Karten; Abdeckung und
  Zahl mit Δ ≠ 0 werden als Zähler/Nenner berichtet (§7.3).
- Deterministische Hash-Rang-Ziehung mit vorab festgelegter
  Seed-Ableitung aus Rahmen- und Vertragshash, Ersatzliste je
  Schicht in eingefrorener Reihenfolge, Reproduktionsprüfung vor
  Start. Kein Seed-Shopping; Seedwechsel = Amendment und macht
  erhobene Bewertungen für die neue Stichprobe wertlos.
- Holdout-Listen und -Rohdaten versiegelt bei einer Verwahrung, die
  nicht zugleich Analyse ist; Hash-Commitments und Access-Log im
  Freeze-Protokoll; einmalige Entblindung erst nach eingefrorener
  Blindpilot-Auswertung und an synthetischen Daten geprüften
  Auswerteskripten. Kein Rückfluss aus dem Holdout in Gewichte,
  Prompts oder Auswahl.

### 2.2 Rater

- **3 Modell-Rater**, aus **mindestens 2 Modellfamilien**;
  **3 Familien sind angestrebt**. Bei nur 2 Familien wird die
  Verteilung (2+1) offengelegt und eine Leave-one-family-out-
  Sensitivität berichtet (§8). Exakte Modellversionen,
  Generierungsparameter und Prompt-Hash eingefroren; Wechsel
  mitten im Pilot = Amendment, Bewertungen getrennt ausgewiesen.
- Rater sind an Stichprobenauswahl und Δ-Gewichten nicht beteiligt;
  kein Retrieval, keine Werkzeuge, kein Browsing, ein Item pro
  Sitzung/Kontext ohne Verlauf und ohne Rückmeldung. Ist das
  technisch nicht umsetzbar, wird die tatsächliche Sitzungsstruktur
  vor Freeze protokolliert und als Limitation berichtet.
- Provenienz je Bewertung: Rater-Pseudonym, Familie/Version,
  Prompt-Hash, Paket-ID/Hash, Oracle-ID, Kontext, Zeitstempel,
  Rohantwort-Hash. Ohne vollständiges Protokoll zählt eine
  Bewertung in keinem Gate.

### 2.3 Blindheitsvertrag

Rater sehen ausschließlich: Commander, eingefrorenen Kontext
(Bracket, Tischgröße 6P, Strategie), Karten-Regelfakten aus der
eingefrorenen Faktenquelle (Name, Manakosten, Typ, Oracle-Text,
Stärke/Widerstand o. Ä.) und die Rubrik mit Ankern.

Rater sehen **niemals**: Usage-Daten, Preise, Besitz-/
Sammlungsstatus, Altwerte (H, Bänder, frühere Ratings), Δ-Werte
oder Δ-Status, Guides, Simulationsergebnisse, Bewertungen anderer
Rater, Stufen-/Schichtzugehörigkeit, Gate-Schwellen im Detail,
Paarungs- oder Ersatzstatus.

Ehrliche Restleckage: Der Kartenname ist sichtbar; Modell-Rater
können Popularität aus Trainingswissen erinnern. Gegenmaßnahmen:
Instruktion, nur Regelfakten und Rubrik zu verwenden;
Begründungspflicht je Item; Begründungen werden auf Verweise auf
verbotene Informationen geprüft — ein solcher Verweis ist ein
Blindheitsvorfall (HOLD-Prüfung, §9).

### 2.4 Urteilsformular

Je Karte: K1, K2, K4 (0–100), K3 (−40 bis +40), holistisches Urteil
(0–100, ganzzahlig), Freitextbegründung mit den tragenden Regel-/
Wirkungsaussagen. „Unbeurteilbar“ nur als `null` mit Grundcode; ein
fehlendes holistisches Urteil ist ein fehlender Wert, keine 0.
Kein 5er-Raster-Zwang. Paarurteile: A stärker / B stärker /
Gleichstand, A/B-Position je Paar und Rater randomisiert;
Gleichstand wird als Tie gezählt, nie als halber Treffer.

---

## 3. Preflight (je Rater)

Verfahrens- und Regelprüfung vor dem Blindpiloten. Umfang **je
Rater**: **12 Karten in Triaden, 6 Mechanikfragen, 8 Paare,
6 holistische Karten**.

| Gate | Nenner | Schwelle |
|---|---|---|
| Triaden | 12 Kartenplatzierungen je Rater | **≥ 11/12** je Rater |
| Mechanik | 6 Fragen je Rater, 18 gesamt | **18/18** (also 6/6 je Rater) |
| Paare | 8 je Rater | erhoben, kein eigenes Gate; harte Inversion (§4.2) = HOLD-Prüfung |
| Holistisch | 6 Karten je Rater | erhoben, kein eigenes Gate; Formular-/Skalenprüfung |

- Triaden-Scoring: 12 Karten in 4 Triaden; gezählt wird die
  korrekte Platzierung jeder Karte in der vorab versiegelten
  Referenzordnung (11/12 = 91,7 %). Die exakt korrekte Triaden-
  Ordnung (x/4) wird zusätzlich berichtet.
- Mechanikfragen prüfen materielle Regelfakten mit versiegeltem
  Antwortschlüssel; **ein einziger Fehler ist ein FAIL** (18/18).
- FAIL-Folge: Rater startet nicht in den Blindpiloten. Ursache
  klären, Verfahren/Prompt ggf. korrigieren und neu einfrieren,
  Preflight mit **frischen, unberührten Items** wiederholen.
  Verbrannte Preflight-Items werden nie wiederverwendet; der
  ursprüngliche FAIL bleibt berichtet.
- Preflight-Zeiten werden protokolliert; erst daraus ist eine
  Zeitprognose ableitbar (§10). Preflight-Ergebnisse gehen in
  keine Gate-Auswertung des Blindpiloten ein.

---

## 4. Blindpilot

### 4.1 Umfang je Kontext

- **48 Testkarten je Kontext + 12 Ankerkarten je Kontext.**
  Anker spannen Rollen und Wertbänder, werden von jedem Rater
  bewertet (Driftkontrolle) und zählen in keinem Gate-Nenner.
- Triaden: die 48 Testkarten in 16 Triaden je Kontext und Rater.
- Holistisch/Komponenten: **24 Karten × 3 Rater je Kontext**
  (vorregistrierte, stratifizierte Teilmenge der 48; K1–K4 +
  holistisch je Urteil).
- Paare gesamt (beide Kontexte, je Rater): **24 gerichtete
  Allgemeinpaare** (12 je Kontext) **+ 12 Chulane-Interaktionspaare**
  = **36 gerichtete Paare**; dazu **18 Tie-Paare** (9 je Kontext).
  Gerichtete Paare haben eine versiegelte Referenzrichtung mit
  Mindestabstand; Tie-Paare liegen in der eingefrorenen
  Äquivalenzbandbreite. Paaraufgabe in getrennter Sitzung nach den
  Einzelbewertungen, Reihenfolge randomisiert.

### 4.2 Gates

| Gate | Definition | Schwelle |
|---|---|---|
| Triaden | korrekte Platzierungen, je Rater und Kontext | **≥ 44/48** (91,7 %) |
| ICC | ICC(2,1), holistische Urteile, 24 Karten × 3 Rater, je Kontext | **≥ 0,80** (Punktschätzer, 95%-KI berichtet) |
| Median-Abweichung | Median der absoluten paarweisen Rater-Differenzen (24·3 = 72 Paare), je Kontext | **≤ 10** |
| Große Differenzen | Anteil paarweiser Differenzen ≥ 15 (Nenner 72), je Kontext | **≤ 20 %**, d. h. **≤ 14/72** (15/72 = 20,8 % wäre FAIL) |
| Gerichtete Paare | korrekte Richtung, je Rater, gesamt | **≥ 29/36** (80,6 %) |
| Harte Inversionen | Wahl der klar schwächeren Karte entgegen der versiegelten Referenz mit Mindestabstand | **0** |
| Tie-Paare | korrekt als Gleichstand erkannt, je Rater, gesamt | **≥ 15/18** (83,3 %) |

Ausformulierungen, die die Schwellen nicht senken:

- Triaden-, ICC- und Abweichungs-Gates gelten **je Kontext**;
  Paar-Gates gelten je Rater über beide Kontexte (Finalwahl-
  Nenner), werden aber zusätzlich je Kontext und für die
  12 Chulane-Interaktionspaare getrennt als Zähler/Nenner
  berichtet. Eine kontextspezifische Paar-Aussage ist damit nicht
  lizenziert; 0 harte Inversionen gilt in jeder Teilmenge.
- ICC(2,1): Zwei-Wege-Zufallseffekte, absolute Übereinstimmung,
  Einzelmessung,
  `ICC = (MSR − MSE) / (MSR + (k−1)·MSE + (k/n)·(MSC − MSE))`
  mit n = 24, k = 3. Negative Schätzwerte werden berichtet, nicht
  geklemmt. Bei n = 24 ist das KI breit; ein bestandener
  Punktschätzer ist kein Präzisionsbeweis und wird mit KI
  berichtet.
- Fehlende Urteile: keine Imputation. ICC rechnet auf Karten mit
  vollständigen Urteilen; ausgeschlossene Karten werden gezählt.
  Mehr als 5 % fehlende holistische Urteile je Kontext oder Rater
  = HOLD (§9), nicht PASS durch Ausschluss.
- Zusätzlich berichtet (ohne eigene Schwelle): Bland–Altman je
  Rater-Paar, Spearman/Kendall Tau-b, Komponenten-ICC (K1–K4),
  ICC der berechneten `H_r`, Anker-Drift je Rater, materielle
  Regel-Falschaussagen aus den Begründungen nach Adjudikation
  (Ziel 0; offene Fälle = UNKNOWN, nicht 0).

FAIL-Folge: kein Übergang in Human-Holdout-Auswertung oder
Produktion für den betroffenen Kontext. Diagnose, ggf. neue
Verfahrensversion mit frischer Stichprobe per Amendment; keine
Schwellen-, Stichproben- oder Ausschlussheilung. Der Human-Holdout
bleibt bei Blindpilot-FAIL versiegelt für einen Neuanlauf oder wird
nur diagnostisch entblindet und ist dann verbraucht — die Wahl
wird vor Freeze festgelegt.

---

## 5. Retest

- **12 Karten je Kontext** aus den 24 holistischen Blindpilot-
  Karten, stratifiziert gezogen, Liste bis zur Retest-Welle
  versiegelt. Dieselben 3 Rater, neue randomisierte Reihenfolge,
  ohne Retest-Kennzeichnung und ohne Erstbewertung.
- **Abstand ≥ 24 h** zwischen Erst- und Retest-Bewertung desselben
  Items durch denselben Rater; Zeitstempel protokolliert. Kürzerer
  Abstand macht die Retest-Bewertung ungültig.
- Gates je Rater und Kontext: **≥ 10 verwertbare Retests mit
  |Retest − Erst| ≤ 10** (Nenner 12 geplant; fehlende/ungültige
  zählen nicht als innerhalb) und **Median der absoluten
  Retest-Differenzen ≤ 5** über die verwertbaren Retests.

---

## 6. Human-Holdout

- **≥ 48 Karten + ≥ 48 Paare je Kontext**, disjunkt vom
  Blindpiloten, unberührt bis zur einmaligen Entblindung.
- **2 menschliche Prüfer** bewerten unabhängig und blind nach
  §2.3/§2.4 alle Karten (K1–K4 + holistisch + Begründung) und alle
  Paare ihres Kontexts. Ein **3. Prüfer** entscheidet nur bei
  Konflikt: Kartenkonflikt = holistische Differenz > 10 Punkte
  oder materielle Regeluneinigkeit; Paarkonflikt = unterschiedliche
  Richtung bzw. Tie gegen Richtung. Der 3. Prüfer sieht weder
  Prüfer-Identitäten noch H/Δ/G.
- Human-Referenz je Karte: Mittel der beiden holistischen Urteile,
  bei Konflikt Median der drei. Paar-Referenz: Mehrheit der
  abgegebenen Urteile. Human-Urteile fließen nicht in
  Blindpilot-Gates oder Δ-Gewichte ein.
- Für dieselben Holdout-Karten liegen vor Entblindung vor: H
  Balanced aus blinden Modell-Rater-Komponenten (3 Rater, §1.1)
  und Δ aus der eingefrorenen Spezifikation. Modell-Rater sehen
  Human-Urteile nie, Human-Prüfer sehen H/Δ/G nie.
- Fehlt der Human-Holdout oder ist er unvollständig, ist E5 nicht
  erfüllt: Status UNKNOWN, keine Übernahmeempfehlung, kein Ersatz
  durch einen weiteren Modell-Rater. Inter-Human-Übereinstimmung
  (ICC, Median-Differenz, Anteil ≥ 15, Konfliktquote) wird
  berichtet; sie ist kein nachträglich erfundenes Gate.
- Zeitaufwand der Prüfer: **UNKNOWN**, bis er gemessen ist. Die
  Mengenangabe (je Kontext 96 Karten- + 96 Paarurteile der beiden
  Prüfer, plus Konfliktfälle) ist keine Zeitbehauptung.

---

## 7. Freeze B4 — Auswertungsvertrag

### 7.1 Allgemeines

- Skripte versioniert, Hash im Freeze-Protokoll, vor erster
  Bewertung an synthetischen Daten mit bekanntem Ergebnis geprüft
  (inkl. Tie-/Grenzfälle). Eingaben sind unveränderte Rohdaten
  (Hash); keine händischen Korrekturen, Datenfehler nur über
  protokolliertes Korrekturverfahren, sonst fehlender Wert.
- Rechnung mit voller Präzision, Gate-Vergleiche ungerundet,
  Schwellen wörtlich („≥“/„≤“ schließt die Grenze ein).
  Prozentangaben immer als Zähler/Nenner. Median bei gerader
  Anzahl = Mittel der beiden mittleren Werte; Rang-Ties als
  mittlere Ränge (Spearman) bzw. Kendall Tau-b.
- Unsicherheit: Cluster-Bootstrap, Resampling-Einheit Karte
  innerhalb des Kontexts, 10.000 Replikationen, Seed per
  Hash-Ableitung, Perzentil-KI 95 %. Sekundäre Signifikanztests
  als eine Familie mit Benjamini–Hochberg (q = 0,05), korrigiert
  und unkorrigiert berichtet. Gates und Mehrwert-Kriterium sind
  Schwellenentscheide, keine BH-Tests.

### 7.2 Referenzwerte

- Modell-Referenz je Karte: Median der holistischen Urteile der
  3 Rater; H nach §1.1 aus den Medianen der `H_r`.
- Human-Referenz nach §6. Sie ist die Referenz des
  Mehrwert-Vergleichs, kein neues H und kein Produktionswert.

### 7.3 MAE-Mehrwert von G (E6) — nur im Human-Holdout

Primärpopulation je Kontext: Holdout-Karten mit bestimmbarem Δ und
vorhandener Human-Referenz. Berichtet werden: bestimmbar x/≥48,
Δ ≠ 0 y/≥48, effektives n des Vergleichs.

```text
MAE_H  = mean |H_i − R_i|
MAE_G  = mean |clip(0,100,H_i+Δ_i) − R_i|
Mehrwert = MAE_H − MAE_G        (positiv = G hilft)
```

**Kriterium je Kontext, beide Teile:** `Mehrwert ≥ 1,0` Punkt
**und** untere Grenze des 95%-Bootstrap-KI **> 0**. Kein Pooling
über Kontexte; ein Kontext-FAIL wird nicht durch den anderen
geheilt. Kein Mehrwert = H bleibt, auch wenn Δ aufwendig gebaut
wurde; negativer Mehrwert wird mit denselben Zahlen berichtet.

Ergänzend, ohne eigenes Gate: Paar-Konkordanz der H-Ordnung vs.
G-Ordnung gegen die Human-Paar-Referenz (Differenz mit
Bootstrap-KI, Ties getrennt ausgewiesen), Spearman/Kendall von H
und G gegen die Human-Referenz, Mehrwert nur auf Karten mit
Δ ≠ 0 und verdünnt über alle Holdout-Karten mit Δ-unbekannt als
Δ = 0 (ausdrücklich gekennzeichnet). Diese Rechnungen ersetzen
das Primärkriterium nicht und wählen keine Gewichte aus.

Power ehrlich: Ob ≥ 48 Karten je Kontext für „≥ 1,0 und untere
KI-Grenze > 0“ ausreichen, hängt an der Δ-Abdeckung und der
Streuung der gepaarten Fehlerdifferenzen und ist vor Freeze per
Simulation unter expliziten Annahmen zu prüfen (**UNKNOWN**, bis
sie vorliegt). Zeigt sie, dass das Kriterium nicht entscheidbar
ist, wird vor der Ziehung eskaliert (Umfang per Amendment erhöhen
oder Pilot als nicht entscheidungsfähig berichten) — die Schwelle
wird nicht gesenkt und der Holdout nicht nach Entblindung
aufgestockt.

### 7.4 Status-Report

Nach jeder Stufe: Vertrags-/Freeze-Version und Hashes, Ist/Soll je
Kontext und Schicht inkl. Ersetzungen und fehlender Werte,
Rater-Provenienz in Kurzform, Gate-Tabelle (PASS / FAIL /
NOT_RUN / UNKNOWN je Gate mit Zähler/Nenner bzw. Schätzer + KI),
ergänzende Auswertungen, Abweichungen, Amendments, HOLD-/
Abbruchereignisse und Blindheitsvorfälle — oder ausdrücklich
„keine“. Negative und Null-Ergebnisse mit denselben Zahlen wie
positive.

---

## 8. Robustheit

Robustheit ist ein eigenes Gate (E7), keine nachträgliche
Auswahl des günstigsten Werts:

- **Gewichte ±20 %:** Jeder H-Balanced-Koeffizient
  (0,45 / 0,25 / 0,30 / 0,30) und jedes Δ-Kanalgewicht wird
  einzeln um ±20 % variiert (one-at-a-time), dazu die
  Eckkombinationen aller Gewichte gemeinsam. Berichtet werden je
  Variante: MAE-Mehrwert (Punkt + KI), Rangkorrelation zur
  Primärordnung, Bandwechsel-Anteil, Gate-Status.
  **Robustheits-PASS:** Der Mehrwert-Punktschätzer bleibt unter
  jeder Einzelvariation > 0 und kein Blindpilot-Gate kippt.
  Kippt das Vorzeichen oder ein Gate, ist das Ergebnis fragil:
  keine Übernahme, auch wenn das Primärkriterium besteht.
  Eckkombinationen werden berichtet; ein Vorzeichenwechsel dort
  wird als Fragilität ausgewiesen, nicht wegdefiniert.
- **Weitere Sensitivitäten (vorregistriert):** Leave-one-rater-out
  und Leave-one-family-out; Referenz als Mittelwert statt Median;
  Referenz auf 5er-Raster gerundet (half-up); Anker ein-/aus-
  geschlossen (nur deskriptiv); Tie-Paare als halber Treffer statt
  getrennt; Populationsgewichtung nach Primärschicht;
  Ausschluss der TAM∩Chulane-Überschneidungs-Karten;
  Δ-Kappe-Variation nur deskriptiv auf Blindpilot-Daten.
- Im Human-Holdout wird ausschließlich das eingefrorene G
  ausgewertet. Sensitivitäten dort sind deskriptiv nach
  Entblindung und dürfen weder Gewichte auswählen noch ein
  verfehltes Primärkriterium heilen. Abweichungen zwischen
  Primär- und Sensitivitätsergebnissen werden berichtet.

---

## 9. HOLD- und Abbruch-Kriterien

**HOLD** = pausieren, Ursache klären, Weiterarbeit nur nach
protokollierter Entscheidung. **Abbruch** = Pilot in dieser Form
beendet, als abgebrochen berichtet. Kein stiller Neustart unter
demselben Vertrag.

HOLD-Ereignisse u. a.: Bruch oder Verdacht auf Bruch der Blindheit
(inkl. Begründungen mit Verweis auf verbotene Informationen);
Holdout vorzeitig berührt oder Access-Log-Lücke; Rahmen-, Seed-,
Skript- oder Tabellen-Hash weicht vom Freeze-Protokoll ab; Ziehung
nicht reproduzierbar; Provenienz unvollständig oder Modellversion
ohne Amendment gewechselt; Retest-Abstand < 24 h; fehlende
holistische Urteile > 5 % je Kontext/Rater; Schicht nicht
besetzbar und Ersatzliste erschöpft; Kontext-Mismatch zwischen
H, Δ und Rating-Paket (insbesondere Tischgröße); offene
Adjudikationsfälle zu materiellen Regel-Falschaussagen.

Abbruch u. a.: Blindheits-/Holdout-Verstoß mit unwiederbringlich
kontaminierter Stichprobe; materielle Regel-Falschaussagen mit
systematischer, ohne Verfahrensänderung nicht behebbarer Ursache;
fehlerhafte Rahmen-/Kontextzuordnung; Blindpilot-Gate-FAIL ohne
tragfähige Korrekturhypothese; Human-Holdout nicht erhebbar
(dann Verfahrensstudie ohne Übernahmeentscheidung). Jedes
Ereignis steht mit Ursache, betroffenen Stichproben und
Entscheidung im Status-Report.

---

## 10. Umfang ehrlich: Pilot vs. Produktion

### 10.1 Pilot-Mengen (Arithmetik aus den Finalwahl-Umfängen)

Entscheidungseinheiten, 2 Kontexte (TAM-6P, Chulane-6P):

| Posten | Rechnung | Menge |
|---|---|---:|
| Preflight | (12 + 6 + 8 + 6) × 3 Rater | 96 |
| Blindpilot Triaden | 48 × 2 Kontexte × 3 Rater | 288 |
| Blindpilot holistisch/Komponenten | 24 × 2 × 3 | 144 |
| Anker | 12 × 2 × 3 | 72 |
| Blindpilot Paare | (36 gerichtet + 18 Tie) × 3 Rater | 162 |
| Retest | 12 × 2 × 3 | 72 |
| Modell-Urteile zu Human-Holdout-Karten | 48 × 2 × 3 | 288 |
| Human-Holdout (2 Prüfer) | (48 Karten + 48 Paare) × 2 Kontexte × 2 Prüfer | 384 |
| **Pilot gesamt** | ohne 3.-Prüfer-Konfliktfälle | **1.506** |

Dazu kommen ohne Mengenangabe: Konfliktfälle des 3. Prüfers
(Anzahl **UNKNOWN**, Obergrenze 192), Adjudikation von
Regelaussagen, Rahmen-/Ziehungs-/Paketbau, Skriptbau und
synthetische Tests, Berichte je Stufe. Zeit und Kosten sind
**UNKNOWN**, bis Preflight-Zeiten und Rater-Festlegung vorliegen;
keine Scheinzahl. Einzige harte Zeitbedingung: Retest-Abstand
≥ 24 h und die Stufenreihenfolge Preflight → Blindpilot →
Retest/Human-Holdout → Entblindung.

### 10.2 Produktionsmaßstab bei strikter Tischtrennung

Phase-A-Kandidatenrahmen (vor Freeze neu zu zählen):
TAM 1.649 + Chulane 6.329 = **7.978 Karten** für einen
Bracket-Kontext. Strikte Tischtrennung 4–8P bedeutet:

```text
7.978 Karten × 5 Tischgrößen          = 39.890 Karten-Kontexte
39.890 Karten-Kontexte × 3 Rater      = 119.670 Urteile
```

Jedes dieser 119.670 Urteile ist ein vollständiges Urteil
(K1–K4 + holistisch + Begründung), keine Einzelzahl. Ehrlich
dazu:

- Das ist nur **ein Bracket**, zwei Commander, ein Snapshot.
  Jeder weitere Bracket, jede Strategie und jeder neue Snapshot
  vervielfacht den Umfang; Rahmenwachstum ist nicht eingerechnet.
- Nicht enthalten: Preflight, Triaden, Paare, Anker, Retest,
  Human-Holdout, Adjudikation, Wiederholungen bei
  Blindheits-/Verfahrensfehlern und die Gate-Validierung der
  Tischgrößen 4P, 5P, 7P, 8P (je eigener Pilot nach §3–§6 oder
  ausdrücklich unvalidiert).
- Der Pilot (1.506 Entscheidungseinheiten, ein 6P-Referenzkontext
  je Commander) ist damit um knapp zwei Größenordnungen kleiner
  als die Vollerhebung und beweist nichts über deren Kosten,
  Dauer oder Machbarkeit. Zeit/Kosten der 119.670 Urteile sind
  **UNKNOWN** und werden erst aus gemessenen Pilot-Zeiten und
  festgelegten Ratern seriös ableitbar.
- Wer den Produktionsumfang senken will (weniger Tischgrößen,
  weniger Rater, Teilrahmen), trifft eine Scope-Entscheidung mit
  entsprechend engerer Aussage — keine stille Poolung über
  Tischgrößen und keine Gate-Senkung.

---

## 11. Freeze-Checkliste B3 + B4 (alles vor der ersten Bewertung)

- [ ] Freeze B0–B2 geschlossen; Eingaben versioniert + Hash,
      Widersprüche zu dieser Datei = keine.
- [ ] Kontexte benannt (Commander × Bracket × 6P × Strategie ×
      Snapshot); H-/Δ-/Paket-Kontext identisch; strikte
      Tischtrennung in Datenmodell und Paketen erzwungen.
- [ ] H Balanced (0,45/0,25/0,30/0,30, Clip 0–100) und
      Δ-Spezifikation eingefroren; Δ-Status-Semantik festgelegt.
- [ ] Rahmen, Schicht-/Flag-Definitionen, Besetzungstabellen,
      Δ-Substratifizierung des Human-Holdouts, Ziehung/Seed/
      Ersatzlisten, Reproduktionsprüfung (§2.1).
- [ ] Holdout-Versiegelung: Rollen, Verfahren, Access-Log,
      Entblindungsregel, Blindpilot-FAIL-Option (§2.1, §4.2).
- [ ] Rater-Set: 3 Rater, ≥ 2 Familien (3 angestrebt), Versionen/
      Parameter, Prompt-Hash, Sitzungsstruktur, Paket-Feldliste,
      Formular/Grundcodes (§2.2–§2.4).
- [ ] Preflight-Items und Mechanik-Antwortschlüssel versiegelt;
      Triaden-/Paar-Referenzordnungen und Äquivalenzbandbreite
      versiegelt (§3, §4.1).
- [ ] Human-Holdout: 2 Prüfer + 3. Konfliktprüfer benannt
      (Pseudonyme), Blindheit, Konfliktdefinition (§6).
- [ ] Auswertung: Skripte + synthetische Tests, Bootstrap-
      Parameter, BH-Familie, Robustheitsgitter ±20 % (§7, §8).
- [ ] Power-Simulation für das MAE-Kriterium durchgeführt und
      protokolliert; Eskalation, falls nicht entscheidbar (§7.3).
- [ ] HOLD-/Abbruch-Kriterien bestätigt (§9); Zeit/Kosten
      weiterhin UNKNOWN oder mit belegten Faktoren ersetzt (§10).

Erst wenn B0–B4 geschlossen sind, gilt der Pilot als
vorregistriert gestartet. Bis dahin: **NOT_RUN**, keine
Produktion, kein Gesamtscore, keine Aussage für Tischgrößen
außerhalb des pilotierten 6P-Referenzkontexts.

---

*Ende der Finalwahl (Freeze B3 + B4). Nächster Schritt ist der
Freeze B0–B4 — nicht die erste Bewertung.*
