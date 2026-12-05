# Chulane-Kartenverständnis — Unabhängiges Zweitgutachten (Schritte 2 bis 4)

- **Datum:** 2026-12-05
- **Rolle:** Unabhängiger Zweitgutachter (Fremd-Familie) und vorgesehener Pilot-Gate-Prüfer (Refs `#2108`)
- **Source Lock (Repo-Basis):** `main` @ `381e6cc766ac793d1575ad088ad8bbdc7070f24a`
- **Versiegelter Erstentwurf (Schritt 1, blind erstellt vor Bestandslektüre):** [`chulane_rubric_zweitgutachten_schritt1_spielverstaendnis_20261205.md`](chulane_rubric_zweitgutachten_schritt1_spielverstaendnis_20261205.md) — Commit `e37e46e7343484e3c4b6253d1eae2b6c9c073eb0`, SHA-256 `73deda21e9526e9cd631420de70f1d1ca9c2d383bc0b9a1956bea5123fec0022` (nachträglich unverändert).
- **Grenzen & Status:** Reines Gutachten, unabhängige Nachrechnung, Methodik-Gegenentwurf und Gate-Bereitschaft. Kein eigener Vollauf, keine Änderung am Studio-Datensatz, keine eigenen Rating-Dateien als Produktdatensatz, keine Nutzung von Beliebtheits-/Nutzungsdaten als Bewertungs-Input, keine Simulationsdaten. Alle Kennzahlen sind selbst aus den eingecheckten Rohdateien mit reiner Python-Standardbibliothek nachgerechnet (`DIRECTLY_VERIFIED` / `CODE_DERIVED`).
- **Namenskonvention (`AGENTS.md` §12):** Keine Modell-, Hersteller- oder Personennamen in Repo-Dateien. „Erstgutachter / Lead" bezeichnet den Besitzer des v4-Neuaufbaus; „Zweitgutachter" diese unabhängige Prüfung; „Rater A, B, C, X" folgen der neutralen Kennung aus Plan v4 und `#2108`.

---

## Executive Summary (Die vier Kernergebnisse für den Owner)

1. **Eigenes Spielverständnis (Schritt 1, blind versiegelt):** Kartenstärke im 4-Spieler-Chulane-Deck (Bracket 3) folgt drei Spielphasen (Früh-Ramp/Fixing → Chulane-Landung/Bounce-Motor/Schutz → redundante Motoren & 4P-Finisher) und fünf orthogonalen Dimensionen (Rollenwirkung 4P, Mana-/Tempo-Effizienz, **vorzeichenbehaftete Chulane-Synergie mit neutralem Nullpunkt**, Boden/Risiko, Peer-Überlegenheit). Eine schlichte lineare Addition von Rohstärke und Synergie bestraft zwangsläufig universelle Nicht-Kreatur-Staples (`Sol Ring`, `Swords to Plowshares`, `Counterspell`) und Länder (`Command Tower`) — eine Vorhersage aus unserem blinden Erstentwurf, die sich in den Bestands- und v4-Pilot-A-Daten empirisch drastisch bestätigt hat.
2. **Verdikte zu den fünf Behauptungen (Schritt 2, selbst nachgerechnet):**
   - **Behauptung 1 (F1↔R2 & Drift):** **Bestätigt** (`mean|ΔH| = 9,16`, `28,85 %` = 266/922 mit `|Δ| ≥ 15`, Versatz `−4,73`, Drift `5,10`); Drift-Test **anders zu deuten** (misst Wiederholung unter identischen Bedingungen; auf denselben 49 Karten liegt F1↔R2 bei `9,49` und `30,6 %` ≥ 15; Fremdfamilien-Rater G1 liegt viel näher an R2 als an F1 → F1 ist der Ausreißer-Lauf).
   - **Behauptung 2 (Skalenmitte & Länder/Spells):** **Teilweise bestätigt / anders zu deuten** — Länder (`9,2 %`) vs. Spells (`30,3 %`) bestätigt, aber der Spells-Effekt konzentriert sich auf **Kreaturen** (`36,2 %`, Versatz `−7,53`) gegenüber Nicht-Kreatur-Spells (`23,0 %`, Versatz `−2,49`). Die Spanne `36–44 %` für `H 30–65` hängt stark von der Binnung ab (`35,1 %` nach `H_pooled`, `41,5 %` nach `H_F1` durch Regression zur Mitte; Spitzenband `[30, 45)` = `39,9 %`, während `[10, 30)` mit `32,6 %` kaum schärfer ist; unten verzerrt der Skalenboden mit `20,5 %` ≤ 10).
   - **Behauptung 3 (Audit-Verzerrungen & Guide v2.2):** **Differenziert** — die 26 `H zu hoch`-Fälle stecken ganz überwiegend in **F1** (26/26 über Prüfer-Obergrenze, R2 nur 3/26), **außer** bei „zweite Karte"-Zählern (n=6), die auch in R2 hoch bleiben (Median 60). Die behauptete „Überkorrektur von v2.2 (17 % vs. 6 %)" ist **statistisch widerlegt** (falscher Vergleichswert: R2↔F1 hat auf exakt denselben 35 Kontrollen `40,0 %` = 14/35; 5 der 6 Sprünge decken sich auf 0–5 Punkte mit R2), jedoch belegt unsere Einzelkartenprüfung **1 echten qualitativen Kollateralschaden** (`Brazen Borrower` 65/60 → 45 durch B3-Bounce-Deckel). „Nicht angewendet" bestätigt.
   - **Behauptung 4 (`R² = 0,905`):** **Zahl bestätigt** (`R² = 0,9049` in F1, 5-fach-CV `0,9028`, `0,9167` in R2; D faktisch Gewicht 0), **aber die v4-Folgerung („H durch lineare Einheitsformel ersetzen") ist widerlegt:** Der unerklärte Rest korreliert stark über Läufe und Modellfamilien (`r = 0,536` F1–R2; `r = 0,601–0,789` zu G1) und bildet echte nicht-lineare Commander-Struktur ab (Länder +14 bis +22, universelle Staples +15 bis +18, symmetrische Fallen/leere Körper −13 bis −24).
   - **Behauptung 5 (Anker-MAE 10,35, Lauf 2 ungeprüft, 7er-Chargen):** **Anker-MAE `10,35` (T1/T2) und 3-Anker-Anteil (`60,9 %`) bestätigt; Unabhängigkeit R2 „ungeprüft" bestätigt; Reihenfolge-Effekte in den 7er-Chargen von F1 empirisch widerlegt** (Lag-1 `r = −0,018`, `F = 1,106`, kein Positions-Trend). Echte Chargen-Schäden sind stattdessen das **Anker-Leck in F1** (36/46 Anker sichtbar) und der **Ermüdungsdrift in den 88–89er Chargen von R2** (`ρ(pos, R2−F1) = −0,348` in Charge 6; gesamt `ρ(pos, |d|) = +0,113`).
3. **Schwerwiegender Dissens zu Bewertung v4 (Schritt 2 & 3):**
   - **Dissens 1 (Formelkompression & Konstruktbruch):** Die v4-Formel `H_v4 = 0,3E + 0,3F + 0,2R + 0,1T + 0,1K − 0,2N` staucht die Skalen-SD um **22–27 %** (in Pilot A maximal `H_v4 = 70,0`, über alle 922 Karten `max = 74,0/75,5`, **0 Karten ≥ 80**!), verhängt eine mathematische Obergrenze von **65** für reine Fixing-Länder (`Command Tower` = **62,0** vs. `H_frei = 95,0`, unter `Simic Growth Chamber` 63,0 und `Lonis` 62,5!), drückt `Sol Ring` auf **70,0** (−25,0) und `Oracle of Mul Daya` auf **52,5** (−17,5), bläht `Savannah Lions` auf **32,5–36,5** auf und erzeugt über Skalenstauchung eine **Schein-Verbesserung beim 15-Punkte-Sprung-Gate `S2a`**.
   - **Dissens 2 (Rater C im Panel):** In Pilot A bestanden **A und B** zusammen jede Reliabilitätsprüfung (`ICC = 0,952`, `Spearman = 0,947`, **0/99** Sprünge ≥ 15, Anker-MAE 4,35/4,57), während **allein die kleine Stufe C** (die bereits im v2-Pilot ausschied!) das gesamte Pilot-Gate riss (`Anker-MAE 9,35`, 46 % Klumpung auf 25/50/75, Lesefehler, alle 14/14 Sprünge ≥ 15 in P-A). Das Nachpatchen des Leitfadens (`GUIDE_v4_r1.md`) für C führt zu Overfitting, leakt über `P4` den verdeckten Ankerwert `Sol Ring T = 25` und lässt `FM2` in Runde 1 mit `n = 0` ungeprüft.
   - **Dissens 3 (Anker-Entscheidung E1):** Die pauschale Übernahme der v2-Abweichungen für `Command Tower` und `Counterspell` (37,5 in v2.1, `F = 25` in `anchors_v4.md`) verfestigt einen Synergie-Tunnelblick-Fehler statt einer besseren Chulane-Sicht.
4. **Gate-Bereitschaft (Schritt 4):** Einsatzbereit als Fremdfamilien-Rater (`X`) für Pilot-Prüfung (sowohl protokollkonform im v4-Schema für `X1` als auch als getrennte K1–K5-Gegenprobe), als harter Pilot-/Vollauf-Gate-Prüfer mit Blocker-Pflicht auf `#2108` sowie als blinder Schieds-Rater bei Streitkarten (`≥ 15`).

---

## 1. Kurzfassung des versiegelten Spielverständnisses (Schritt 1)

Der vollständige, vor jeder Bestandslektüre versiegelte Erstentwurf liegt unverändert unter [`chulane_rubric_zweitgutachten_schritt1_spielverstaendnis_20261205.md`](chulane_rubric_zweitgutachten_schritt1_spielverstaendnis_20261205.md) (SHA-256 `73deda21e9526e9cd631420de70f1d1ca9c2d383bc0b9a1956bea5123fec0022`). Kernthesen:

- **Pool-Fakten (`01_CARD_IDENTITY.csv`, `05_INVENTORY_CURRENT.csv`):** 927 `commander_legal`-WUG-Karten (inkl. 5 farbloser Karten mit leerer Farbidentitäts-Spalte). *(Faktenkorrektur gegenüber der blinden Schritt-1-Schätzung, ohne den versiegelten Erstentwurf zu verändern: Der tatsächliche Abgleich gegen `fullrun_ratings.jsonl` zeigt, dass die 5 ausgeschlossenen Karten aus den 927 genau `Chulane, Teller of Tales`, `Forest`, `Island`, `Plains` und `Wastes` sind → 922 bewertete Pool-Karten; `Reclamation Sage` ist im 922er-Pool enthalten.)* Stark rechtsschiefer Bestand (479 Kreaturen, davon 48 reine Vanilla-/Keyword-Körper; daneben tote Bant-Karten wie `Rocky Tar Pit` und aktive Anti-Synergien wie `Rule of Law`, bis hin zu Top-Staples und Chulane-Motoren). Aktuelle Basisliste (`chulane_current.txt`): 36 Länder, 42 Kreaturen (inkl. Chulane), 22 Nicht-Kreaturen, Nichtland-MV 3,02, mit starkem Clue-/Token-/Landfall-Subpaket (dessen Paket-Steuer aber nicht blind für jedes Chulane-Deck vorausgesetzt werden darf).
- **Regeln & Drei-Phasen-Spielplan (4P, Bracket 3):** Chulanes `{2}{G}{W}{U}`-Cast-Trigger verrechnet *vor* dem Kreaturenzauber (auch bei Counter), umgeht das Land-Drop-Limit und bringt Länder ungetappt ins Spiel; zugleich macht MV 5 mit 3 Farbpips und Commander-Steuer (+2) das Deck removal-anfällig. Daraus folgen drei Phasen: **(1) Beschleunigung & 3-Farben-Stabilität (Züge 1–3)**, **(2) Chulane-Landung, Schutz & Self-Bounce-/Landfall-Zündung (Züge 4–6)**, **(3) redundante Motoren ohne Chulane-Zwang & skalierbare 4P-Finisher gegen 120 Lebenspunkte (Züge 6+)**.
- **Abgeleitetes 5-Kriterien-Modell (K1–K5) & Skalen-Logik:**
  - `K1` Rollen- & Spielplan-Wirkung im 4P-Chulane-Deck (0–10), `K2` Mana- & Tempo-Effizienz (0–10), `K3` **vorzeichenbehaftete Chulane-Synergie (`−4` bis `+4`, Neutralpunkt `0`)**, `K4` Boden, Verlässlichkeit & Deckkosten (0–10), `K5` Peer-Überlegenheit & Slot-Knappheit (0–10).
  - **Zentrale Vorhersage aus Erstprinzipien:** Synergie und Rohstärke wirken komplementär (Neutralpunkt 0), nicht strafend gegen Nicht-Kreaturen oder Länder; bloßer Kreaturentyp ohne Funktion gibt `K3 = 0`; eine unkomprimierte 0–100-Skala in 6 konkreten Deckbau-Entscheidungsbändern (S 90–100, A 75–89, B 60–74, C 45–59, D 25–44, F 0–24) erfordert getrennte Auslegung für Länder vs. Spells sowie nicht-lineare Veto-Regeln gegen Anti-Synergien und funktionslose Körper.

---

## 2. Kritische Prüfung des Bestands (v1, v2, v3, v4) und Nachrechnung der fünf Behauptungen

### 2.1 Vergleich: Versiegelter Erstentwurf gegen Bestand (v1–v2) und Neuaufbau (v4)

#### Wo Übereinstimmung besteht (gut gelöst im Bestand / in v4)
1. **Fixierter Referenzkontext (4 Spieler, Bracket 3) und strikte Blindheit:** Nutzung/Beliebtheit, Preise und Simulationen sind als Bewertungs-Input ausgeschlossen; Nutzung dient ausschließlich als eingefrorener Holdout nach dem Lauf.
2. **Wörtliche Regelbelege (`rule_claims`):** Das Zitat-Verfahren funktioniert nachweislich gut (100/100 richtig in Audit D; 38/40 in Pilot-Handprüfung; 0/50 offensichtlich falsch in Welle 2 bzw. 0/100 in der gemischten F1+Welle-2-Prüfung).
3. **Nachteil/Risiko darf nur abziehen (`N` statt `D`):** Die Ablösung des invertierten v2-Kriteriums `D` („100 = kein Risiko", was wirkungslose Karten künstlich anhob und in der Regression faktisch Gewicht `0,018` bekam) durch ein rein abziehendes Kosten-/Risikokriterium `N` ist ein echter Fortschritt von v3/v4 (siehe unsere explizite Übernahme/Verfeinerung zu Schritt 1 in §3.1).
4. **Funktionale Skalenbeschreibung ohne Beliebtheitssprache:** Streichung der v1/v2-Bandtexte („played in most strong lists") und Benennung konkreter Fehlermodi (FM1 funktionslose Körper, FM2 Einmal-Bounce, FM3 „zweite Karte"-Zähler, FM5 toter Text).
5. **Kompakte Chargen + Freeze-Disziplin + Unsicherheits-Ausweis:** Kompakte Chargen (15–20 Karten statt 88–100), Leave-One-Anchor-Out, vorab committete Skripte/Manifeste/Hashes vor Öffnen der Ausgaben, und Ausweis von Spannweite/Marke (`scharf`/`mittel`/`unscharf`) je Karte.
6. **Pflicht zur Fremdfamilien-Prüfung (`X`) vor Übernahme:** Richtig als hartes Vollauf-Gate verankert.

#### Wo wir klar widersprechen (belegte Dissenspunkte gegenüber Bestand und v4)

##### Dissens 1 (Schwerwiegend): Die lineare Einheitsformel `H_v4` bricht Konstruktvalidität und erzeugt Schein-Reliabilität durch Skalenkompression
In Plan v4 (E2, §1) wird als allein veröffentlichungsfähiges Hauptmaß `H_v4 = clip(0,3·E + 0,3·F + 0,2·R + 0,1·T + 0,1·K − 0,2·N)` festgelegt. Unsere eigene Nachrechnung über alle 922 Karten (`F1`/`R2`, mit `N = 100 − D`) **und** über die echten Pilot-A-Rohausgaben (`pilot_a_run/raterdir/v4_output_*.jsonl`, n = 99 gemeinsame Karten inkl. 10 verdeckter Anker) belegt drei gravierende Konstruktionsfehler:

1. **Systematische Zerstörung des oberen Skalenviertels `[76, 100]` (Widerspruch zum eigenen Guide v4):**
   Um `H_v4 ≥ 90` zu erreichen, müsste eine Karte gleichzeitig `E ≈ 100, F ≈ 100, R ≈ 100, T ≈ 100, K ≈ 100, N ≈ 0` aufweisen — eine Karte, die im gesamten Pool nicht existiert (selbst `anchors_v4.md` hält fest: „no pool card reaches 100 on T"; Länder haben per Regel `T = 0, K = 0`; Nicht-Kreatur-Staples haben `F = 50, K = 25`; Kreaturen tragen `N ≥ 25`).

   | Datensatz / Rater | `H_frei` Mittel / SD / Max | `H_v4` (Formel) Mittel / SD / Max | SD-Verhältnis (`H_v4 / H_frei`) | Karten `H_v4 ≥ 75` / `≥ 80` |
   |---|---:|---:|---:|---:|
   | F1 Vollauf (n = 922) | 30,72 / 18,79 / 90,0 | 33,50 / 15,28 / **74,0** | **0,814** (−18,6 %) | **0** / **0** |
   | R2 Vollauf (n = 922) | 25,99 / 20,32 / 85,0 | 33,88 / 16,62 / **75,5** | **0,818** (−18,2 %) | **2** / **0** |
   | Pilot A — Rater A (n = 99) | 36,52 / 20,68 / 95,0 | 35,42 / 16,22 / **71,0** | **0,784** (−21,6 %) | **0** / **0** |
   | Pilot A — Rater B (n = 99) | 37,83 / 21,28 / 95,0 | 35,02 / 15,51 / **70,0** | **0,729** (−27,1 %) | **0** / **0** |
   | Pilot A — Rater C (n = 99) | 41,77 / 16,89 / 90,0 | 36,92 / 13,17 / **69,0** | **0,780** (−22,0 %) | **0** / **0** |

2. **Massive inhaltliche Verzerrungen an Spitzenkarten, Ländern und schwachen Karten (aus echten Pilot-A- und 922er-Rohdaten):**

   | Karte | Pilot A `H_frei` (Median) | Pilot A `H_v4` (Median) | Differenz `H_v4 − H_frei` | Kriterien-Median in Pilot A (E/F/T/R/K/N) | Inhaltliche Diagnose |
   |---|---:|---:|---:|---|---|
   | `Command Tower` | **95,0** | **62,0** | **−33,0** | 90 / 50 / 0 / 100 / 0 / 0 | Harter Länder-Deckel (max. 65 bei `T=K=0`); rangiert **unter** `Simic Growth Chamber` (63,0) und `Lonis` (62,5)! |
   | `Sol Ring` | **95,0** | **70,0** | **−25,0** | 100 / 55 / 25 / 95 / 30 / 5 | Stärkste Fast-Mana-Karte im Format erreicht nur 70,0 (F=55, K=30). |
   | `Oracle of Mul Daya` | **70,0** | **52,5** | **−17,5** | 55 / 80 / 10 / 60 / 60 / 35 | Chulane-Kernmotor fällt unter `Arcane Signet` (57,0) und `Ethereal Investigator` (57,0)! |
   | `Whitemane Lion` | **80,0** | **65,0** | **−15,0** | 65 / 90 / 0 / 75 / 85 / 25 | `T=0` und `N=25` stauchen einen zentralen Flash-Self-Bounce-Motor. |
   | `Swords to Plowshares` | **80,0** | **68,5** | **−11,5** | 100 / 50 / 50 / 95 / 25 / 15 | `F=50, K=25` deckelt den Goldstandard im Removal-Slot. |
   | `Savannah Lions` (922er F1/R2) | 15 / 20 | **32,5 / 36,5** | **+17,5 / +16,5** | — (F1/R2) | 1-Mana-Vanilla-2/1 klettert in der Formel auf fast 37 — nur 7,5 Punkte unter `Counterspell` (F1 `H_v4 = 44,0`)! |
   | `Dictate of Kruphix` (922er F1/R2) | 30 / 20 | **41,0 / 37,5** | **+11,0 / +17,5** | — (F1/R2) | Symmetrische 3-Gegner-Draw-Falle übertrifft in F1 sogar `Veil of Summer` (`H_v4 = 33,5`). |

3. **Schein-Reliabilität beim Gate `S2a (|Δ| ≥ 15 ≤ 5 %)`:** Da `H_v4` die Streuung (SD) gegenüber `H_frei` um ~24 % staucht, entspricht eine feste 15-Punkte-Schwelle auf `H_v4` faktisch einem **19,5- bis 20,6-Punkte-Sprung** auf einer unkomprimierten 0–100-Skala! Rechnet man in Pilot A (n = 99) die Sprungrate auf äquivalente SD-Einheiten (`15 × SD(H_v4)/SD(H_frei) ≈ 11,4` Punkte) um, schnellt `A–C` von `8/99 (8,1 %)` auf **`18/99 (18,2 %)`** und `B–C` von `8/99 (8,1 %)` auf **`15/99 (15,2 %)`** hoch (`A–B`: `0/99` → `2/99`). Eine Formel darf ein absolutes Punktesprung-Gate nicht durch Stauchung der Skalenbreite bestehen.

##### Dissens 2 (Schwerwiegend): Rater C (kleine Modellstufe) gehört nicht ins Hauptpanel — und Nachtrag 2 überpasst den Leitfaden an C
Unsere Nachrechnung der Pilot-A-Rohausgaben (n = 99 gemeinsame Karten) zeigt eine extreme Zweiteilung des Panels:

| Raterpaar (Pilot A, n = 99) | `H_v4` ICC(2,1) | `H_v4` Spearman | `H_v4` `mean\|Δ\|` | `H_v4` `\|Δ\| ≥ 15` | `H_frei` `\|Δ\| ≥ 15` |
|---|---:|---:|---:|---:|---:|
| **A–B (groß vs. mittel)** | **0,9523** | **0,9474** | **3,67** | **0 / 99 (0,0 %)** | 10 / 99 (10,1 %) |
| **A–C (groß vs. klein)** | **0,8304** | **0,8210** | **6,88** | **8 / 99 (8,1 %)** | 38 / 99 (38,4 %) |
| **B–C (mittel vs. klein)** | **0,8486** | **0,8359** | **6,12** | **8 / 99 (8,1 %)** | 32 / 99 (32,3 %) |

- Bereits im v2-Pilot (`PILOT_REPORT.md` §3) war die kleine Stufe wegen systematischer Abweichung (+7,5 Punkte) und Beliebtheitssprache (4 %) **ausgeschieden**.
- In v4 Pilot A erfüllt **A–B** jede Reliabilitäts- und Anker-Messlatte (Anker-MAE A `4,35`, B `4,57`), während **allein C** (Anker-MAE `9,35`, 46 % Klumpung auf 25/50/75, elementare Textlesefehler wie `Kinsbaile Aspirant` als 1-Mana-Karte, `Aether Gale` als symmetrisch, `Canopy Vista` `E = 40`) S1, S2a und S2b zum Scheitern bringt — **ohne** dass C irgendeine Modellfamilien-Unabhängigkeit beiträgt (A, B, C gehören derselben Familie an).
- Statt C aus dem Kernpanel zu entfernen (und den dritten Platz mit einer starken Fremdfamilie `X` zu besetzen), ergänzt **Nachtrag 2** (`GUIDE_v4_r1.md`) den Leitfaden um sechs sehr spezifische Mikro-Regeln (`Regel 10`, `P1`–`P5`, `FM11`), die aus einzelnen Pilot-A-Fehlern von C abgeleitet sind. Neben dem **Overfitting-Risiko** erzeugt das zwei dokumentierte Nebenwirkungen: (1) **`P4` leakt den verdeckten Ankerwert `Sol Ring T = 25`** (in Nachtrag 2 §8 selbst eingeräumt), und (2) durch den Kartenverbrauch in Pilot A hat **FM2 in Runde 1 genau `0` Karten** (nicht prüfbar!).
- **Zu S3 (Kartenart-Versatz A–B in Pilot A):** Auch zwischen A und B entstand in Pilot A ein signifikanter differentieller Versatz (`B − A` über die 84 gemeinsamen Spells: Kreaturen `n = 49` `+0,79` vs. Nicht-Kreatur-Spells `n = 35` `−2,39`; Differenz `+3,18` bzw. `−3,7` Punkte / `−0,27 SD` auf den 89 Nicht-Ankern laut S3). Unsere Kriterien-Zerlegung zeigt die exakte Ursache: **`E` schwingt zwischen A und B gegensätzlich (`+3,88` bei Kreaturen vs. `−3,57` bei Nicht-Kreatur-Spells = `7,45` Punkte Schere!)**, weil `E` bei Kreaturen über die Körperlinie (P/T vs. MV-Peers) läuft, bei Nicht-Kreaturen aber rein funktional — und `P2` in `GUIDE_v4_r1.md` zementiert diese Körperlinien-Aufwertung für funktionslose Kreaturen (`E` bis `60` für reine Vanilla-Größe!), obwohl das dem Spielplan widerspricht!

##### Dissens 3: Anker-Entscheidung E1 (`Command Tower`, `Counterspell`, `Cultivate`)
v4 Entscheidung E1 akzeptiert pauschal alle drei Anker-Abweichungen aus v2 als „gewollte Chulane-Sicht" und behält `Counterspell` als `F = 25`-Anker in `anchors_v4.md`. Unser blinder Schritt 1 widerspricht dieser Gleichbehandlung:
- **`Cultivate` (~54 blind vs. v1 44 / v2 57,5):** Abweichung nachvollziehbar — der v1-Wert 44 war nur ein Umrechnungsartefakt aus `5/10`, und das zweite Land auf die Hand synergiert tatsächlich mit Chulanes Trigger (wenn auch MV 3 Sorcery schwächer ist als MV 1–2 Ramp).
- **`Command Tower` (~95 blind vs. v1 100 / v2 75–80 / v4 62!):** Die Abwertung ist **keine** klügere Chulane-Sicht, sondern ein reiner Artefakt-Schaden aus „Länder sind keine Motoren (`T=0, K=0`)". In einem dreifarbigen `{2}{G}{W}{U}`-Deck ist das einzige unbedingte, ungetappte 3-Farben-Land ohne jeden Nachteil ein klares S-Band-Staple (95–100).
- **`Counterspell` (~84 blind vs. v1 67 / v2 37,5 / v4 ~45):** Die Abwertung auf **37,5** (20 Punkte *unter* `Cultivate`!) ist ein schwerer **Synergie-Tunnelblick-Fehler** von `GUIDE_v2.md` (`F = 25` plus doppelte `{U}{U}`-Abstrafung). Chulane kostet 5 Mana und ist ein Primärziel für Removal und Board-Wipes; ein bedingungsloser 2-Mana-Hardcounter schützt den eigenen Motor **und** stoppt gegnerische Wincons im 4P-Tisch. In `anchors_v4.md` zwingt der feste Eintrag `Counterspell: F = 25` auch v4-Rater wieder in genau diese Schieflage!

##### Dissens 4: Kriterien-Redundanz und schwache Achse `T`
In Pilot A ist **`T` (Table Impact)** selbst zwischen den beiden starken Ratern A und B das mit Abstand schwächste Kriterium (`Spearman A–B = 0,75` auf den 89 Nicht-Ankern, vs. `F = 0,94`, `N = 0,93`, `R = 0,92`, `K = 0,92`; über alle 99 gemeinsamen Karten `0,79`), und in F1↔R2 war `T` ebenfalls das unreliabelste Kriterium (`ICC = 0,812`, `26,1 %` Sprünge ≥ 15). Grund: Die Trennung zwischen `T = 0` („irrelevant") und `T = 25` („affects only you in a small way") ist willkürlich (deshalb der Not-Patch `P4` in Nachtrag 2!), und für Länder ist `T` dauerhaft tot (`0`). Die 4-Spieler-Skalierung gehört direkt in das primäre Wirkungskriterium (`K1` unseres Modells), statt als brüchige eigene 0–100-Achse zu verzerren.

##### Dissens 5 (Daten-/Faktenkorrektur zu Phase 1 Bestand)
`docs/analysis-reports/rating_v4_phase1_bestand_20261204.md` (§1, Zeilen 28 und 43) behauptet, die Rohausgaben von R2 Welle 2 seien nicht im Repo eingecheckt und müssten über `2·pooled − F1` rekonstruiert werden. **Faktencheck (`DIRECTLY_VERIFIED`):** Alle acht Rohdateien `rr2_output_1.jsonl` bis `rr2_output_8.jsonl` (622 Welle-2-Karten plus 50 Retest-Karten = 672 Zeilen) **liegen vollständig** unter `data/research/chulane_rubric_v2_20261118/second_run_full_20261122/rater/` im Repo; der maximale Abgleichfehler gegen `pooled.jsonl` beträgt `0,0`. Die direkte Verfügbarkeit ermöglichte uns zudem die untenstehende Positions- und Ermüdungsprüfung je Charge.

---

### 2.2 Eigene Nachrechnung und Verdikte zu den fünf Behauptungen

Alle folgenden Kennzahlen wurden unabhängig direkt aus den Rohdateien (`fullrun_ratings.jsonl`, `second_run_20261122/rr_output_1..3.jsonl`, `second_run_full_20261122/rater/rr2_output_1..8.jsonl`, `pooled.jsonl`, `fulldrift_ratings.jsonl`, `pilot_ratings.jsonl`, `audit/audit_A_flagged.jsonl`, `audit/guide_v22_test_ratings.jsonl`, `audit/independent_rater_ratings.jsonl`, `anchors.json`, `data/facts.jsonl`) berechnet. Konfidenzintervalle für Anteile: 95-%-Wilson.

#### Behauptung 1: Lauf-Vergleich F1↔R2 (922 Karten) und Drift-Test (n = 49)
> *Behauptung:* „Lauf-Vergleich F1↔R2 (alle 922 Karten): mittlere |ΔH| 9,2; 29 % ≥ 15 Punkte auseinander; Lauf 2 systematisch −4,7. Offizieller Drift-Test n=49 maß nur 5,1."

- **Verdikt:** **Zahlen vollständig bestätigt; Deutung des Drift-Tests präzisiert / anders zu deuten.**
- **Eigene Nachrechnung:**

| Vergleich | n | mittlere `\|ΔH\|` | Median `\|ΔH\|` | Versatz (2. − 1.) | `\|ΔH\| ≥ 15` [Wilson 95 %] | Max `\|Δ\|` | ICC(2,1) | Spearman |
|---|---:|---:|---:|---:|---|---:|---:|---:|
| **F1 ↔ R2 (alle Karten)** | 922 | **9,16** | **10,0** | **−4,73** | **266/922 = 28,85 %** [26,0; 31,9] | 40 | 0,8184 | 0,8292 |
| — davon R2 Welle 1 | 300 | 9,80 | — | −5,20 | 93/300 = 31,0 % [26,0; 36,4] | — | — | — |
| — davon R2 Welle 2 | 622 | 8,86 | — | −4,50 | 173/622 = 27,8 % [24,4; 31,5] | — | — | — |
| **Drift-Test F1 ↔ F2** | 49 | **5,10** | — | −1,22 | **3/49 = 6,12 %** | 30 | 0,9299 | 0,9387 |
| **Gegenprobe: dieselben 49 Karten F1 ↔ R2** | 49 | **9,49** | — | **−5,61** | **15/49 = 30,61 %** | — | 0,7933 | — |
| **Gegenprobe: dieselben 49 Karten F2 ↔ R2** | 49 | **7,65** | — | −4,39 | 8/49 = 16,33 % | — | — | — |
| R2-Retest (W1 ↔ Charge 8) | 50 | 4,10 | — | +1,50 | 2/50 = 4,0 % | — | 0,9640 | — |
| Gegenprobe: dieselben 50 Karten F1 ↔ R2 | 50 | 7,80 | — | −4,80 | 10/50 = 20,0 % | — | — | — |
| Fremdfamilie G1 ↔ F1 | 70 | 7,86 | — | −3,71 | 13/70 = 18,6 % | 25 | 0,9054 | 0,9201 |
| **Fremdfamilie G1 ↔ R2** | 70 | **4,43** | — | **−1,86** | **4/70 = 5,7 %** | — | **0,9665** | **0,9607** |

- **Einordnung:** Alle fünf Zahlen der Behauptung stimmen exakt (gerundet 9,2 / 29 % / −4,7 / 5,1). Entscheidend ist aber die **Ursache** der Lücke 5,1 vs. 9,2: Der Drift-Test (n = 49) war keine „zu kleine" oder „verfälschte" Stichprobe (auf exakt denselben 49 Karten liegen F1 und R2 bei `9,49` und `30,6 %` ≥ 15!). Vielmehr misst `F1 ↔ F2` (und ebenso der R2-Retest `4,10`, `ICC(2,1) = 0,9640`) nur **Same-Setup-Wiederholungsrauschen**, während `F1 ↔ R2` einen systematischen **Verfahrens-/Rater-Bruch** misst (7er-Chargen mit Anker-Leck in F1 vs. 88–100er Chargen mit Leave-One-Anchor-Out in R2; andere Instanz/Welle). Und der Abgleich mit Fremdfamilie G1 (`ICC 0,9665` zu R2 vs. `0,9054` zu F1) belegt, dass **F1** der nach oben verzerrte Ausreißer-Lauf war — nicht R2.

#### Behauptung 2: Skalenmitte am unschärfsten (36–44 %), Länder stabil (9 %) vs. Spells (30 %)
> *Behauptung:* „Skalenmitte am unschärfsten (H 30–65: 36–44 % Sprünge ≥ 15); Länder stabil (9 %), Spells nicht (30 %)."

- **Verdikt:** **Teilweise bestätigt, teils anders zu deuten** (Länder vs. Spells bestätigt; Binnungs- und Bodeneffekt in der Mitte; eigentlicher Treiber sind Kreaturen, nicht pauschal Spells).
- **Eigene Nachrechnung:**

| Binnung / Teilmenge | n | mittlere `\|ΔH\|` | Versatz (R2 − F1) | `\|ΔH\| ≥ 15` [Wilson 95 %] | ICC(2,1) |
|---|---:|---:|---:|---|---:|
| **Nach `H_pooled` (symmetrisch):** `[0, 10)` | 133 | 5,08 | −4,17 | 7/133 = **5,3 %** [2,6; 10,5] | — |
| — `[10, 30)` | 399 | 9,61 | −6,85 | 130/399 = **32,6 %** [28,2; 37,3] | — |
| — **`[30, 45)` (Spitzenband der Unschärfe)** | 198 | **11,84** | −4,52 | 79/198 = **39,9 %** [33,3; 46,8] | — |
| — `[45, 65)` | 143 | 9,27 | −0,87 | 44/143 = **30,8 %** [23,8; 38,8] | — |
| — `[65, 100]` | 49 | 5,51 | −1,02 | 6/49 = **12,2 %** [5,7; 24,2] | — |
| — gesamt `[30, 65]` (nach `H_pooled`) | 353 | 10,65 | −3,09 | 124/353 = **35,1 %** [30,3; 40,2] | — |
| — gesamt `[30, 65)` (nach `H_pooled`) | 341 | 10,76 | −2,99 | 123/341 = **36,1 %** [31,2; 41,3] | — |
| **Nach `H_F1` allein:** `[30, 65]` / `[30, 45)` | 434 / 256 | 11,39 / 11,56 | −6,67 / −6,99 | **41,5 %** [36,9; 46,2] / **44,9 %** [38,9; 51,0] | — |
| **Nach `H_R2` allein:** `[30, 65]` / `[10, 30)` | 316 / 392 | 9,18 / 10,33 | −0,06 / −8,57 | **28,5 %** [23,8; 33,7] / **35,2 %** [30,6; 40,1] | — |
| **Länder (`judged_as == land`)** | 65 | **4,85** | **+2,85** | 6/65 = **9,2 %** [4,3; 18,7] | **0,9247** |
| **Spells (gesamt)** | 857 | **9,49** | **−5,30** | 260/857 = **30,3 %** [27,4; 33,5] | **0,8111** |
| — **Kreaturen** (`is_creature_front`) | 478 | **10,59** | **−7,53** | 173/478 = **36,2 %** [32,0; 40,6] | 0,8057 |
| — **Nicht-Kreatur-Spells** | 379 | 8,11 | −2,49 | 87/379 = **23,0 %** [19,0; 27,4] | 0,8139 |

- **Einordnung:**
  1. Länder (`9,2 %`) vs. Spells (`30,3 %`) ist exakt bestätigt — aber die Spells-Kategorie verdeckt einen **massiven Unterschied zwischen Kreaturen (`36,2 %`, Versatz `−7,53`) und Nicht-Kreatur-Spells (`23,0 %`, Versatz `−2,49`)**, und Länder verschieben sich sogar in die *entgegengesetzte* Richtung (`+2,85`)!
  2. Die Spanne `36–44 %` für `H 30–65` entsteht vor allem bei einseitiger Binnung nach `H_F1` (`41,5 %`, `[30, 45)` = `44,9 %` — Regression-zur-Mitte-Effekt!). Nach dem symmetrischen `H_pooled` liegt das Maximum zwar in `[30, 45)` (`39,9 %`), aber die gesamte Mitte `[30, 65]` (`35,1 %` [30,3; 40,2]) trennt sich statistisch kaum vom unteren Band `[10, 30)` (`32,6 %` [28,2; 37,3]). Dass `[0, 10)` nur `5,3 %` Sprünge zeigt, ist maßgeblich ein **geometrischer Bodeneffekt** (`189/922 = 20,5 %` haben `H_pooled ≤ 10`, 157 stehen in beiden Läufen ≤ 10).

#### Behauptung 3: Audit-Verzerrungen und Guide v2.2 (Kontrollen 17 % ≥ 15, nicht angewendet)
> *Behauptung:* „Audit-Verzerrungen: Körper ohne Chulane-Funktion, Einmal-Bounce wie Motoren, ‚zweite Karte‘-Zähler +10–15; Guide v2.2 korrigiert Markierte, überkorrigiert aber Kontrollen (17 % Sprünge ≥ 15) und ist nicht angewendet."

- **Verdikt:** **Differenziert — Audit-Verzerrungen für F1 bestätigt (bei „zweite Karte"-Zählern auch in R2); „Überkorrektur 17 %" statistisch widerlegt (falscher Vergleichsmaßstab), aber 1 echter qualitativer Kollateralschaden belegt; „nicht angewendet" bestätigt.**
- **Eigene Nachrechnung:**
  - **Audit A (`audit_A_flagged.jsonl`, n = 35; davon 26 `H zu hoch`, 7 `H zu niedrig`, 2 `Begründung faktisch falsch`):**
    - Auf den 26 `H zu hoch`-Karten: **F1** liegt bei **26/26** über der Prüfer-Obergrenze (`Mittel(H − Obergrenze) = +11,92`), **R2** nur bei **3/26** (12 innerhalb, 11 *unter* der Untergrenze, `Mittel(H − Obergrenze) = −10,77`), **v2.2** bei **4/26** (17 innerhalb, 5 darunter, `Mittel(H − Obergrenze) = −7,69`). Über alle 35 markierten Karten liegen in der Prüfer-Spanne: F1 `2/35`, R2 `17/35`, **v2.2 `20/35`** (bestätigt).
    - **Klassen-Gegenprobe (wichtige Ergänzung über die Bestand-Rechnung von v4 hinaus!):** Während F1's Überbewertung bei funktionslosen Körpern in R2 durch den allgemeinen Kreaturen-Drift (`−7,53`) weitgehend verschwindet, **bleiben „zweite Karte"-Zähler (n = 6) auch in R2 überbewertet**: `Alandra` (F1 `65` / R2 `65` / v2.2 `50`), `Jolrael` (`70` / `75`), `Detective of the Month` (`75` / `55` / v2.2 `50`), `Mischievous Mystic` (`70` / `60` / v2.2 `45`), `Morska` (`70` / `60`), `On the Trail` (`40` / `55`). Bei Einmal-Bounce/-Blink-Nichtkreaturen (n = 9) drückt R2 Extremfälle (`Personify` `65→35`, `Disperse` `50→30`, `Banishing Betrayal` `55→35`), lässt aber `Into the Roil` (`55`), `Call to Heel` (`45`) und `Snapback` (`45`) erhöht. Die drei Fehlermodi bleiben also fachlich reale Risiken für jeden Guide!
  - **Guide v2.2 auf den 35 Kontrollkarten (`guide_v22_test_sample.json`):**

    | Vergleich auf exakt denselben 35 Kontrollkarten | mittlere Δ | mittlere `\|Δ\|` | `\|Δ\| ≥ 15` [Wilson 95 %] |
    |---|---:|---:|---|
    | **v2.2 − F1** | −5,00 | 7,86 | **6/35 = 17,1 %** [8,1; 32,7] |
    | **R2 − F1 (faire Basis: frischer Lauf, gleicher Guide v2.1)** | **−6,43** | **9,86** | **14/35 = 40,0 %** [25,6; 56,4] |
    | v2.2 − R2 | +1,43 | 8,29 | 7/35 = 20,0 % [10,0; 35,9] |
    | **v2.2 − `H_pooled`** | −1,79 | 6,93 | **3/35 = 8,6 %** [3,0; 22,4] |

    **Einzelkarten-Beweis (warum die „17 %-Überkorrektur" eine Fata Morgana war):** Von den 6 Kontrollkarten mit `|v2.2 − F1| ≥ 15` stimmen **5 von 6** nahezu exakt mit dem unabhängigen v2.1-Lauf R2 überein (`Erdwal Illuminator` F1 35 / R2 **20** / v2.2 **20**; `Lurking Lizards` 35 / **20** / **20**; `Sophia, Dogged Detective` 55 / **35** / **35**; `Goldmeadow Harrier` 50 / **30** / **25**; `Reluctant Dounguard` 45 / **20** / **25**)! Dort hat v2.2 nicht überkorrigiert — F1 lag zu hoch! **Jedoch** ist die sechste Karte, **`Brazen Borrower // Petty Theft`** (F1 `65`, R2 `60` → v2.2 **`45`**, `−20` gegen F1 und `−15` gegen R2), eine **echte qualitative Überkorrektur** durch mechanische Anwendung des B3-Einmal-Bounce-Deckels auf eine flexible Adventure-Flash-Kreatur (auch `Beast Within` fiel auf 45 vs. R2 70, `Helpful Hunter` 65/65 → 55).
  - Guide v2.2 ist nicht auf den Vollauf/Studio-Datensatz angewendet (**bestätigt**).

#### Behauptung 4: H zu ~90 % aus Teilkriterien erklärbar (`R² = 0,905`)
> *Behauptung:* „H zu ~90 % aus den Teilkriterien erklärbar (R² 0,905)."

- **Verdikt:** **Zahl exakt bestätigt — aber die Schlussfolgerung („H fast redundant, daher lineare Formel wie in v4") ist widerlegt / anders zu deuten.**
- **Eigene Nachrechnung (OLS auf n = 922):**
  - **F1:** `R² = 0,9049` (5-fach-Kreuzvalidierung `0,9028`), Rest-SD = `5,794`; Koeffizienten: `Achsenabschnitt −20,578`, `E +0,336`, `F +0,313`, `R +0,313`, `K +0,188`, `T +0,108`, **`D +0,018`** (wirkungslos).
  - **R2 (aus Rohdateien):** `R² = 0,9167`, Rest-SD = `5,865`; Koeffizienten: `−22,114`, `E +0,419`, `F +0,320`, `R +0,286`, `K +0,126`, `T +0,079`, **`D −0,036`**.
  - **Beweis, dass die übrigen ~10 % strukturelles Signal (keine Redundanz!) sind:**
    - Residuen-Korrelation (eigenes Residuum F1 vs. R2, n = 922): **`r = 0,5362`** (gleiche F1-OLS-Formel: `r = 0,5260`).
    - Residuen-Korrelation mit Fremdfamilie G1 (n = 70): **`r(G1, F1) = 0,6011`**, **`r(G1, R2) = 0,7888`**!
    - **Top-10 positive & negative mittlere Residuen (direkt gerechnet):**
      - *Größte positive Residuen (freies H ≫ lineare Formel):* `Command Tower` (`+22,3`), `Sol Ring` (`+17,8`), `Path to Exile` (`+17,2`), `Exotic Orchard` (`+16,4`), `Temple of Enlightenment` (`+15,9`), `Full Moon's Rise` (`+15,8`, Bodenkappung bei 0), `Rocky Tar Pit` (`+15,0`, Bodenkappung), `Swords to Plowshares` (`+14,8`), `Temple of Mystery` (`+14,2`), `Llanowar Elves` (`+13,6`).
      - *Größte negative Residuen (freies H ≪ lineare Formel):* `Dictate of Kruphix` (`−24,2`), `Opt` (`−18,1`), `Hexhaven Invigorator` (`−18,0`), `Rites of Flourishing` (`−16,0`), `Suntail Hawk` (`−13,7`), `Blinding Mage` (`−13,7`), `Primordial Hydra` (`−13,4`), `Consider` (`−13,4`).
    - **Ergebnis:** Die 10 % Restvarianz enthalten systematisch **genau die nicht-linearen Effekte**, die unser blinder Schritt 1 vorhergesagt hat: (1) Länder ohne `T`/`K`, (2) Nicht-Kreatur-Staples mit neutralem `F = 50`, (3) symmetrische 4P-Fallen und funktionslose Körper. Eine lineare Einheitsformel wie `H_v4` verwirft genau dieses echte spielerische Signal!

#### Behauptung 5: Anker-MAE 10,35, drei strittige Anker, Unabhängigkeit Lauf 2 ungeprüft, 7er-Chargen mit möglichen Reihenfolge-Effekten
> *Behauptung:* „Anker-MAE 10,35 (Schwelle 10 verfehlt), 3 strittige Anker (Command Tower, Counterspell, Cultivate); Unabhängigkeit von Lauf 2 in den Unterlagen ‚ungeprüft‘; Chargen à 7 Karten mit möglichen Reihenfolge-Effekten."

- **Verdikt:** **Anker-MAE 10,35, 3-Anker-Anteil und „Unabhängigkeit R2 ungeprüft" bestätigt; Reihenfolge-Effekte innerhalb der 7er-Chargen von F1 empirisch NICHT bestätigt (echte Probleme sind stattdessen Anker-Leck in F1 und Ermüdung in den 88–89er Chargen von R2).**
- **Eigene Nachrechnung:**
  - **Anker-MAE gegen die 10 `v1_fixed`-H-Anker (`anchors.json`):**
    - v2.1 `T1/T2` (Mittel zweier Läufe): **MAE = `10,3500`** (Schwelle ≤ 10 verfehlt; Spearman `0,9114`). Die drei strittigen Anker stellen **`60,9 %`** des Gesamtfehlers: `Counterspell` (`37,5` vs. `67` → Fehler `29,5`), `Command Tower` (`80,0` vs. `100` → `20,0`), `Cultivate` (`57,5` vs. `44` → `13,5`). Ohne diese drei sinkt MAE auf **`5,79`**.
    - v2 `S1/S2`: MAE = `10,7500` (3-Anker-Anteil `65,6 %`, ohne sie `5,29`, Spearman `0,8380`). Alle vier großen Läufe (`S1+S2+T1+T2`): MAE = `10,5500` (`63,3 %`). Vollauf `F1`: MAE = `9,10` (`CT 80, CS 45, Cu 55`); `R2` (blind): MAE = `7,60` (`CT 85, CS 55, Cu 55`).
    - *Inhaltliche Bewertung:* Siehe Dissens 3 — `Command Tower` und `Counterspell` waren Konstruktionsfehler des v2-Guides, nicht „bessere Chulane-Bewertungen".
  - **Unabhängigkeit von Lauf 2:** In `rating_full_second_run_20261122.md` durchgängig als `UNKNOWN` / „zwei Bewertungen, Unabhängigkeit ungeprüft (A3)" protokolliert (Familie unbekannt, Dateizugriff nur Selbstauskunft, B2 unbelegt) — **bestätigt**.
  - **Reihenfolge- und Chargen-Effekte direkt getestet (neu gerechnet):**
    - **F1 (132 Chargen à 7 Karten):** Position `0..6` zeigt **keinen** monotonen Trend (`mean(F1−R2)` je Position: `+3,94 / +5,45 / +5,11 / +3,03 / +4,89 / +5,73 / +4,96`). Sequenzielle Lag-1-Korrelation innerhalb der Charge: `r(H_F1[t−1], H_F1[t]) = −0,0181` (Kontrolle R2 auf selben Paaren `−0,0256`); Ankereffekt der Vorkarte auf die Differenz `r(H_F1[t−1], (F1−R2)[t]) = −0,0224` (n = 790) → **kein nachweisbarer Reihenfolge- oder Anker-Kontrasteffekt in den 7er-Chargen**. Zwischen-Chargen-Varianz von `mean(F1−R2)`: beobachtet `19,09` vs. Nullerwartung `SD²/7 = 17,27` (`F = 1,106`, n = 131 volle Chargen) → unauffällig.
    - **R2 Welle 2 (7 Chargen à 88–89 Karten, direkt aus `rr2_output_1..7.jsonl`):** Hier tritt echter **Kontext-/Ermüdungs-Drift** auf: über alle 622 Karten `ρ(Position, R2−F1) = −0,0895` und `ρ(Position, |R2−F1|) = +0,1131`; besonders stark in Charge 6 (`ρ(pos, R2−F1) = −0,348`, `mean|d|` steigt von `8,52` auf `11,89`) und Charge 2 (`ρ(pos, |d|) = +0,275`, `mean|d|` steigt von `6,93` auf `10,44`). Das belegt: **kleine Chargen (12–16 Karten) sind methodisch überlegen**; das eigentliche Problem von F1 war nicht die Chargengröße 7, sondern das Anker-Leck (36/46 Anker im eigenen Prompt) und ein zu lockerer Leitfaden ohne Gegenpanel.

---

## 3. Eigener Methodik-Entwurf (Gegenentwurf für ein reliables und valides Verfahren)

Ziel dieses Entwurfs ist eine Methodik, mit der Chulane-Karten **zugleich hoch-reliabel (reproduzierbar über Läufe und Modellfamilien) und inhaltlich valide (ohne Skalenkompression, ohne Länder-/Staple-Bestrafung, ohne schwache Rater im Kernpanel)** bewertet werden können.

### 3.1 Kriterien-Architektur und begründete Verfeinerung gegenüber Schritt 1

Wir behalten die Grundarchitektur unseres versiegelten Schritt 1 (`K1–K5`) bei und nehmen **eine explizit ausgewiesene Verfeinerung** auf Basis der Bestandsanalyse (v2-D-Befund und v4-N-Verbesserung) vor:

> **Explizite Abweichung zu Schritt 1 (§3):** Im versiegelten Erstentwurf fasste `K4` (0–10, höher = besser) sowohl den „Boden ohne Chulane" als auch die „Deckkosten/Risiken" zusammen. Die Bestandsanalyse von v2 (Gewicht von `D` im OLS nur `0,018`, weil wirkungslose Karten `D = 100` erhielten) belegt, dass **Verlässlichkeit/Boden** und **aktive Deckkosten/Risiken** getrennt werden müssen. Wir spalten das frühere `K4` daher in `K4` (**Boden & Verlässlichkeit**) und ein eigenes, **ausschließlich abziehendes** Risiko-Feld `N_risk` (zieht nur ab, belohnt niemals Effektlosigkeit) auf. Außerdem harmonisieren wir rein linear (Faktor ×10, Schritt 5) die Schritt-1-Skalen `0–10` → `0–100` bzw. `−4..+4` → `−40..+40`, um direkte Vergleichbarkeit mit dem 0–100-Studio-Standard herzustellen.

| Kürzel | Dimension | Skala (ganzzahlig) | Präzise Definition (orthogonal, ohne Doppelzählung) |
|---|---|---|---|
| **K1** | **Rollen- & Spielplan-Wirkung (4P)** | `0–100` (Schritt 5) | Realer Beitrag im 4P-Chulane-Deck in der stärksten legitimen Rolle (Ramp/Fixing, Engine/Draw/Bounce, Schutz/Interaktion, Payoff/Finisher) **inkl. 4P-Skalierung**. *Kein* Nicht-Kreatur-Abzug, *kein* Bonus für bloßen Kreaturentyp oder P/T-Größe ohne Spielplan-Funktion. |
| **K2** | **Mana- & Tempo-Effizienz** | `0–100` (Schritt 5) | Verhältnis Wirkung zu **tatsächlich gezahlten Gesamtkosten** (MV, Zusatzkosten wie Behold/Opfer, Aktivierungs-/Equip-Kosten, Timing Instant/Flash/ETB vs. Tischrunde warten). Bei Ländern: Untapped-Zuverlässigkeit Züge 1–4 + Farbdeckung. **Keine** P/T-Körperlinie, die funktionslose Beatsticks aufwertet! |
| **K3** | **Chulane-Synergie (vorzeichenbehaftet)** | **`−40` bis `+40`** (Schritt 5; **`0 = neutral`**) | Echte Multiplikation des Chulane-Plans (`+10` bis `+40`: Self-Bounce-Motor, MV-1–2-Mana-Dork, Landfall/Extra-Land-Drop, Bounce-Land, wiederholbarer ETB-Wert, Flash-Schutz auf Kreatur), **neutral `0`** für universelle Nicht-Kreatur-Staples (`Sol Ring`, `Swords`, `Counterspell`, `Command Tower`) **und** für funktionslose Kreaturen, **negativ (`−10` bis `−40`)** für aktive Reibung/Anti-Synergie (`Rule of Law`, symmetrische Gegner-Geschenke, funktionslose Länder wie `Rocky Tar Pit`). |
| **K4** | **Boden & Verlässlichkeit** | `0–100` (Schritt 5) | Wie verlässlich funktioniert die Karte im frühen wie späten Spiel **ohne Chulane im Spiel** und **ohne spezielles Sub-Paket** (z. B. ohne 15 Clue-/Elf-/Artefakt-Karten)? |
| **K5** | **Peer-Überlegenheit & Slot-Knappheit** | `0–100` (Schritt 5) | Stellung gegen realistische Bracket-3-Bant-Peers im selben Funktionsslot (`100` = Goldstandard / unersetzlich; `50` = austauschbares Ersatzniveau; `0–20` = mehrfach strikt übertroffen). |
| **N_risk** | **Aktive Deckkosten & Risiko (nur Abzug)** | `0–100` (Schritt 5; `0` = kein nennenswertes Risiko) | Ausschließlich reale Zusatzkosten: Farbpips-Druck in Bant (`{G}{G}{G}`, `{U}{U}{U}`), Board-Wipe-Verlust bei teuren Boards (MV ≥ 4 ohne Sofortwert), 2-zu-1-Anfälligkeit (Auren), echte Symmetrie (hilft 3 Gegnern), Selbstschaden, Game-Changer-Budget. **Effektlosigkeit senkt `N_risk` niemals**; `N_risk` subtrahiert nur! |

**Warum diese 6 Felder den v4-Kriterien `E, F, T, R, K, N` überlegen sind:**
1. **`T` als instabile Einzelachse entfällt** (`Spearman A–B = 0,75` in Pilot A, tot bei Ländern) — 4P-Skalierung sitzt sauber dort, wo sie hingehört: in `K1` (Rollenwirkung im 4P-Tisch).
2. **`K3` mit neutralem Nullpunkt `0`** eliminiert den schwersten strukturellen Bug von v2 und v4: Universelle Nicht-Kreatur-Staples (`Sol Ring`, `Swords`, `Counterspell`) und Fixing-Länder (`Command Tower`) werden **nicht** mehr für fehlenden Kreaturen-Trigger bestraft!
3. **Explizites `K5` (Peer-Überlegenheit)** trennt „effizienter Effekt" (`K2`) von „Slot-Knappheit im 99-Karten-Deck" (`K5`) und verhindert die Aufblähung austauschbarer Mittelklasse-Karten (z. B. `Cancel`, `Cultivate`, 4.-Reihe-Kreaturen) — ohne eine verzerrende Vanilla-P/T-Körperlinie (`P2` in v4), die den S3-Fehler zwischen A und B ausgelöst hat!

### 3.2 Unkomprimierte, kartenklassen-getrennte Skalen- und Aggregationslogik (0–100)

Um gleichzeitig die **hohe Reproduzierbarkeit einer transparenten Aggregation** (Stärke von v4) **und** die **volle unkomprimierte Konstruktvalidität auf 0–100** (Schwäche von v4) zu erreichen, definiert unsere Methodik zwei klar getrennte, kalibrierte Profile auf derselben deckbau-geerdeten 0–100-Skala:

1. **Spell-Profil (`judged_as = spell`):**
   $$G_{\text{core}}^{\text{spell}} = 0{,}30 \cdot K_1 + 0{,}25 \cdot K_2 + 0{,}20 \cdot K_4 + 0{,}25 \cdot K_5 \quad \in [0, 100]$$
   $$G_{\text{ref}}^{\text{spell}} = \operatorname{clip}_{[0,100]}\!\Big(G_{\text{core}}^{\text{spell}} + \Delta_{\text{syn}}(K_3) - 0{,}18 \cdot N_{\text{risk}}\Big)$$
   mit asymmetrischem Synergie-Term:
   - Für $K_3 \ge 0$: $\Delta_{\text{syn}} = +0{,}45 \cdot K_3$ (maximal $+18$ Punkte bei $K_3 = +40$, sodass echte Chulane-Motoren wie `Shrieking Drake` trotz moderatem Boden `K4 ≈ 50` sauber `90–95` erreichen).
   - Für $K_3 < 0$: $\Delta_{\text{syn}} = +0{,}80 \cdot K_3$ (bis zu $-32$ Punkte bei $K_3 = -40$).

2. **Land-Profil (`judged_as = land`) — ohne toten T/K-Deckel:**
   $$G_{\text{core}}^{\text{land}} = 0{,}30 \cdot K_1^{\text{land}} + 0{,}30 \cdot K_2^{\text{land}} + 0{,}15 \cdot K_4^{\text{land}} + 0{,}25 \cdot K_5^{\text{land}} \quad \in [0, 100]$$
   $$G_{\text{ref}}^{\text{land}} = \operatorname{clip}_{[0,100]}\!\Big(G_{\text{core}}^{\text{land}} + \Delta_{\text{syn}}(K_3^{\text{land}}) - 0{,}18 \cdot N_{\text{risk}}^{\text{land}}\Big)$$
   **Gegenprobe an den v4-Problemfällen:**
   - `Command Tower` (`K1=100, K2=100, K3=0, K4=100, K5=100, N=0`) → **`G_ref = 100`** (statt **62** in v4!).
   - `Sol Ring` (`K1=100, K2=100, K3=0, K4=95, K5=100, N=5`) → **`G_ref = 98`** (statt **70** in v4!).
   - `Swords to Plowshares` (`K1=95, K2=100, K3=0, K4=95, K5=100, N=5`) → **`G_ref = 97`** (statt **68,5** in v4!).
   - `Shrieking Drake` (`K1=85, K2=95, K3=+40, K4=45, K5=95, N=25`) → **`G_ref = 95,5`** (volle S-Band-Spitze!).
   - `Counterspell` (`K1=80, K2=85, K3=0, K4=80, K5=85, N=25`) → **`G_ref = 78`** (A-Band, statt **37,5** in v2 / **45** in v4!).
   - `Cultivate` (`K1=55, K2=55, K3=+10, K4=75, K5=45, N=10`) → **`G_ref = 59`** (solides C/B-Grenzband).
   - `Savannah Lions` (`K1=10, K2=55, K3=0, K4=30, K5=5, N=25`) → **`G_ref = 19,5`** (Veto 2 deckelt zusätzlich hart bei `≤ 25` — statt **36,5** in v4!).
   - `Rule of Law` (`K3=−40`) / `Rocky Tar Pit` (`K1=0, K3=−40`) → Veto 1 greift → **`≤ 15` / `0`**!

3. **Harte nicht-lineare Guardrails (automatisch im Auswerteskript, nicht dem Bauchgefühl überlassen):**
   - **Veto 1 (Funktionslos / Anti-Synergie):** Bei `K3 ≤ −30` oder mechanischer Funktionslosigkeit (`K1 = 0`) harter Deckel **`G ≤ 15`**.
   - **Veto 2 (Schutz gegen funktionslose Körper — FM1):** Bei `K1 ≤ 20` und `K3 ≤ 0` harter Deckel **`G ≤ 30`** (bei MV ≤ 2 ohne Spielplan-Funktion `≤ 25`).
   - **Veto 3 (Einmal-Bounce/-Blink — FM2):** Einmal-Effekt ohne Kreatur-Cast-Teil: `K3 ≤ +10` (Hand-Bounce) bzw. `≤ 0` (Blink), niemals höher als eine Kreatur mit gleichem ETB; bei **mehrteiligen Karten (Adventure/Prepare/DFC)** gilt der Deckel *nicht* für die Gesamtkarte, wenn die Kreaturenseite selbständige Funktion bringt (behebt den `Brazen Borrower`-Kollateralschaden aus v2.2!).
   - **Korridor-Prüfung gegen freies Band-Urteil `G_hol`:** Jeder Rater vergibt *nach* den Kriterien zusätzlich ein band-geerdetes holistisches Urteil `G_hol` (ohne Kenntnis der genauen Formelgewichte, gegen FM9). Als **veröffentlichtes Hauptmaß** gilt `G_ref` (mit Veto 1–3, nach Median je Kriterium über das Panel), **weil** es vollständig reproduzierbar, transparent zerlegbar und **jetzt unkomprimiert auf `[0, 100]`** ist! Weicht der Panel-Median `G_hol` um **> 12 Punkte** von `G_ref` ab, wird die Karte automatisch zur **Formel-Diagnostik** markiert — so bleibt jeder systematische Formel-Blinder-Fleck dauerhaft messbar!

### 3.3 Anker-Set, Dominanz-Invarianz und Paarvergleichs-Kalibrierung

1. **Sauberes, neu validiertes Anker-Set (20–24 Karten: 14–16 Spells, 6–8 Länder):**
   - **Keine blinde Vererbung von v1-Altlasten** (insbesondere `Counterspell F=25` entfernen; keine v1-H-Affin-Artefakte wie 44/67/78).
   - **Abdeckung aller 6 Bänder** (S 90–100, A 75–89, B 60–74, C 45–59, D 25–44, F 0–24) mit **Schwerpunkt in der kritischen Mitte 30–65** (mindestens 8–10 Mittelfeld-Anker über alle Kriterien).
   - **Doppel-Freigabe vor dem ersten Lauf:** Jede Ankerzeile wird vorab von Erstgutachter **und** Zweitgutachter unabhängig auf Text-/Regel-Konsistenz geprüft; die 12–16 Leitanker erhalten vor Pilotstart ein kurzes Owner-Go (löst Anker-Frage 7 sauber und endgültig!).
   - **Striktes Leave-One-Anchor-Out & Leck-Verbot:** Verdeckte Anker stehen nie im Prompt ihrer Charge; **keine** Guide-Regel darf implizit einen verdeckten Ankerwert vorgeben (anders als `P4` → `Sol Ring T=25` in v4 Runde 1!).
2. **Zwei-Seiten-Klammerung (Bracketing) ohne Über-Reglementierung:** Jeder Rater nennt je Kriterium kurz den nächsten schwächeren und stärkeren Anker (verhindert 25/50/75-Klumpung bei starken Ratern sauberer als lange Ausnahmelisten).
3. **Methodische Erweiterung 1 — Harter Dominanz-Invarianz-Test („Strictly Better"-Paare, nutzungsfrei!):**
   Zusätzlich zu Textzwillingen (wie `Into the Roil` vs. `Whoosh!`, `Evolving Wilds` vs. `Terramorphic Expanse`) wird vorab ein Satz von **15–20 objektiven Dominanz-Paaren** aus dem 922er-Pool fixiert, bei denen eine Karte im selben Funktionsslot unter 4P-Chulane-Regeln klar überlegen ist (z. B. `Command Tower > Seaside Citadel > Selesnya Guildgate`, `Command Tower > Exotic Orchard`, `Canopy Vista > Selesnya Guildgate`, `Counterspell > Cancel`, `Llanowar Elves > Copper Myr`, `Simic Growth Chamber > Simic Guildgate`, `Swords to Plowshares > Pacifism`, `Nature's Claim > Solemn Offering`, `Glacial Fortress > Tranquil Cove`, `Nature's Lore > Tend the Sprigs`, `Krosan Verge > Myriad Landscape`, `Whitemane Lion > Aether Adept`, `Fabled Passage > Evolving Wilds`, `Talisman of Curiosity > Magnifying Glass`). **Jede Inversion auf einem harten Dominanz-Paar ist ein echter, nutzungsfreier Validitätsfehler** (Gate G7: 0 Inversionen!).
4. **Methodische Erweiterung 2 — Paarvergleichs-Kalibrierung (Bradley-Terry) für den Grenzbereich (optionales Upgrade nach bestandenem Pilot):**
   Die eigentliche Deckbau-Entscheidung findet bei den ~120–180 Karten im Bereich `G ∈ [50, 85]` statt — genau dort, wo Einzelwert-Rauschen (`±5–8` Punkte) Rangplätze vertauscht. Für diese Spitzengruppe (oder für alle Streitkarten mit Spannweite `10–14`) liefert ein kompakter, blinder **Schweizer-System-Paarvergleich** (ca. 4–5 Vergleiche je Karte = ~300–400 kurze A-vs.-B-Entscheidungen im selben Funktionsslot, ausgewertet via Bradley-Terry-Modell, über beide Modellfamilien) eine deutlich trennschärfere Feinordnung als reine Einzelnoten — bei Bruchteil der Token-Kosten eines ganzen Vollaufs!

### 3.4 Panel-Design, Laufzahl, Aggregation und Schieds-Lauf

1. **Zusammensetzung des Kernpanels (3 starke Rater, mindestens 2 Modellfamilien):**
   - **Rater A:** Familie 1, hohe Stufe.
   - **Rater B:** Familie 1, mittlere/hohe Stufe (nur Stufen, die die eigene Anker- und Lesetreue-Prüfung bestehen — **keine** schwache Kleinstufe wie Rater C im Kernpanel!).
   - **Rater X (gleichberechtigt im Panel, nicht bloß nachträgliche Stichprobe!):** Familie 2, hohe Stufe — **oder**, falls Token-/Organisationsgründe im Vollauf nur eine Stichprobe für X zulassen: **Pilot immer 100 % durch A, B und X**, und im Vollauf mindestens **geschichtete 300 Karten** (alle Anker, alle Karten mit Panel-Wert ≥ 50 — d. h. die komplette deckbau-relevante Spitze! — plus Zufallsstichprobe aus dem Rest).
   - *Begründung gegen v4's `A+B+C`:* Zwei starke Rater einer Familie + ein starker Rater einer anderen Familie hat **dieselbe Laufzahl (3)** wie `A+B+C`, eliminiert aber gleichzeitig (a) den gesamten Qualitäts-Absturz durch C **und** (b) die Familien-Monokultur!
2. **Aggregation:** **Median** der 3 Rater je Kriterium (`K1..K5, N_risk`), daraus deterministisch `G_ref` (mit Veto 1–3). Keine blinde lineare Skalar-Korrektur über alle Kartenarten; eine Rater-Versatz-Korrektur (je Rater × Kriterium × Kartenart) ist nur erlaubt, wenn (i) 95-%-KI ohne 0, (ii) mindestens 4 Anker pro Zelle und (iii) echte Leave-One-Anchor-Out-Verbesserung ≥ 1,0 Punkte vorliegt — sonst Roh-Median unverändert berichten.
3. **Chargenform & Randomisierung:**
   - **12 bis 16 Karten pro Charge** (10–12 Nicht-Anker + 3–4 verdeckte Anker; niemals 80–100 Karten wegen nachgewiesenem Ermüdungsdrift in R2!).
   - **Eigene Chargenzusammensetzung und eigene Reihenfolge je Rater** (nicht nur eigene Reihenfolge derselben Charge wie in v4 Pilot A!) — nur so sind gemeinsame Chargeneffekte schon in Stufe P-A sauber identifizierbar.
4. **Blinder Schieds-Lauf bei Streitkarten (`max − min ≥ 15`):**
   - Alle Karten mit Panel-Spannweite `≥ 15` (auf unkomprimierter Skala) gehen **ohne Rater-Kennung** (anonymisierte Bewertungen 1, 2, 3) an eine frische Instanz einer **starken Fremd-Familie** (oder der nicht-ausreißenden Familie).
   - **Strenge Zwei-Stufen-Regel:**
     1. *Objektiver Fehler (wörtliches Zitat aus Kartentext, Ruling oder Guide-Regel Pflicht):* fehlerhafte Bewertung wird gestrichen, Aggregation über die übrigen 2 (`adjudiziert = true`).
     2. *Kein objektiver Fehler (echter spielerischer Ermessensdissens):* **keine** gewaltsame Glättung! Der Schieds-Rater gibt eine begründete Drittmeinung ab, aber die Karte bleibt dauerhaft als **`unscharf`** markiert (Transparenz vor Scheingenauigkeit).
   - Alle Reliabilitäts-Gates werden **vor** der Adjudikation gerechnet.

### 3.5 Stichproben und vorab festgelegte harte Gates (Schwellen werden NIE nachträglich gesenkt)

- **Pilot-Stichprobe (`n = 100` Karten):**
  - 12 verdeckte Anker (8 Spells, 4 Länder; gleichmäßig über alle 6 Bänder)
  - 88 Nicht-Anker: FM1 Körper ohne Funktion (8), FM2 Einmal-Bounce/-Blink (alle verfügbaren im Pool, mind. 6 — bei Bedarf auch Karten wie `Into the Roil`/`Disperse`/`Call to Heel`/`Personify`/`Unsummon`/`Whoosh!`, nicht zu eng auf 3 eingrenzen!), FM3 „zweite Karte"-Zähler (6), Zwillingspaare (6 = 3 Paare), **harte Dominanz-Paare** (12 = 6 Paare, nie in derselben Charge), Spitze (8), kritische Mitte 30–65 (16), Länder (10), Kontrollen inkl. Adventure/Prepare/DFC (16).
  - **Zweistufiger Pilot:** Stufe P-A (alle 3 Panel-Rater inkl. Fremdfamilie X, 100 Karten) → bei Bestehen Stufe P-B (Wiederholung der 88 Nicht-Anker mit **neuer** Chargenzusammensetzung). Höchstens **2 Anpassungsrunden** (nur Leitfaden, frische Ziehung, nie Schwellen senken); bei Scheitern Abbruch & Owner-Entscheid.
- **Vollauf-Zusatzstichproben:**
  - Test-Retest im Vollauf: `n ≥ 93` Zufallskarten (≥ 10 % des 922er Pools, geschichtet nach Kartenart und Band), neue Chargenzusammensetzung.
  - Fremdfamilie X: idealerweise alle 922 Karten als 3. Panel-Rater; mindestens `n ≥ 300` (alle Anker + 100 % aller Karten mit Panel-Wert ≥ 50 + Zufallsstichprobe aus `< 50`).
  - Regelclaims-Audit: `n = 80` zufällige Claims (je Rater 20), blind zur Herkunft geprüft (mit XMage-Rückgriff bei echten Regelzweifeln).

#### Vorab festgelegte Gate-Tabelle (alle verbindlich, keine nachträgliche Senkung)

| Gate | Kennzahl | Harte Schwelle (Pilot & Vollauf) | Begründung / Schutz vor Schein-Pass |
|---|---|---|---|
| **G1** | **Anti-Kompression & Skalennutzung** (`G_ref`) | `SD(G_ref) ≥ 18,0`; `max(G_ref) ≥ 90` (Top-Anker); `min(G_ref) ≤ 5` (tote/Anti-Synergie) | **Neu gegenüber v4:** verhindert, dass eine gequetschte Formel `G3` optisch erschleicht! |
| **G2** | **Inter-Rater-Reliabilität** (Panel, `G_ref`) | `ICC(2,1) ≥ 0,88` (95-%-UG `≥ 0,82`); `Spearman` Mittel `≥ 0,89`, Min `≥ 0,85` | Hoch, aber von starken Ratern (vgl. Pilot A A–B: `ICC 0,952, ρ 0,947`) realistisch erreichbar. |
| **G3** | **Große Sprünge (absolut UND standardisiert)** | Paar-Mittel `\|Δ\| ≥ 15` `≤ 8,0 %` **und** `\|Δ\| ≥ 0,75·SD` `≤ 8,0 %` (Einzelpaar max. `10 %`) | Bei `SD ≈ 20` ist `0,75·SD = 15`; strenger & ehrlicher als v4's `5 %` auf einer auf `SD ≈ 15` gestauchten Skala! |
| **G4** | **Test-Retest des Panel-Medians** (P-B & Vollauf `n ≥ 93`) | `ICC(2,1) ≥ 0,94`; `\|Δ\| ≥ 15` `≤ 3,0 %`; `\|Versatz\| ≤ 2,0` | Prüft flüchtiges Rauschen + Chargen-Invarianz bei geänderter Zusammensetzung. |
| **G5** | **Fremdfamilien-Übereinstimmung (`X` vs. übriges Panel)** | `ICC(2,1) ≥ 0,85` (UG `≥ 0,78`); `Spearman ≥ 0,86`; `\|Versatz\| ≤ 5,0`; `\|Δ\| ≥ 15` `≤ 10,0 %`; Kartenart-Versatz `≤ 4,0` | **Bereits im Pilot hartes Gate** (nicht erst im Vollauf wie bei v4!). |
| **G6** | **Verdeckte Anker-Treue** (Leave-One-Anchor-Out) | `MAE(G_ref) ≤ 6,0`; größter Einzelfehler `≤ 15`; **0 Regel-Anker-Lecks** | Verhindert Drift & Skalenverschiebung; Leck-Verbot sperrt `P4`-artige Selbstbestätigung. |
| **G7** | **Fehlermodi, Zwillinge & Dominanz-Invarianz** | FM1–FM3 `≤ 10 %` Verstöße (**alle 3 Klassen müssen besetzt sein!**); Textzwillinge `\|Δ\| ≤ 10` (0 > 15); **harte Dominanz-Paare: 0 Inversionen** | Nutzungsfreie Konstruktvalidität! Schließt FM2-Lücke wie in v4 Runde 1 aus. |
| **G8** | **Kartenart- & Positions-Fairness** | Kein differentieller Kartenart-Versatz (`\|Diff\| ≤ 0,15 SD` oder `\|z\| ≤ 2,5`); Positionsdrift `≤ 1,5` je 10 Positionen | Verhindert Kreaturen-vs.-Nichtkreaturen-Schere (wie S3 in Pilot A) und Ermüdung (wie R2). |
| **G9** | **Kontrollkarten / Anti-Überkorrektur** | Auf neutralen Kontrollkarten inkl. Adventure/DFC: `\|Versatz\| ≤ 4,0`, keine unplausible Kappen-Verletzung | Schützt gegen `Brazen Borrower`-artige Kollateralschäden. |
| **G10** | **Blindheit & Regel-Treue** | `0` zählende Verweis-/Beliebtheits-Treffer; `0` Zugriffsproben-Verstöße; wörtliche Zitate `≥ 98 %`; Handprüfung Regelclaims `≥ 90 %` (UG `≥ 80 %`) | Hält Blindheits- und Regel-Standard. |
| **G11** | **Frozen Usage Holdout** (nur nach Vollauf-Freeze) | Nur beschreibend / Nicht-Unterlegenheit (Spearman relativ zu v2.1 unter gleichem Maßstab `≥ −0,05`, UG `≥ −0,15`) | Nie Input; kein Optimierungsziel; nur gegen groben Realitätsverlust. |

### 3.6 Blindheits-Regeln und Unsicherheits-Ausweis je Karte

- **Blindheits-Regeln:**
  1. Jede Instanz erhält ausschließlich einen isolierten Ordner mit (a) Chargen-Leitfaden ohne Ankerzeilen der eigenen Charge, (b) neutraler Anweisung ohne Studien-Metadaten, (c) Schema und (d) reinen Fakten-/Ruling-Kartenblöcken (`facts_v2` / `patterns_v2`) ohne Nutzungs-, Beliebtheits-, Preis-, Simulations- oder Vorlaufdaten.
  2. **Freeze-before-Eval:** Vor Start der ersten Instanz werden Manifest, Guide, Skripte, Modell-IDs/Stufen (im GitHub-Issue-Kommentar, nicht im Repo) und Prompt-Hashes gepostet; nach Laufende werden die SHA-256 aller Rohausgaben gepostet, **bevor** das Auswerteskript die erste Wertzeile liest.
  3. **Ehrliche Transparenz zu Umgebungsgrenzen:** Wo das Harness keine Rater-Transkripte liefert oder Web-Tools nicht hart abschalten kann, wird Blindheit (Zugriffsprobe + Verweis-Scan + Werkzeugzahl) ausdrücklich als **`Indiz, nicht Beweis`** klassifiziert — noch besser sind nach Möglichkeit zustandslose, tool-freie API-Einzel-/Chargen-Aufrufe ohne Dateisystem- und Web-Zugriff (echte technische Isolation statt Selbstauskunft!).
- **Verbindlicher Unsicherheits-Ausweis je Karte (im versionierten Datensatz):**
  - `G` (veröffentlichter ganzzahliger Wert = gerundetes `G_ref` aus Kriterien-Medianen mit Veto 1–3)
  - `G_hol_median` und `konsistenz_delta = G_hol_median − G_ref` (macht etwaige nicht-lineare Restabweichungen transparent!)
  - `kriterien_median` (`K1..K5, N_risk`), `n_rater`, `n_familien`
  - `spannweite` (`max − min` über Rater), `sd`, `marke`: **`scharf`** (`< 10`), **`mittel`** (`10–14`), **`unscharf`** (`≥ 15`)
  - `adjudiziert` (Boolean + Begründung bei gestrichenem objektivem Fehler), `retest_delta` (wo wiederholt), `guide_version` & `guide_sha256`.

### 3.7 Bilanz gegenüber Bestand (v2/v3/v4): Übernehmen, Verwerfen, Anders machen

| Baustein | Entscheidung | Konkrete Begründung |
|---|---|---|
| **Generator v2 (`facts_v2`, `patterns_v2`, G1–G12)** | **Übernehmen** | Behebt nachgewiesene Kartenblock-Defekte; deterministisch, getestet, frei von Nutzungsdaten. |
| **Freeze-before-Eval, SHA-256-Pins, Verweis-Scan, Zugriffsprobe** | **Übernehmen** | Exzellente wissenschaftliche Hygiene in v4; verhindert nachträgliche Auswahl oder Schwellen-Erosion. |
| **Wörtliche `rule_claims`-Pflicht** | **Übernehmen** | Bewährt (100/100 in Audit D, 0/50 falsch in Welle 2 bzw. 0/100 gesamt). |
| **Kompakte Chargen (12–16 statt 88–100) + Leave-One-Anchor-Out** | **Übernehmen (verfeinert)** | Verhindert den nachgewiesenen Ermüdungsdrift von R2 (`ρ = −0,348` in Charge 6) und das Anker-Leck von F1 (36/46). |
| **Rein abziehendes Risiko-Feld (`N_risk` statt invertiertem `D`)** | **Übernehmen** | Löst die Wirkungslosigkeit von `D` (`β = 0,018` in F1, `−0,036` in R2). |
| **Unsicherheits-Ausweis (`scharf`/`mittel`/`unscharf`) & Versionierung** | **Übernehmen** | Keine Scheingenauigkeit; `v2.1` bleibt reproduzierbar archiviert. |
| **Lineare Einheitsformel `H_v4 = 0,3E+0,3F+0,2R+0,1T+0,1K−0,2N`** | **Verwerfen** | Staucht SD um 22–27 %, sperrt `[76, 100]`, drückt `Command Tower` auf 62 und `Sol Ring` auf 70, bläht `Savannah Lions` auf 36,5 auf und verzerrt `S2a`. |
| **Kleine Modellstufe (`Rater C`) im Hauptpanel** | **Verwerfen** | Schied bereits in v2 aus und verursachte in v4 Pilot A allein alle Reliabilitäts-Fehlschläge (46 % Klumpung, Anker-MAE 9,35, Lesefehler), ohne Familien-Diversität zu bringen. |
| **Pauschale Akzeptanz von `Counterspell F=25` / `Command Tower`-Abwertung (v4 E1)** | **Verwerfen** | Verfestigt Synergie-Tunnelblick; widerspricht elementarer 4P-Commander-Logik. |
| **Eigenes Kriterium `T` & Vanilla-Körperlinie `P2` in `E`** | **Verwerfen** | `T` ist die instabilste Achse (`ρ = 0,75` selbst bei A–B auf den 89 Nicht-Ankern) und tot für Länder; `P2` treibt S3-Kartenart-Schere und wertet funktionslose Beatsticks auf. |
| **Nachpatchen des Guides mit anker-nahen Mikro-Regeln (`P4` → Sol Ring T=25)** | **Verwerfen** | Overfitting an Pilot A + dokumentiertes Anker-Leck in S5. |
| **Kriterien-Profil (`K1–K5` + `N_risk`) mit neutralem Synergie-Nullpunkt `K3=0`** | **Anders machen** | Verhindert Bestrafung universeller Nicht-Kreatur-Staples und ermöglicht echte 0–100-Ausnutzung. |
| **Getrenntes Land- vs. Spell-Aggregationsprofil + harte Veto-Regeln** | **Anders machen** | Löst das Länder-T/K-Problem (`Command Tower` → 95–100) und kappt Anti-Synergien/Vanilla-Körper sauber ohne lineare Verzerrung. |
| **Starkes Cross-Family-Panel (A + B + X) + eigene Chargenzusammensetzung je Rater** | **Anders machen** | Macht Fremdfamilien-Prüfung vom späten Nachzügler zum Kernbaustein bereits im Pilot und trennt Chargeneffekte sauber. |
| **Anti-Kompressions-Gate `G1`, SD-standardisiertes `G3`, Dominanz-Paare `G7` & optionaler Paarvergleich im Grenzbereich** | **Anders machen** | Schützt gegen Schein-Reliabilität, prüft nutzungsfreie Konstruktvalidität und schärft die Deckbau-Spitze (50–85). |

---

## 4. Prüfer- und Gate-Bereitschaft (Schritt 4, Issue `#2108`)

Als unabhängiger Zweitgutachter und vorgesehener Fremdfamilien-Prüfer dokumentieren wir hiermit unsere vollständige Einsatzbereitschaft für den weiteren Ablauf auf `#2108` — unter strikter Achtung der Führungshoheit des Leads (keine Konkurrenz-Ausführung, kein eigener Vollauf, keine Änderungen am Studio-Datensatz) sowie unter **strikter Rollentrennung zwischen Gate-Prüf-Sitzung und blinden Rater-X-Instanzen**:

### 4.1 Konkreter Prüfablauf sobald der Lead den Pilot-Stand übergibt

1. **(a) Unabhängige Pilot-Bewertung (strikte Blindheits-Isolation, zweifach klar getrennt):**
   - **Zwingende Blindheitsregel (Rollentrennung):** Da diese Gutachter-Sitzung bereits historische Ratings (`F1`, `R2`, `G1`) und Rohausgaben von Pilot A gelesen hat, darf **diese Sitzung selbst niemals** als blinder `Rater X` agieren. Jeder blinde `Rater X`-Lauf erfolgt zwingend in **frischen, vollständig isolierten Instanzen der Fremd-Familie** (eine frische Instanz je Charge, ohne Vorkontext, ohne Zugriff auf frühere Ratings, Pilot-A-Ausgaben oder dieses Gutachten).
   - **Prüfung 1 — Protokollkonformer Fremdfamilien-Lauf (`Rater X` im v4-Schema):** Sobald ein v4-Pilot die Panel-Stufen P-A und P-B bestanden hat (oder der Lead für eine frische Ziehung wie Runde 1 die eingefrorenen X-Eingaben `v4_input_pilot_a_*_X.jsonl` freigibt), bewerten **frische, isolierte X-Instanzen** alle 100 Pilotkarten strikt blind nach dem geltenden `GUIDE_v4` und `output_schema_v4.json`, liefern die eingefrorenen Rohdateien mit SHA-256 vor Auswertung und erst anschließend berechnet die Prüfer-Sitzung unabhängig alle `X1`-Kennzahlen (Spearman, ICC(2,1), `|Δ| ≥ 15`, systematische Abweichungen nach Kartenklassen: Länder, Kreaturen, Nicht-Kreatur-Spells, FM1–FM3, Spitze, Mitte).
   - **Prüfung 2 — Unabhängige Methodik-Gegenprobe (unser K1–K5-Modell, klar als Prüf-Gutachten getrennt):** Auf derselben Pilot-Stichprobe bewerten ebenso **frische, isolierte Instanzen der Fremd-Familie** (vor dem Öffnen der Panel-Ausgaben!) zusätzlich nach unserem unkomprimierten K1–K5-Verfahren aus §3, um dem Owner und dem Lead transparent zu zeigen, wie stark die Rangfolge und die Spitzen-/Länder-Abstände zwischen `H_v4` und einem unkomprimierten Modell auseinanderlaufen.
2. **(b) Hartes Pilot- und Vollauf-Gate-Verdikt auf `#2108`:**
   - Vor jedem Übergang in den Vollauf prüfen wir sämtliche vorab festgelegten Schwellen (`S1, S2a, S2b, S3, S5, S6, S8, S9, K1, FM, R1`, im Vollauf zusätzlich `S7` und `X1`) **direkt aus den eingefrorenen Rohdateien** (nicht nur aus der Zusammenfassung des Leads) und geben ein explizites Gate-Verdikt als Kommentar auf `#2108` ab (`FREIGABE` / `FREIGABE MIT OFFENEN DISSENS-HINWEISEN AN OWNER` / **`BLOCKER`**).
   - **Verbindliche Blocker-Regel:** Ein Übergang in den Vollauf trotz einer verfehlten vorab festgelegten Schwelle, mit nachträglich gesenkter Schwelle, mit ungeprüfter Pflicht-Fehlermodusklasse ohne dokumentierte Abdeckung oder ohne dokumentierten Owner-Entscheid löst unmittelbar ein **`BLOCKER`-Verdikt** auf `#2108` aus.
3. **(c) Begründete Drittmeinung für den Schieds-Lauf:**
   - Bei Streitkarten (`max − min ≥ 15` zwischen den Läufen) liefern wir auf Anfrage über `#2108` eine strukturierte, kartentext- und regelzitierte Drittmeinung (klare Trennung zwischen belegbarem objektivem Text-/Regel-/Guide-Fehler und legitimem Ermessensdissens).

### 4.2 Aktuelle Vorab-Gate-Hinweise zu Anpassungsrunde 1 (Stand `main` @ `381e6cc7`)

Da Anpassungsrunde 1 des Leads (`#2117`, `#2118`, `#2108` Kommentar 4 vom 2026-12-05) zum Zeitpunkt dieses Gutachtens eingefroren bzw. gestartet ist, halten wir vier konkrete Vorab-Prüfpunkte für das kommende Gate-Verdikt fest:

1. **Unveränderte Formelkompression (`Dissens 1`):** Selbst wenn Runde 1 alle formalen v4-Gates bestehen sollte, bleibt `H_v4` auf `[0, ~75]` gestaucht (`Command Tower ≤ 65`, `Sol Ring ≤ 70`). Das Zweitgutachten wird dies im Gate-Kommentar ausdrücklich als **inhaltlichen Konstrukt-Dissens an den Owner** vor dem Vollauf benennen (kein stilles Durchwinken, auch bei formal grünem `S2a`!).
2. **Unveränderter Rater C im Panel (`Dissens 2`):** Sollte Runde 1 erneut primär an Rater C scheitern (während A und B bestehen), empfehlen wir vor Runde 2 ausdrücklich einen Owner-Entscheid zur **Streichung von C und Ersatz durch das starke Cross-Family-Panel (A + B + X)** statt einer weiteren Mikro-Regel-Aufblähung des Guides.
3. **FM2-Lücke in Runde 1 (`n = 0`):** Da alle 3 poolweiten FM2-Karten in Pilot A verbraucht wurden, prüft Runde 1 FM2 nicht. Nach Nachtrag 2 §3 muss dies im Bericht stehen; wir prüfen im Gate zusätzlich, ob `GUIDE_v4_r1.md` bei den 3 FM2-Karten keine Regression auslöst.
4. **Anker-Leck durch `P4` (`Sol Ring T = 25`):** Im Gate-Verdikt zu Runde 1 wird `S5` verbindlich **auch ohne die `Sol Ring T`-Zeile** nachgerechnet (wie in Nachtrag 2 §8 zugesagt).

---

## 5. Reproduzierbarkeit, Quellen und Evidenzklassen

- **Alle nachgerechneten Zahlen** stammen aus deterministischen Standardbibliothek-Auswertungen direkt auf den eingecheckten Dateien am Stand `main` @ `381e6cc766ac793d1575ad088ad8bbdc7070f24a`:
  - `data/research/collection_1655/{01_CARD_IDENTITY,05_INVENTORY_CURRENT}.csv` (`DIRECTLY_VERIFIED`)
  - `data/decks/chulane_current.txt`, `data/deck_guides/guides/chulane.md`, `docs/OWNER_DECK_FOCUS_CURRENT.md` (`DIRECTLY_VERIFIED` / `MODELED`)
  - `data/research/chulane_rubric_20261114/GUIDE.md`
  - `data/research/chulane_rubric_v2_20261118/{GUIDE_v2.md,PILOT_REPORT.md,calibration_plan.md,anchors.json,fullrun_ratings.jsonl,fulldrift_ratings.jsonl,pilot_ratings.jsonl,data/facts.jsonl}` (`DIRECTLY_VERIFIED`)
  - `data/research/chulane_rubric_v2_20261118/audit/{AUDIT_A_ratings.md,GUIDE_v2_2_delta_DRAFT.md,GUTACHTEN_C_gesamtrating.md,audit_A_flagged.jsonl,guide_v22_test_ratings.jsonl,guide_v22_test_sample.json,independent_rater_ratings.jsonl}` (`DIRECTLY_VERIFIED`)
  - `data/research/chulane_rubric_v2_20261118/second_run_20261122/rr_output_1..3.jsonl` und `second_run_full_20261122/{pooled.jsonl,rater/rr2_output_1..8.jsonl}` (`DIRECTLY_VERIFIED`)
  - `data/research/chulane_rubric_v4_20261204/{GUIDE_v4_r1.md,anchors_v4.md,pilot/pilot_a_inputs/v4_input_pilot_a_*_A.jsonl,pilot/pilot_a_run/raterdir/v4_output_*.jsonl}` (`DIRECTLY_VERIFIED`)
  - `docs/analysis-reports/{rating_full_second_run_20261122.md,rating_v4_phase1_bestand_20261204.md,rating_v4_phase1_bewertungsmodell_20261204.md,rating_v4_plan_20261204.md,rating_v4_plan_nachtrag0_20261205.md,rating_v4_plan_nachtrag1_20261205.md,rating_v4_plan_nachtrag2_20261205.md,rating_v4_pilot_a_bericht_20261205.md,rating_v4_round1_freeze_20261205.md}`
- **Klassifikation:** Alle Nachrechnungen der Bestands- und Pilot-A-Daten sind `DIRECTLY_VERIFIED` (auf eingecheckten Rohdaten); der Methodik-Entwurf (Kapitel 3) ist `MODELED` (Design-Vorschlag, dessen tatsächliche Bewährung erst ein Pilot belegen kann).
- **Ausgeschlossene Quellen:** Keine Nutzungs-/Beliebtheitsdateien (`edhrec_*`, `chulane_decklist_inclusion_*`, `topdeck_*`, `playgroup_*`), keine Preisdaten, keine Simulationsdaten wurden als Bewertungs-Input gelesen oder verwendet.
