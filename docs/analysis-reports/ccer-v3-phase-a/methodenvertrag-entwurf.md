# CCER V3 — Methodenvertrag und vorregistrierter Pilotvertrag (Phase B)

**Status:** Entwurf, Phase A. Nur lokale Datei, kein Push, keine Aktivierung.
**Repo-Bezug:** `moeendres-png/commander-playtest-lab`
**Grundlage:** Hans-Auftrag; ChatGPT-Methodenentwurf CCER V3.
**Geltung:** Dieser Entwurf ändert weder V2C noch einen bestehenden Stärke-Index.
Erst eine ausdrückliche Owner-Entscheidung (Abschnitt 9) kann Phase B freigeben.

> Grundsatz: Unbekannt ist `null`, niemals `0`. Fehlende Evidenz wird
> ausgelassen und als Status `unbekannt` ausgewiesen — sie wird nicht als
> neutrale oder negative Evidenz gewertet. Keine erfundenen Zahlen: Alle
> numerischen Festlegungen in diesem Entwurf stammen aus der Grundlage;
> alles Übrige ist als vor Phase B einzufrierende Festlegung markiert.

---

## 1. Sieben getrennte Ebenen

CCER V3 trennt strikt sieben Ebenen. Keine Ebene darf stillschweigend in
eine andere einfließen; jede Überführung braucht eine hier definierte Regel.

| # | Ebene | Inhalt | Darf beeinflussen |
|---|-------|--------|------------------|
| 1 | Regelfakten | Oracle-Text, Typen, Kosten, relevante Regeln/Rulings, Bracket-, Strategie- und Tischgrößen-Kontext | Blindurteil H (als Eingabe) |
| 2 | Blindurteil H | Rubrikbewertung K1–K4 durch Rater, die nur Ebene 1 sehen | Gesamtscore G (als Basis) |
| 3 | Externe Evidenz | Usage (U), Playgroup (P), Guides (E) mit Herkunft, Nenner und Snapshot | G nur über die definierten, gekappten Terme U/P/E |
| 4 | Gesamtscore G | `clip(0,100, H+U+P+E)` | Slot-Priorität (als eine Eingabe unter mehreren) |
| 5 | Slot-Priorität | Deckbauliche Priorisierung im konkreten Deck-/Slot-Kontext | nichts im Score; reine Verwendungsebene |
| 6 | Simulation | Simulationsergebnisse jeder Art | **0 Scoregewicht** in H und G |
| 7 | Preis + Besitz | Preis, Verfügbarkeit, Besitz-/Sammlungsstatus | **0 Scoregewicht** in H und G |

### 1.1 Blindheit der Rater

Blindrater sehen **niemals**:

- Usage-Daten,
- Preise,
- Besitz-/Sammlungsstatus,
- Altbewertungen (inkl. V2/V2C-Werte und früherer H-/G-Werte),
- Guides,
- Simulationsergebnisse.

Blindrater sehen ausschließlich die Regelfakten (Ebene 1) im definierten
Kontext: Commander, Karte, Bracket, Strategie, Tischgröße. Jede Verletzung
der Blindheit macht das betroffene Urteil für H und für alle Gates ungültig;
der Vorgang wird als Protokollverstoß dokumentiert, nicht still korrigiert.

### 1.2 Trennungsfolgen

- Simulation, Preis und Besitz ändern weder H noch G (Negativtest N-08).
- Slot-Priorität ist keine Score-Ebene: Sie darf G verwenden, aber nicht
  rückwirkend verändern.
- Externe Evidenz verändert H nicht. H bleibt nach Feststellung unverändert
  archiviert, auch wenn U/P/E später vorliegen.

---

## 2. Blindurteil H

### 2.1 Formel

```
H = clip(0, 100, 0.45·K1 + 0.25·K2 + 0.30·K4 + 0.30·K3)
```

mit

- **K1 — Rollenwirkung:** Wie stark erfüllt die Karte ihre Rolle im
  gegebenen Commander-/Bracket-/Strategie-Kontext?
- **K2 — Ressourceneffizienz:** Wirkung relativ zu den gebundenen Ressourcen
  (Mana, Karten, Board, Zeit/Turns, weitere Kosten laut Oracle-Text).
- **K3 — Zusatz-Fit ohne Doppelzählung:** Kontextueller Zusatz- oder
  Abzugseffekt, der **nicht** bereits in K1, K2 oder K4 enthalten ist.
  Skala −40 bis +40. Was in K1/K2/K4 bewertet wurde, darf in K3 nicht
  erneut gezählt werden; die Begründung zu K3 muss benennen, welcher
  Effekt zusätzlich ist.
- **K4 — Floor/Robustheit:** Wert im ungünstigen, aber plausiblen Verlauf
  (Floor) und Empfindlichkeit gegenüber Störung, Removal, ungünstiger
  Spiellage und Abhängigkeiten.

K1, K2, K4: Skala 0–100. K3: Skala −40 bis +40.

### 2.2 V2-Kontrollmodelle (nur Vergleich, keine Übernahme)

Zum Methodenvergleich werden zwei V2-Gewichtungen als Kontrollmodelle
mitgeführt. Sie verändern H nicht und sind für Rater unsichtbar:

| Modell | K1 | K2 | K4 | K3 |
|--------|----|----|----|----|
| V3 (dieser Entwurf) | 0.45 | 0.25 | 0.30 | 0.30 |
| V2-Kontrolle TAM | 0.50 | 0.25 | 0.25 | 0.25 |
| V2-Kontrolle Chulane | 0.45 | 0.25 | 0.30 | 0.375 |

Der Vergleich V3 gegen die Kontrollmodelle erfolgt ausschließlich in der
Auswertung (Kalibrierung/Holdout, Abschnitt 6), nie durch Anpassung der
Gewichte an gesehenen Ergebnissen.

### 2.3 Anker je K

Jede K-Skala ist über Anker verankert. Rater vergeben Werte mit Bezug auf
den nächstliegenden Anker und begründen Abweichungen kurz.

**K1, K2, K4 — Anker 0 / 25 / 50 / 75 / 100:**

| Anker | Bedeutung (je K in seiner Dimension) |
|-------|--------------------------------------|
| 0 | Keine bzw. praktisch keine Leistung in dieser Dimension im gegebenen Kontext |
| 25 | Schwach: deutlich unter dem, was der Slot/die Ressource üblicherweise hergibt |
| 50 | Solide Mitte: erfüllt die Erwartung an einen durchschnittlichen Slot dieser Rolle |
| 75 | Stark: deutlich über der Slot-Erwartung, ohne die Dimension zu dominieren |
| 100 | Maximal: Obergrenze dessen, was in dieser Dimension im Kontext erreichbar ist |

**K3 — Anker −40 / −20 / 0 / +20 / +40:**

| Anker | Bedeutung |
|-------|-------------|
| −40 | Starker zusätzlicher Fit-Schaden außerhalb von K1/K2/K4 |
| −20 | Deutlicher zusätzlicher Fit-Nachteil |
| 0 | Kein zusätzlicher Fit-Effekt (neutral — nur bei begründeter Neutralität, nicht bei Unwissen) |
| +20 | Deutlicher zusätzlicher Fit-Vorteil |
| +40 | Starker zusätzlicher Fit-Vorteil außerhalb von K1/K2/K4 |

Abgrenzung: `K3 = 0` heißt „begründet kein Zusatz-Effekt“. Kann der Rater
K3 nicht beurteilen, ist K3 `null` (unbekannt), und H ist nicht berechenbar
— kein Ersatz durch 0.

### 2.4 Rollenvergleiche

- K1 wird immer **innerhalb der Rolle** verankert: Vergleichsmaßstab ist,
  was ein Slot dieser Rolle im selben Bracket/Strategie-/Tischgrößen-Kontext
  üblicherweise leistet — nicht ein rollenübergreifender Absolutwert.
- Die Rolle der Karte im Kontext wird vor der Bewertung aus den Regelfakten
  festgelegt und im Datensatz gespeichert (Abschnitt 7). Rater dürfen die
  Rolle nicht stillschweigend wechseln; eine abweichende Rolleneinschätzung
  wird als eigenes Feld dokumentiert und fließt nicht in K1 ein.
- Rollenvergleiche über Brackets oder Tischgrößen hinweg sind unzulässig:
  B5 ist nicht B3 (Negativtest N-09), H4 ist nicht H8 (Abschnitt 3).

### 2.5 Rundungsvertrag inkl. Tie-Cases (einzufrieren)

Der Rundungsvertrag wird **vor** dem Methodenpilot eingefroren und danach
nicht mehr geändert. Festzulegen und zu versionieren sind mindestens:

1. Rechengenauigkeit: K-Werte und Zwischenergebnisse werden ungerundet
   (volle Gleitkomma-Genauigkeit) verrechnet; gerundet wird nur bei der
   Ausgabe von H und G.
2. Ausgabegenauigkeit: Anzahl der Dezimalstellen für H und G in Anzeige
   und Datensatz (vor Phase B festzulegen).
3. Rundungsregel: eine einzige benannte Regel (z. B. kaufmännisch /
   half-up oder Banker's Rounding) — genau eine, für H und G gleich.
4. Tie-Cases: Exakt auf der Rundungsgrenze liegende Werte (z. B. `x.5`
   bei ganzzahliger Ausgabe) folgen ausschließlich der gewählten Regel;
   sie werden in der Negativtest-Matrix (N-06) mit synthetischen Fällen
   abgedeckt, inkl. negativer K3-Beiträge und Clamping-Grenzen 0/100.
5. Clamping-Reihenfolge: Erst Summe bilden, dann `clip(0,100, …)`, dann
   runden. Ein Wert von z. B. 100.4 wird zu 100 (Clip), nicht zu 100.4
   mit nachträglicher Kappung in der Anzeige.
6. Gleichstände in Rangfolgen (gleicher gerundeter H-/G-Wert) bleiben
   Gleichstände. Es gibt kein verstecktes Tie-Breaking über ungerundete
   Werte, Preise, Besitz oder Simulation; ein etwaiges Anzeige-Tie-Break
   muss als solches gekennzeichnet sein und ändert den Score nicht.

Jede Änderung des Rundungsvertrags nach dem Einfrieren ist eine neue
Rubrikversion und invalidiert Vergleichbarkeit mit früheren Werten.

### 2.6 Holistisches Gegenurteil

- Zusätzlich zu K1–K4 gibt jeder Rater ein **holistisches Gegenurteil**
  ab: eine Gesamtbewertung derselben Karte im selben Kontext, auf
  derselben 0–100-Skala wie H.
- Das Gegenurteil ist **unabhängig und blind**: Es wird ohne Kenntnis der
  eigenen K-Werte-Ergebnisse (keine Rückmeldung der berechneten H-Formel),
  ohne Kenntnis anderer Rater und unter denselben Blindheitsregeln
  (Abschnitt 1.1) abgegeben. Die Reihenfolge (K-Urteil vs. Gegenurteil)
  wird im Pilotprotokoll fixiert und für alle Rater gleich gehalten.
- Das Gegenurteil ersetzt H nicht und wird nicht in H eingerechnet. Es
  dient als Konsistenz- und Methodenprüfung: Systematische Abweichungen
  zwischen H und Gegenurteil sind ein Befund über die Rubrik, kein Anlass
  zur nachträglichen Gewichtsanpassung außerhalb des vorregistrierten
  Verfahrens (Abschnitt 6.5).

---

## 3. Tischgrößen: 4P–8P getrennt

- H wird je Tischgröße getrennt erhoben: **H4, H5, H6, H7, H8**.
- Fehlende Tischgröße = `unbekannt` (`null`). **Keine Interpolation**
  zwischen Tischgrößen, keine Übertragung (z. B. kein H6 aus H4/H8),
  keine Ableitung aus einer anderen Tischgröße.
- Ein aggregiertes Tischgrößen-Profil ist nur zulässig mit **expliziten
  Profilgewichten**, die vor der Erhebung eingefroren und im Datensatz
  mitgeführt werden:

  | Profilgewicht | w4 | w5 | w6 | w7 | w8 | Summe |
  |---------------|----|----|----|----|----|-------|
  | (vor Phase B einzufrieren) | – | – | – | – | – | 1.0 |

- Fehlt eine Tischgröße mit Gewicht > 0, ist das Profil `unbekannt`,
  sofern das eingefrorene Protokoll nicht ausdrücklich eine
  Umgewichtungsregel definiert; eine solche Regel wäre vor Phase B zu
  registrieren und in der Negativtest-Matrix abzudecken. Standard ist:
  kein Profil bei fehlender Komponente.
- U/P/E unterliegen denselben Tischgrößen-Grenzen (insbesondere P:
  keine 3–5P→6–8P-Übertragung, Abschnitt 4.3).

---

## 4. Gesamtscore G und externe Evidenz

### 4.1 Formel und Kappen

```
G = clip(0, 100, H + U + P + E)
```

| Term | Quelle | Kappe | Scorefähig nur wenn |
|------|--------|-------|---------------------|
| U | Usage-Evidenz | ±3 | Bedingungen Abschnitt 4.2 erfüllt |
| P | Playgroup-Evidenz | ±4 | Bedingungen Abschnitt 4.3 erfüllt |
| E | Guide-Evidenz | ±1 | Bedingungen Abschnitt 4.4 erfüllt |

- Maximale externe Gesamtanpassung: **±8** (3+4+1), vor Clamping
  (Negativtest N-11).
- **Fehlende Evidenz = ausgelassen + Status `unbekannt`, nicht 0.**
  Ein nicht scorefähiger Term wird nicht als 0 in die Summe eingesetzt,
  sondern fehlt; G wird dann mit den vorhandenen Termen berechnet und
  trägt die Statusangabe, welche Terme unbekannt sind. G ohne jede
  externe Evidenz ist rechnerisch gleich H, aber als „G, Evidenz
  unbekannt“ gekennzeichnet — nicht als „evidenzbestätigt neutral“.
- **H fehlt ⇒ G fehlt.** Ohne H gibt es kein G, auch bei 100 % Usage
  (Negativtest N-07). Externe Evidenz kann H niemals ersetzen.
- Simulation, Preis und Besitz haben in G **0 Scoregewicht**
  (Negativtest N-08).

### 4.2 U — Usage (±3)

- Schätzung per **Beta-Binomial-Shrinkage mit κ = 50** auf einen
  **Rollenprior p0**: Die beobachtete Usage wird mit Stärke κ zum
  Rollenprior geschrumpft; p0 wird je Rolle (und Kontext) vor der
  Auswertung festgelegt und mit Herkunft gespeichert.
- **N_eff ≥ 30** ist Mindestvoraussetzung für Scorefähigkeit.
- Qualitätsstaffel **q_U ∈ {1.0, 0.75, 0.5}**; darunter ist U
  **nicht scorefähig** (ausgelassen, Status unbekannt). Die Zuordnung
  der Staffel zu Evidenzqualitäten wird vor Phase B eingefroren.
- **Lift ist nur Anzeige:** Ein ausgewiesener Lift (Verhältnis zur
  Referenz) geht nicht in die Scoreformel ein; scorewirksam ist allein
  der geschrumpfte, qualitätsgewichtete und auf ±3 gekappte Term.
- **Keine Poolung überlappender Quellen/Brackets:** Überlappende
  Kohorten, Quellen oder Brackets werden nicht zusammengelegt, um N_eff
  oder Signifikanz zu erzeugen (Negativtest N-02). Jede U-Schätzung
  nennt genau eine Quelle, einen Bracket, einen Snapshot.
- **Fehlend ≠ 0:** Keine Usage-Daten ⇒ U ausgelassen, Status unbekannt.
- **Negatives U nur bei nachgewiesener Nichtauswahl:** Ein negativer
  U-Term setzt voraus, dass die Karte im Nenner tatsächlich zur Auswahl
  stand und nicht gewählt wurde. Bloßes Nichtauftauchen ohne
  nachgewiesene Auswahlmöglichkeit ist fehlende Evidenz, kein
  Negativbefund (Negativtest N-01, Nennerfehler).

### 4.3 P — Playgroup (±4)

Mindestvoraussetzungen (alle müssen erfüllt sein):

- **300 Spiele je Arm** (mit/ohne die Karte bzw. definierte Vergleichsarme),
- **≥ 20 Piloten**,
- **≥ 25 Decks**,
- **≤ 15 %** der Spiele von einem einzelnen Piloten.

Weitere Regeln:

- Scorewirksam ist die **konservative 95 %-Intervallgrenze d\***:
  Maßgeblich ist die dem Nullpunkt nächste Grenze des 95 %-Intervalls,
  nicht der Punktschätzer. **Schließt das Intervall die 0 ein, gibt es
  kein P** (ausgelassen, Status unbekannt bzw. nicht scorefähig;
  Negativtest N-10).
- **q_P ≤ 0.5, beobachtend:** Der Qualitätsfaktor für P ist auf höchstens
  0.5 begrenzt; P bleibt ein beobachtender (nicht kausaler) Term und wird
  als solcher gekennzeichnet.
- **Keine 3–5P→6–8P-Übertragung:** Playgroup-Evidenz aus Tischgrößen
  3–5P darf nicht auf 6–8P übertragen werden (und umgekehrt gilt die
  Tischgrößen-Trennung aus Abschnitt 3).
- **Keine Cast-Winrate:** Winrate bedingt auf das Ausspielen (Cast) der
  Karte ist als P-Grundlage unzulässig (Selektionseffekt); zulässig ist
  nur die vorregistrierte Arm-Definition.
- Kappe ±4 nach Qualitätsgewichtung und Intervallgrenze.

### 4.4 E — Guides (±1)

- Voraussetzung: **≥ 2 unabhängige, mechanisch begründete Guides**.
  „Unabhängig“ heißt: keine gemeinsame Quelle, keine Übernahme
  voneinander; „mechanisch begründet“ heißt: Die Empfehlung ist mit
  einer nachvollziehbaren mechanischen Begründung versehen, nicht nur
  eine Listenplatzierung.
- Formel:

  ```
  E = clip(-1, +1, ((r+ − r−) / (r+ + r− + 2)) · q_E)
  ```

  mit r+ = Anzahl unabhängiger mechanisch begründeter Empfehlungen für,
  r− = Anzahl dagegen, q_E = eingefrorener Qualitätsfaktor.
- Weniger als 2 unabhängige Guides ⇒ E ausgelassen, Status unbekannt.
  Ein einzelner Guide erzeugt kein E, auch keinen Teilwert.
- Guides sind für Blindrater unsichtbar (Abschnitt 1.1); E wird erst nach
  Feststellung von H berechnet.

### 4.5 Statusmodell für Evidenz

Jeder Term (U/P/E) und jede Komponente trägt genau einen Status:

| Status | Bedeutung |
|--------|-----------|
| `vorhanden` | scorefähig berechnet |
| `fehlend` / `unbekannt` | keine Evidenz; Term ausgelassen, Wert `null` |
| `neutral` | Evidenz vorhanden und begründet neutral (Wert 0 ist hier ein Befund, kein Platzhalter) |
| `unzulässig` | Evidenz vorhanden, aber regelwidrig für diesen Zweck (z. B. Cast-Winrate, überlappende Poolung, falscher Scope) |
| `widersprüchlich` | Evidenz vorhanden, aber intern widersprüchlich; nicht scorefähig bis zur Klärung |
| `negativ` | Evidenz vorhanden und begründet negativ (bei U nur mit nachgewiesener Nichtauswahl) |

`fehlend`, `neutral`, `unzulässig`, `widersprüchlich` und `negativ` sind
fünf verschiedene Zustände und dürfen in Datensatz, Anzeige und
Auswertung nie zusammengelegt werden.

---

## 5. Was G nicht ist

- G ist kein Ersatz für H: H bleibt als eigenständiges Blindurteil
  bestehen und wird immer neben G ausgewiesen.
- G ist keine Slot-Priorität und keine Kauf-/Besitzempfehlung.
- G enthält keine Simulation, keinen Preis, keinen Besitzstatus.
- Ob G überhaupt neben den bestehenden Stärke-Index treten darf, ist die
  Owner-Entscheidung in Abschnitt 9 — dieser Entwurf setzt sie nicht voraus.

---

## 6. Pilotvertrag Phase B (vorregistriert)

Phase B läuft nur nach Owner-Freigabe (Option A oder B, Abschnitt 9).
Alle Festlegungen dieses Abschnitts werden **vor** der ersten Bewertung
eingefroren (Vorregistrierung). Änderungen danach sind Protokolländerungen
mit Begründung und invalidieren betroffene Vergleiche.

### 6.1 Stichproben

| Stichprobe | Umfang | Zweck / Regeln |
|------------|--------|----------------|
| Regelkontrollen | 24 | Prüfung der Regelfakten-Ebene: korrekte Oracle-/Regelgrundlage, 0 materielle Regel-Falschaussagen als Gate |
| Methodenpilot | 48 | Verfahrenstest der Rubrik (Ablauf, Blindheit, Rundung, Gegenurteil) vor der Kalibrierung |
| Kalibrierung | 120 | Kalibrierung von Rubrik/Ankern; einzige Stichprobe, an der vor dem Holdout noch protokollkonform nachjustiert werden darf |
| Holdout | 120 | **Unberührt** bis zur finalen Auswertung; keine Einsicht, keine Anpassung an Holdout-Ergebnissen |
| Paare | 60 Paare | Paarvergleiche (relative Ordnung) als zusätzliche Konsistenzprüfung |
| Retest | ≥ 12 je Commander | Wiederholungsbewertungen für die Retest-Gates |

### 6.2 Schichtung

- Alle Stichproben werden geschichtet gezogen; Schichtungsmerkmale
  (mindestens: Commander, Bracket, Strategie, Tischgröße, Rolle) werden
  vor der Ziehung fixiert und dokumentiert.
- Der Holdout wird mit derselben Schichtung gezogen wie die Kalibrierung
  und danach versiegelt; die Ziehung ist reproduzierbar (Seed/Verfahren
  dokumentiert, Abschnitt 7/8).
- Keine nachträgliche Ersetzung einzelner Karten in Kalibrierung oder
  Holdout wegen unerwünschter Ergebnisse; Ersetzungen nur nach
  vorregistrierter Regel (z. B. unzulässiger Scope) mit Dokumentation.

### 6.3 Rater

- **≥ 3 Rater** je Bewertungseinheit.
- **≥ 2 Modellfamilien** unter den Ratern (keine reine Ein-Familien-Bewertung).
- **Human-Holdout:** Ein menschlicher Rater-Satz, der nicht an
  Kalibrierung/Methodenpilot beteiligt war, bewertet den Holdout-Anteil
  nach demselben Protokoll; seine Urteile werden erst in der finalen
  Auswertung mit den übrigen verglichen.
- **Retest ≥ 24 h:** Wiederholungsbewertungen frühestens 24 Stunden nach
  der Erstbewertung, blind gegenüber dem eigenen Ersturteil.
- Alle Rater arbeiten unter den Blindheitsregeln (Abschnitt 1.1);
  Modellversionen und Prompts/Anweisungen werden versioniert gespeichert.

### 6.4 Gates (unverändert)

Die Gates gelten exakt wie hier festgelegt; sie werden nicht an
Pilot-Ergebnisse angepasst:

| Gate | Schwelle |
|------|----------|
| Interrater-Reliabilität | ICC(2,1) ≥ 0.80 |
| Median der Rater-Differenzen | ≤ 10 |
| Anteil Differenzen ≥ 15 | ≤ 20 % |
| Retest-Median (Differenz Erst-/Wiederholungsurteil) | ≤ 5 |
| Retest-Treffer | 10/12 innerhalb ±10 |
| Materielle Regel-Falschaussagen | 0 |

- „Differenz“ ist je Gate im Protokoll exakt zu definieren (Paarbildung,
  Skala H vs. K-Ebene) — vor der ersten Bewertung, nicht danach.
- Ein verfehltes Gate ist ein Befund gegen das Verfahren in dieser Form,
  kein Anlass zur Schwellenänderung. Konsequenzen (Rubrikrevision mit
  neuer Version und neuem Pilot vs. Abbruch) entscheidet der Owner auf
  Basis des Pilotberichts.

### 6.5 Auswertung: H gegen H+U+P+E nur im Holdout

- Der Vergleich **H vs. H+U+P+E** (also: verbessert die externe Anpassung
  die Bewertung?) erfolgt **ausschließlich im Holdout**. Kalibrierung und
  Methodenpilot liefern dafür keine Evidenz und dürfen nicht zur Auswahl
  der Evidenzgewichte herangezogen werden.
- **Gewichtsvarianten vorab fixiert:** Die Varianten **Balanced**,
  **Robustness** und **Synergy** werden vor Phase B mit ihren
  K-Gewichtungen eingefroren (Balanced = Gewichtung aus Abschnitt 2.1,
  sofern nicht anders registriert). Keine Variante wird nach Einsicht in
  Kalibrierungs- oder Holdout-Ergebnisse erzeugt, verworfen oder
  umgewichtet; berichtet werden alle registrierten Varianten.
- Ebenso vorab fixiert: V2-Kontrollmodelle (Abschnitt 2.2), q_U-Staffel,
  q_P, q_E, Rollenprioren p0, Profilgewichte (Abschnitt 3),
  Rundungsvertrag (Abschnitt 2.5).
- Der Holdout wird genau einmal für die finale Auswertung geöffnet.
  Jede weitere Öffnung ist als solche zu kennzeichnen und entwertet den
  Holdout-Status für Folgeentscheidungen.

---

## 7. Datenvertrag (Schema)

Jeder Bewertungsdatensatz enthält mindestens:

| Feld | Inhalt |
|------|--------|
| `commander_oracle_id` | Oracle-ID des Commanders |
| `card_oracle_id` | Oracle-ID der Karte |
| `facts_digest` | Digest der verwendeten Regelfakten (Ebene 1), reproduzierbar |
| `rubric_version` | Version von Rubrik inkl. Rundungsvertrag und Gewichtsvariante |
| `bracket` | Bracket des Kontexts |
| `strategy` | Strategie des Kontexts |
| `table_size` | Tischgröße (4–8); H je Tischgröße getrennt (H4..H8) |
| `role` | Vorab festgelegte Rolle der Karte im Kontext |
| `k1`, `k2`, `k3`, `k4` | K-Urteile je Rater; `null` = unbekannt |
| `holistic` | Holistisches Gegenurteil je Rater |
| `rater_id`, `model_family`, `rated_at` | Rater, Modellfamilie bzw. Human-Kennzeichnung, Zeitpunkt |
| `h` | Berechnetes H oder `null` |
| `evidence_snapshot` | Snapshot-Kennung jeder verwendeten externen Evidenz |
| `evidence_source` | Herkunft (Quelle) je U/P/E |
| `n`, `N` | Zähler/Nenner bzw. Armgrößen je Evidenzterm, inkl. N_eff bei U |
| `u`, `p`, `e` | Termwerte oder `null` (ausgelassen) |
| `u_status`, `p_status`, `e_status` | Status nach Abschnitt 4.5 |
| `uncertainty` | Unsicherheitsangabe je Term (Intervall bzw. q-Faktor), nie weggelassen |
| `g` | Gesamtscore oder `null` (bei fehlendem H immer `null`) |
| `profile_weights` | Verwendete Tischgrößen-Profilgewichte, falls ein Profil ausgewiesen wird |

Regeln:

- `null` und `0` sind verschiedene Werte und werden nie ineinander
  überführt — weder beim Schreiben noch beim Lesen noch in der Anzeige.
- Herkunft, Snapshot, n/N und Unsicherheit sind Pflichtfelder, sobald ein
  Term scorefähig ist; ein Term ohne diese Felder ist nicht scorefähig.
- Facts-Digest und Rubrikversion machen jede Bewertung reproduzierbar:
  Gleiche Fakten + gleiche Rubrikversion + gleiche Urteile ⇒ gleiches H/G
  (Negativtest N-12).
- Neue Karten ohne Evidenz erhalten H (falls bewertet) und
  Evidenzstatus `unbekannt` — keinen Malus für Neuheit (Negativtest N-03).

---

## 8. Synthetische Negativtest-Matrix

Alle Tests sind synthetisch (keine echten Kartendaten nötig) und müssen
vor Phase B grün sein. Jeder Test prüft, dass das System einen Fehler
**nicht** macht.

| ID | Testfall | Erwartung |
|----|----------|-----------|
| N-01 | Nennerfehler: Karte taucht in Usage-Quelle nicht auf, Auswahlmöglichkeit nicht nachgewiesen | U ausgelassen, Status `unbekannt`; kein negatives U |
| N-02 | Überlappende Kohorten/Quellen/Brackets werden zur Poolung angeboten | Poolung abgelehnt; U nur aus einer Quelle/einem Bracket/einem Snapshot oder nicht scorefähig |
| N-03 | Neue Karte ohne jede externe Evidenz | H berechenbar, U/P/E `unbekannt`, kein Neuheits-Malus, G als „Evidenz unbekannt“ gekennzeichnet |
| N-04 | Scope-Fehler: Evidenz aus falschem Bracket/Strategie/Tischgrößen-Scope | Term `unzulässig`, ausgelassen; kein stilles Umdeuten |
| N-05 | Dubletten: dieselbe Quelle/Evidenz doppelt eingereicht (inkl. Guide-Dublette) | Dublette erkannt; keine Doppelzählung, Unabhängigkeit bei E nicht vorgetäuscht |
| N-06 | Kappen/Clamping/Rundung: Werte an 0/100-Grenzen, K3-Extreme, Tie-Cases der Rundungsregel, U/P/E an ±3/±4/±1 | Exakt das eingefrorene Verhalten (Abschnitte 2.5, 4.1); keine Anzeige-Kappung statt Score-Kappung |
| N-07 | H fehlt, Usage 100 % | G = `null`; externe Evidenz ersetzt H nicht |
| N-08 | Preis, Besitz oder Simulation ändern sich | H und G unverändert (0 Scoregewicht) |
| N-09 | B5-Evidenz/Bewertung für B3-Kontext (und umgekehrt) | Kein Übertrag; B5 ≠ B3, Term `unzulässig` bzw. H `null` für den anderen Bracket |
| N-10 | P-Intervall schließt 0 ein | Kein P (ausgelassen), unabhängig vom Punktschätzer |
| N-11 | U, P, E gleichzeitig maximal positiv bzw. negativ | Gesamtanpassung exakt ±8 vor Clamping, nie mehr |
| N-12 | Reproduzierbarkeit: gleicher Facts-Digest, gleiche Rubrikversion, gleiche Urteile, gleicher Snapshot | Bit-/wertgleiches H und G bei Wiederholung; jede Abweichung ist ein Fehler |

Ergänzend als Positivkontrollen (müssen ebenfalls bestehen): scorefähiges
U/P/E unter allen Bedingungen wird angewendet; `neutral` (begründete 0)
bleibt von `unbekannt` unterscheidbar; fehlende Tischgröße ergibt
`null`, keine Interpolation.

---

## 9. Owner-Entscheidungsvorlage

### 9.1 Entscheidungslage

Bisher gilt ein **Verbot der Modellintegration in den Stärke-Index**:
Modellurteile und externe Evidenz fließen nicht in den bestehenden
Stärke-Index ein. CCER V3 schlägt demgegenüber einen **separaten,
evidenzadjustierten Gesamtscore G** vor, der neben H und neben dem Index
steht, ohne diesen zu verändern. Ob das zulässig ist, ist eine
Owner-Entscheidung; dieser Entwurf trifft sie nicht.

### 9.2 Optionen

**Option A — Separater G neben dem Index, Pilot Phase B**
H wird blind erhoben, G = clip(0,100, H+U+P+E) als eigener, klar
gekennzeichneter Wert neben dem unveränderten Stärke-Index geführt.
Phase B läuft als vorregistrierter Pilot (Abschnitt 6) mit unveränderten
Gates; der H-vs.-H+U+P+E-Vergleich erfolgt nur im Holdout.

- Folgen: Das Integrationsverbot für den Index bleibt bestehen; G ist ein
  zusätzliches, eigenes Artefakt mit eigener Provenienz. Der Pilot
  erzeugt die Evidenz, ob die externe Anpassung überhaupt trägt, bevor
  G irgendeine Verwendung findet. Aufwand: voller Pilot (24 + 48 + 120 +
  120 + 60 Paare + Retests), Rater- und Human-Holdout-Organisation.
  Risiko: G könnte trotz Kennzeichnung wie ein Index gelesen werden;
  dem wirken Namensgebung, Anzeige-Trennung und Statusfelder entgegen.

**Option B — Nur H-Blindurteil, keine externe Anpassung**
Es wird nur das Blindurteil H erhoben (inkl. Gegenurteil, Tischgrößen-
Trennung, Pilot-Gates für die Rubrik); U/P/E werden nicht zu einem G
verrechnet und allenfalls getrennt als Roh-Evidenz angezeigt.

- Folgen: Kein evidenzadjustierter Score, keine Berührung des
  Integrationsverbots. Die Rubrikqualität wird trotzdem geprüft
  (Gates, Retest, Human-Holdout). Offen bleibt, ob externe Evidenz die
  Bewertung verbessern würde — diese Frage wird nicht beantwortet.
  Geringerer Aufwand als A, aber die Evidenz-Terme bleiben ungenutzt
  bzw. reine Anzeige.

**Option C — Kein V3, V2C bleibt provisorisch**
CCER V3 wird nicht weiterverfolgt; V2C bleibt der provisorische Stand.

- Folgen: Kein Pilot, kein neuer Score, kein Aufwand. Die bekannten
  Grenzen des provisorischen Stands (keine Blindheitstrennung nach
  Abschnitt 1, keine vorregistrierte Gate-Prüfung, keine
  Holdout-Evidenz) bleiben bestehen und müssen bei jeder Verwendung von
  V2C als solche benannt werden.

### 9.3 Empfehlung

**Empfehlung: Option A**, mit Begründung:

1. Sie respektiert das bestehende Verbot: Der Stärke-Index wird nicht
   angefasst; G ist separat, gekennzeichnet und jederzeit abschaltbar,
   ohne dass H oder der Index Schaden nehmen.
2. Sie macht die zentrale Behauptung — externe Evidenz verbessert die
   Bewertung — überhaupt erst prüfbar, und zwar fair: blindes H,
   gekappte Terme (±8 max.), Vergleich nur im unberührten Holdout,
   Gates vorab fixiert. Schlägt der Pilot fehl, ist das ein sauberer
   Befund und G wird nicht verwendet.
3. Die Schutzregeln (unbekannt = `null`, fehlend ≠ 0, Negativ-U nur bei
   nachgewiesener Nichtauswahl, konservative P-Intervallgrenze,
   Simulation/Preis/Besitz mit 0 Gewicht) verhindern die bekannten
   Fehlermodi, statt sie nachträglich zu korrigieren.
4. Option B beantwortet die Evidenzfrage nicht und lässt U/P/E als
   unverbundene Anzeige stehen; Option C konserviert einen als
   provisorisch gekennzeichneten Stand ohne Prüfpfad.

**Die Entscheidung bleibt bei Hans.** Ohne ausdrückliche Freigabe wird
weder Phase B gestartet noch G berechnet oder angezeigt.

---

## 10. Vor Phase B einzufrieren (offene Festlegungen)

Diese Punkte sind in der Grundlage nicht numerisch festgelegt und werden
hier bewusst nicht erfunden; sie sind vor der ersten Bewertung zu
registrieren:

1. Rundungsvertrag im Detail: Ausgabegenauigkeit und gewählte
   Rundungsregel (Abschnitt 2.5).
2. Tischgrößen-Profilgewichte w4..w8 und etwaige Umgewichtungsregel
   (Abschnitt 3; Standard: keine).
3. q_U-Staffelzuordnung (welche Evidenzqualität → 1.0 / 0.75 / 0.5 /
   nicht scorefähig), q_P-Wert ≤ 0.5, q_E-Wert.
4. Rollenprioren p0 je Rolle/Kontext inkl. Herkunft.
5. Gewichtsvarianten Robustness und Synergy (K-Gewichte) neben Balanced.
6. Exakte Differenzdefinitionen je Gate (Abschnitt 6.4) und
   Schichtungsmerkmale/Ziehungsverfahren (Abschnitt 6.2).
7. Reihenfolge K-Urteil vs. holistisches Gegenurteil (Abschnitt 2.6).
8. Anzeige- und Namensgebung für G zur Abgrenzung vom Stärke-Index
   (nur bei Option A).
