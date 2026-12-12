# Variantenvergleich: Deck Fit Score vs. CCER V3 (Phase A, Lane 8)

**Status:** Nur lokale Datei, kein Push, keine Aktivierung, keine Ersetzung.
Beide Varianten werden gleichrangig abgeglichen. Entscheidung bleibt Hans.
Nur aggregierte Zahlen; keine personenbezogenen Daten.

**Grundlagen:** `methodenvertrag-entwurf.md`, `pilotvertrag-phase-b.md`,
`datenvertrag-entwurf.md`, `quellen-audit-phase-a.md`,
`negativtests/README.md` (alle lokal, Phase A) sowie die Deck-Fit-Angaben
(Hans, 20:00 Uhr) und stichprobenartige Repo-Prüfung per GitHub-MCP
read-only (`call-read-tool`, 2026-12-12 abends).

**Evidenzklassen:** *verifiziert* = in dieser Lane per MCP/Arithmetik
geprüft; *audit-belegt* = im Quellen-Audit nachgezählt/README-belegt;
*Angabe, nicht verifiziert* = übernommen, hier nicht prüfbar.

---

## 1. Vergleichstabelle aller Parameter

| # | Parameter | CCER V3 | Deck Fit Score | Bewertung (strenger/lockerer, Risiko) |
|---|---|---|---|---|
| 1 | Externe Gesamtkappe | ±8 (U ±3 + P ±4 + E ±1), vor Clamping (N-11) | ±4 gesamt, Δ = 1,5U + 2,0P + 0,5Q, \|Δ\| ≤ 4 | Deck Fit **strenger**. Herleitung 2·4 < Rauschgate 10: Externe Evidenz allein kann einen Blindabstand ≥ 10 nie umkehren. Bei V3 (±8) ist Umkehr eines 10er-Abstands durch zwei Karten mit entgegengesetzter Evidenz (16 Punkte Spannweite) möglich — Risiko: Evidenz überstimmt Blindurteil im Rauschbereich. Deck-Fit-Kappe ist die besser begründete Schranke. |
| 2 | Gewichtung der Familien | U 3 / P 4 / E 1 (Summe 8) | U 1,5 / P 2,0 / Q 0,5 (Summe 4) | Gleiche Rangfolge P > U > Guides, exakt halbiert. Kein inhaltlicher Konflikt, nur Skalierung an die Kappe. |
| 3 | U-Vorzeichen | Symmetrisch ±3; negativ nur bei nachgewiesener Nichtauswahl (N-01) | **Positive-only** (0 bis +1,5); seltene Nutzung gibt keinen Malus | Deck Fit **lockerer/asymmetrisch**: Δ kann in der angewandten Rechnung nie negativ werden (P ohne qualifizierende Daten, Q klein) — Bonus statt Korrektur. Risiko: systematische Aufwärtsverzerrung, Karten mit Evidenz steigen gegenüber Karten ohne. V3-Symmetrie ist methodisch sauberer, braucht aber den Nenner-/Nichtauswahl-Nachweis, der bei kategorie-gekappten EDHREC-Daten (fehlende Karte ≠ 0) oft nicht führbar ist. Echte Entweder-oder-Frage (s. §3). |
| 4 | U-Schätzung | Beta-Binomial-Shrinkage κ = 50 auf Rollenprior p0; Term ∝ clip((p̃−p0)/0,40) | Shrinkage 50 Pseudo-Decks auf Rollenreferenz; nur der unsicherheitsübersteigende Teil: U = min(1, max(0, L95(p̃−p_role))/0,20) | Deck Fit **strenger**: L95-Untergrenze statt Punktschätzer — Abweichung zählt nur, soweit sie das Unsicherheitsband übersteigt. Kombinierbar mit V3 (s. §3). |
| 5 | Mindest-n Nutzung | N_eff ≥ 30 | 100 effektiv | Deck Fit **strenger** (3,3×). Folge: TAM Archidekt B3 (N = 61, audit-nachgezählt) wäre unter Deck Fit nicht scorefähig, unter V3 schon. Weniger, aber belastbarere U-Terme; mehr `unbekannt`. |
| 6 | Mindest-n Spielresultate | 300/Arm **plus** ≥ 20 Piloten, ≥ 25 Decks, ≤ 15 % ein Pilot | 200/Arm, Pilotkonzentration ≤ 15 % und muss bekannt sein; keine Pilot-/Deck-Mindestzahl genannt | Gemischt: Deck Fit **lockerer** bei Armgröße (200 < 300) und ohne Pilot-/Deck-Floor, **strenger** bei „Konzentration muss bekannt sein" (unbekannt = blockiert statt still angenommen). Hybrid kann 300/Arm + Bekannt-Pflicht kombinieren. |
| 7 | P-Schätzung | Konservative 95 %-Intervallgrenze d*; CI enthält 0 ⇒ kein P; q_P ≤ 0,5 (beobachtend); Skala d*/0,05 | Intervall-d* mit Shrinkage 200, Skala /10 pp | Konzeptgleich (d*, kein Punktschätzer). Deck Fit ersetzt den pauschalen q_P-Deckel durch n-abhängige Shrinkage — feiner, aber ein Parameter mehr, der eingefroren/kalibriert gehört. |
| 8 | Cast-vs-Library | Cast-Winrate als P-Grundlage **unzulässig** (Status `unzulässig`) | Nur deskriptiv (`DESCRIPTIVE_ONLY`), 0 Punkte; P nur aus Matched-Winrate | **Deckungsgleich** in der Wirkung. Deck Fit benennt die Konsequenz für den vorhandenen Playgroup-Atlas explizit: Er trägt heute 0 Punkte, Matched-Winrate fehlt (Angabe; audit-konsistent: im Repo liegt keine kartenbezogene Partien-Inclusion als Datensatz vor). |
| 9 | Guides (E vs. Q) | E = clip(−1,+1, ((r+−r−)/(r++r−+2))·q_E); ≥ 2 unabhängige, mechanisch begründete Guides | Q = Σq/(n+2)·t; ≥ 2 unabhängige passende Quellen; Mentions und Loop-only-Empfehlungen zählen nicht | Formelgleich (Shrinkage +2), Deck Fit halb so groß gewichtet und mit expliziten Ausschlüssen (Mention/Loop-only) statt nur „mechanisch begründet". Kombinierbar. |
| 10 | Qualitäts-/Kontextfaktoren | q_U ∈ {1,0; 0,75; 0,5}, darunter nicht scorefähig; q_P ≤ 0,5; q_E eingefroren (Zuordnung vor Phase B offen) | Kontextfaktoren 1,0 (voller Fit) / 0,5 (Strategie unverifiziert) / 0,25 (Bracket fehlt / allgemeines Multiplayer) / 0 (falsches Bracket) plus Reliability-Faktor | Deck Fit **konkreter und strenger im Transfer**: Evidenz aus abweichendem Kontext wird abgewertet statt binär zugelassen/abgelehnt. V3 kennt nur Scope-Verbot (N-04/N-09) ohne Abstufung. Risiko Deck Fit: Faktoren 0,5/0,25 sind gesetzte Hypothesen, nicht kalibriert — müssen in den Freeze. |
| 11 | H-Formel | **Neue** Formel H = clip(0,100, 0,45K1+0,25K2+0,30K4+0,30K3), K3 −40…+40; V2-Gewichtungen nur als Kontrollmodelle; Blind-Neuerhebung mit ≥ 3 Ratern, ≥ 2 Modellfamilien, Human-Holdout | H-Formel **unverändert** (bestehendes H als Kontrollmodell), keine Neuerhebung; Δ wird auf das vorhandene H addiert, H/Δ/G getrennt ausgewiesen | **Echtes Entweder-oder** (s. §3). V3 kauft methodische Sauberkeit (Blindheit, Gates, Holdout) mit vollem Pilotaufwand; offene Auffälligkeit: Koeffizientensumme 1,30, Clip bei 100 (Negativtests-README) — Normalisierung ist eine inhaltliche Entscheidung. Deck Fit erbt alle Schwächen des bestehenden H (Einzelrater, Gates NOT PASSED laut PR-#2324-Text, s. §2) und kann sie per Konstruktion nicht heilen; dafür sofort rechenbar und vergleichbar zum Bestand. |
| 12 | Tischgrößen | H4–H8 getrennt erhoben, keine Interpolation/Übertragung; Profil nur mit eingefrorenen Gewichten | B3-Kohorte, 4–8P-Referenz; 4P-Evidenz wird per Kontextfaktor abgewertet, nie als gemessene 6–8P-Leistung dargestellt | V3 **strenger** (Trennung), Deck Fit **pragmatischer** (diskontierter Transfer). Risiko Deck Fit: 0,25-Diskont ist eine Annahme über Transferstärke ohne Messung. Risiko V3: 5× Erhebungsaufwand, viele `unbekannt`-Zellen. Entweder-oder in der Reinform, Hybrid möglich (getrennte H, diskontierte externe Evidenz). |
| 13 | Bracket-Scope | Jeder Wert kontextgebunden (Commander × Bracket × Tisch × Strategie × Snapshot); B5 ≠ B3 (N-09) | Primär B3-Kohorte, Kohorten nie gepoolt; falsches Bracket ⇒ Faktor 0 | **Deckungsgleich** im Pooling-Verbot; Deck Fit verengt zusätzlich auf eine Primärkohorte (B3), V3 lässt jeden Bracket als eigenen Kontext zu. |
| 14 | Doppelzählung | Fingerprints (record/source/evidence), Dubletten-Test N-05, keine Poolung überlappender Quellen (N-02) | Lineage-Vertrag: ein Signal je `evidence_family_id` und `lineage_id`; EDHREC/Archidekt/Moxfield-Inclusion/Synergy/Lift = eine Usage-Familie; alte/neue Snapshots ersetzen, addieren nie | Deck Fit **expliziter**: benennt die Familien-Äquivalenz über Quellen hinweg (Inclusion = Synergy = Lift), die V3 nur über Fingerprint-Gleichheit fängt — dieselbe Evidenz in anderer Beschriftung/Metrik würde V3 nicht sicher erkennen. Lineage-Vertrag ist in V3 übernehmbar (s. §3). |
| 15 | Fehlende Evidenz | Ausgelassen + Status `unbekannt`, nie 0; keine Renormierung implizit (Term fehlt in der Summe) | Fehlende Familiengewichte werden **nicht renormiert**; fehlendes Signal bleibt `null`, „Blind only" statt gemessener 0 | **Deckungsgleich**, Deck Fit formuliert die Nicht-Renormierung explizit als Regel — in V3 als Satz ergänzenswert. |
| 16 | Statusmodell | Sechs getrennte Zustände (vorhanden/fehlend/neutral/unzulässig/widersprüchlich/negativ), Datenvertrag mit Enums + Invarianten V-01…V-15 | Statuscodes je Signal (OK/BLIND_ONLY/DESCRIPTIVE_ONLY/INSUFFICIENT_N/…), H/Δ/G getrennt | V3 **vollständiger** (Datenvertrag, Privacy, Snapshot-CAS, Historie). Deck Fit hat das schlankere, aber ausreichende Statusvokabular für den Prototyp. Kein Konflikt: V3-Datenvertrag kann Deck-Fit-Signale aufnehmen (Lineage-Felder ergänzen). |
| 17 | Rundung | Vor Phase B einzufrieren; Pilotvertrag schlägt half-up vor (Anzeige), Gate-Vergleiche ungerundet; Tie-Cases in N-06 | Half-up aufs 5er-Raster festgelegt (`round5_half_up`); ties-to-even hätte 283 Abweichungen erzeugt (Angabe) | Deck Fit **entschieden**, V3 noch offen. Half-up ist in den V3-Freeze übernehmbar; die 283er-Zahl ist hier nicht verifiziert (s. §2). Achtung: 5er-Raster (Deck Fit/Datenvertrag-Entwurf) vs. Dezimalstellen-Anzeige (Pilotvertrag-Vorschlag) muss im Freeze eindeutig sein. |
| 18 | Simulation/Preis/Besitz | 0 Scoregewicht, räumlich getrennter `non_score`-Block (N-08) | Kein Eingabefeld, per Konstruktion ausgeschlossen (inkl. Salt/Views) | **Deckungsgleich.** |
| 19 | Slot-Priorität | Eigene Ebene, darf G nutzen, nie rückwirken | Slot Fit bleibt separate Entscheidungsebene, schreibt Score nie um | **Deckungsgleich.** |
| 20 | Validierung | Vorregistrierter Pilot: 24/48/120/120/60 Paare/Retest, Gates (ICC ≥ 0,80, Median-Diff ≤ 10, ≥15-Anteil ≤ 20 %, Retest, 0 Regelfehler), H vs. H+U+P+E **nur im Holdout**, Gewichtsvarianten Balanced/Robustness/Synergy vorab fixiert | Sensitivitätsgitter (Kappe 0/2/4/4,5, Shrinkage, Mindest-n, Kontextskala, Gewichte ±20 %, Leave-one-family-out); Kalibrierung ausdrücklich NOT_ESTABLISHED, Produktion BLOCKED | V3 **strenger**: echte Falsifikationschance über Holdout + Gates. Deck Fit zeigt nur Parameter-Sensitivität auf denselben Daten — kann zeigen, dass Δ klein bleibt, nicht, dass Δ richtig ist. Die ehrliche Kennzeichnung (provisorisch/blockiert) ist bei beiden gleich. |
| 21 | Reproduzierbarkeit | Facts-Digest, Rubrikversion, Snapshot-Bindung, N-12 bitgleich | Hash-/Atomar-Import-/Idempotenz-Tests (T05/T34/T37 laut PR-#2325-README) | Konzeptgleich; V3 vertraglich tiefer. |

**Kernunterschiede in einem Satz:** Deck Fit ist die konservativere
externe Schicht (Kappe ±4 statt ±8, Mindest-n 100 statt 30, L95 statt
Punktschätzer, Kontext-Diskontierung, Lineage-Vertrag) auf einem
unveränderten, ungeprüften H; CCER V3 ist das vollständigere
Verfahren (neues blindes H, Datenvertrag, Pilot mit Holdout-Gates),
dessen externe Schicht mit ±8 und Mindest-n 30 großzügiger ist, als
es das Rauschgate 10 nahelegt.

---

## 2. Zahlenprüfung (Stichproben)

### 2.1 Verifiziert (MCP read-only / Arithmetik, 2026-12-12)

| Angabe | Befund |
|---|---|
| PR #2324 offen, Head-Checkpoint `166cea15` | **Verifiziert:** PR #2324 offen (Draft), Head `166cea15d911…`, Branch `data/v2-provisional-corrected-4to8p-2026-12-12`, Basis `main` auf `b03b2c72…` (älter als Audit-Main `7e24e108…`). Titel „corrected provisional V2 ratings 4-8P (7978 cards, not calibrated)". PR-Text: 7.978/7.978 bewertet, TAM 1.649, Chulane 6.329, Gates NOT PASSED (Einzel-Modellfamilie, kein Human-Holdout, TAM-Pilot-ICC 0,751 < 0,80). |
| Deck Fit existiert als PR #2325 | **Verifiziert (Zusatzfund):** PR #2325 offen, „Model A bounded external-evidence delta (cap 4)"; README im PR bestätigt Δ = 1,5U+2,0P+0,5Q, \|Δ\| ≤ 4, Herleitung 2·4 < 10, Mindest-n 100/200, Kontextfaktoren, Lineage, Cast-vs-Library deskriptiv, Half-up. Head bewegte sich während der Prüfung (`cc18c332…` → `f0241e17…`); PR-Body-Zahlen (Δ≠0: TAM 262/Chulane 1.076) sind gegenüber der README im aktuellen Head (TAM 115/Chulane 1.028, Δmax 0,84/0,75, Δ nie negativ) **veraltet** — bei Zitaten README/Summary des Heads verwenden, nicht den Body. |
| 7.163 eindeutige Oracle-IDs, 815 Überschneidungen aus 1.649 + 6.329 | **Arithmetisch exakt:** 1.649 + 6.329 − 815 = 7.163; Summe 7.978 deckt sich mit PR-#2324-Text. Einschränkung: Im PR-#2325-Test (T02) werden 815/7.163 an **synthetisch konstruierten** IDs geprüft — das belegt die Zählfunktion, nicht die empirische Überschneidung der echten Daten. Empirisch hier nicht nachgezählt. |
| TAM-Guides 7 Quellen / 299 Einträge | **Audit-belegt mit Erklärung:** Quellen-Audit zählte 301 Zeilen nach; 299 ist der dokumentierte eingefrorene Stand (Korrekturen Shalai-Split + DeckCortex-Cut = +2). 299 = Freeze-Stand, 301 = nachgezählter Ist-Stand. Kein Widerspruch, aber Versionsstand muss bei Verwendung benannt werden. |

### 2.2 Differenzen erklärt / offen

| Angabe | Gegenwert | Erklärung |
|---|---|---|
| Chulane-Usage EDHREC B3 755 / B4 695 (Deck Fit) | Quellen-Audit (nachgezählt, Snapshot 2026-11-15): B3 Modal-Nenner **763**, B4 **697** | Differenz −8 (−1,0 %) bzw. −2 (−0,3 %). Der Audit-Wert ist der **Modal-Nenner der Signalzeilen** (zeilenweise Nenner variieren kartenbezogen, vgl. Tomik-Fall bei TAM). 755/695 ist damit plausibel eine **Deckzahl nach Bereinigung** (z. B. eindeutige/gültige Decks der Kohorte) oder ein anderer Snapshot — aus den hier gelesenen Quellen **nicht entscheidbar**. Bis zur Klärung gilt: Nenner für Inclusion = zeilenweiser Nenner der Signale (763/697-Stand), 755/695 als „Angabe, nicht verifiziert" führen und nicht mit Audit-Nennern mischen. |
| Chulane Archidekt B3 213 / B4 199 (Deck Fit) | Quellen-Audit (README-belegt, nicht dateiweise nachgezählt): Archidekt-Korpus B3 **269**, B4 **263** | Differenz −56/−64, deutlich größer. Plausibel Filterung auf gültige/eindeutige/vollständige Listen (analog TAM: 155 Einträge → 139 gültig), aber **nicht belegt**. Angabe, nicht verifiziert; für Mindest-n-Bewertung unerheblich (beide Stände > 100), für Inclusion-Nenner erheblich. |
| Playgroup-Atlas 1.655 Karten (OK 724 / PARTIAL 860 / NO_DATA 70) | Quellen-Audit (README-belegt): 1.655 Records = OK 724 / PARTIAL **861** / NO_DATA **69** / NOT_FOUND **1** | Deck-Fit-Aufschlüsselung summiert sich auf **1.654**, nicht 1.655; PARTIAL −1, NO_DATA +1 gegenüber Audit, NOT_FOUND fehlt. Entweder Umklassifizierung eines Records plus Wegfall des NOT_FOUND oder Übertragungsfehler. Gesamtzahl 1.655 stimmt; Aufschlüsselung als Angabe, nicht verifiziert. Inhaltlich unerheblich, solange Atlas deskriptiv bleibt (Matched-Winrate fehlt — audit-konsistent). |

### 2.3 Angabe, nicht verifiziert (hier nicht prüfbar)

- **PR #2324 CI rot (Quality/Security/Infrastructure):** Check-Runs per
  MCP nicht lesbar (403 „Resource not accessible by integration").
  Status/Head sind verifiziert (s. o.), CI-Farben **nicht**.
- **Half-up vs. ties-to-even = 283 Abweichungen:** Kein Datensatz hier
  nachgerechnet; nur die Half-up-Regel selbst ist im PR-#2325-Code
  verifiziert (`round5_half_up`, Test T03).
- **Wave-Parität 7.978 feldgleich, 503 Korrekturen:** 7.978 ist über
  PR-#2324-Text und Arithmetik gestützt; Feldgleichheit und die 503
  hier nicht nachgezählt.
- **Manifest 49/50, PROMPT.md abweichend:** Nicht geprüft.
- **Chulane 755/695 und Archidekt 213/199:** s. §2.2.
- **Atlas-Aufschlüsselung 724/860/70:** s. §2.2.

---

## 3. Synthese: kombinierbar vs. Entweder-oder

### 3.1 Kombinierbar (Hybrid-Bausteine, kein Widerspruch)

1. **Kappe ±4 + Gewichte 1,5/2,0/0,5** in den V3-Methodenvertrag
   übernehmen (ersetzt ±8 / 3-4-1). Begründung 2·4 < Rauschgate 10
   ist stärker als die V3-Setzung; N-11 auf ±4 anpassen.
2. **Lineage-Vertrag** (`evidence_family_id`/`lineage_id`, ein Signal
   je Familie, Snapshots ersetzen) als Ergänzung zu den
   V3-Fingerprints in Datenvertrag + Negativtests (N-02/N-05 schärfen:
   Inclusion/Synergy/Lift derselben Quelle = eine Familie).
3. **Half-up-Rundung** in den V3-Rundungsvertrag-Freeze (Pilotvertrag
   schlägt sie bereits vor); Rasterfrage (5er vs. Dezimalstellen)
   dabei eindeutig festlegen.
4. **Mindest-n Nutzung 100 effektiv** statt 30; **L95-Abweichung**
   statt Punktschätzer-Skala für U; **Kontextfaktoren 1,0/0,5/0,25/0**
   als q-Staffel-Konkretisierung (V3 lässt die Zuordnung offen —
   Deck Fit liefert die fehlende Tabelle, als einzufrierende Hypothese).
5. **Guide-Ausschlüsse** (Mention/Loop-only zählen nicht) und
   **Nicht-Renormierung** explizit in V3 aufnehmen.
6. **Cast-vs-Library deskriptiv** ist bereits deckungsgleich; die
   Deck-Fit-Formulierung (Atlas trägt 0 Punkte, Matched-Winrate ist
   die Haupt-Datenlücke) in V3 übernehmen.
7. **P-Mindestbedingungen kombinieren:** 300/Arm (V3) + Pilot­
   konzentration ≤ 15 % **und muss bekannt sein** (Deck Fit) +
   ≥ 20 Piloten / ≥ 25 Decks (V3). Shrinkage-200-Skala (Deck Fit)
   kann den pauschalen q_P ≤ 0,5 ersetzen — dann als eingefrorener
   Parameter in den Pilot, nicht als stiller Tausch.
8. **V3-Governance über Deck Fit legen:** Datenvertrag, Statusmodell,
   Pilotvertrag mit Gates/Holdout und H-vs.-H+Δ-Vergleich nur im
   Holdout gelten unverändert, egal welche Δ-Parameter gewählt werden.
   Deck-Fit-Sensitivitätsgitter als Ergänzung, nicht als Ersatz.

### 3.2 Echte Entweder-oder

1. **H neu (V3) vs. H unverändert als Kontrolle (Deck Fit).**
   Beides gleichzeitig geht nicht: Entweder Blind-Neuerhebung mit
   neuer Formel (inkl. Klärung Koeffizientensumme 1,30/Clip) und
   Pilot — oder Δ auf bestehendes H, das dessen Gate-Defizite
   (Einzelrater, ICC 0,751, kein Retest/Human-Holdout) erbt.
   Mittelweg nur zeitlich: Deck Fit jetzt als provisorische Schicht,
   V3-H später; dann ist Δ auf dem neuen H neu zu rechnen und der
   Holdout-Vergleich entscheidet.
2. **U symmetrisch (V3) vs. positive-only (Deck Fit).**
   Positive-only ist ein Bonus-System und verzerrt gegen Karten ohne
   Evidenz; symmetrisch braucht den Nichtauswahl-Nachweis, den
   kategorie-gekappte Quellen oft nicht liefern. Entscheidbar ist
   auch „symmetrisch, aber negativ nur mit nachgewiesenem Nenner"
   (= V3-Regel) — dann ist Deck Fits Positive-only der Sonderfall
   „Nachweis liegt nie vor". Das ist eine Owner-Festlegung, keine
   Rechenfrage.
3. **Tischgrößen-Trennung (V3) vs. diskontierter Transfer (Deck Fit).**
   Reinformen schließen sich aus. Hybrid: H je Tischgröße getrennt
   (V3), externe Evidenz mit Kontextfaktor diskontiert (Deck Fit) —
   das ist bereits Baustein 4/8, muss aber als bewusster Kompromiss
   registriert werden, weil der 0,25-Faktor ungemessen ist.
4. **Primärkohorte B3 (Deck Fit) vs. alle Brackets als Kontexte (V3).**
   Für TAM ist B5 datenseitig leer (EDHREC N = 10, Audit), für
   Chulane wäre B5 tragfähig (N = 232). B3-only ist die ehrliche
   Verengung für den Prototyp; V3-Kontextbindung erlaubt späteres
   Öffnen je Bracket, sobald Nenner tragen.

---

## 4. Entscheidungsvorlage an Hans

**Option V3 (CCER V3 wie entworfen):** Neues blindes H, Δ-Kappe ±8,
Mindest-n 30/300, voller Pilot mit Holdout.
Folgen: methodisch vollständig, aber externe Schicht großzügiger als
das Rauschgate; längster Weg bis zu irgendeinem verwendbaren Wert;
H-Formel-Auffälligkeit (Summe 1,30) muss vorher entschieden werden.

**Option Deck Fit (wie in PR #2325):** H unverändert, Δ-Kappe ±4,
Mindest-n 100/200, Kontextfaktoren, Lineage, sofort auf 7.978 Karten
gerechnet (Δmax < 0,85, Δ nie negativ, Kalibrierung NOT_ESTABLISHED).
Folgen: schnell, konservativ, ehrlich gekennzeichnet — aber Δ sitzt
auf einem H mit NOT-PASSED-Gates, ist als Bonus asymmetrisch und
ohne Holdout nicht falsifizierbar. Als provisorische Schicht tragbar,
als „V3" wäre es eine Umbenennung ohne Verfahrenswechsel.

**Option Hybrid (Empfehlung):** Deck-Fit-Δ-Schicht (Kappe ±4,
1,5/2,0/0,5, Mindest-n 100, L95-U, Kontextfaktoren, Lineage,
Half-up, Cast deskriptiv) **unter** V3-Governance (Datenvertrag,
Statusmodell, Pilotvertrag, Gates, H-vs.-H+Δ nur im Holdout);
P-Mindestbedingungen kombiniert (300/Arm + Konzentration bekannt);
zwei Owner-Festlegungen vor Freeze: (a) H neu erheben oder
bestehendes H als Kontrolle weiterführen, (b) U symmetrisch mit
Nichtauswahl-Nachweis oder positive-only.
Folgen: Die besser begründeten Parameter und die stärkere
Validierung kommen zusammen; kein Baustein muss verworfen werden,
außer der ±8-Kappe und Mindest-n 30. Aufwand = V3-Pilot, falls (a)
auf „neu" fällt; falls (a) auf „Kontrolle" fällt, bleibt alles
provisorisch und der Holdout prüft nur Δ, nicht H.

**Empfehlung: Hybrid**, mit (a) als getrennter Entscheidung: Deck Fit
darf als provisorische, klar gekennzeichnete Schicht weiterlaufen
(PR #2325), ersetzt aber weder den V3-Pilot noch heilt es H. Vor
jeder Verwendung der Chulane-Nenner 755/695 bzw. 213/199 ist deren
Herkunft gegen die Audit-Stände 763/697 bzw. 269/263 zu klären;
CI-Status von PR #2324, 283er-Rundungszahl, 503 Korrekturen und
Manifest 49/50 bleiben bis zur Prüfung „Angabe, nicht verifiziert".

**Die Entscheidung bleibt bei Hans.** Ohne ausdrückliche Freigabe wird
nichts aktiviert, gemergt oder ersetzt.
