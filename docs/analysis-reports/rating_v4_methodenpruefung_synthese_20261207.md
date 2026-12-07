# Methoden-Prüfung & Synthese: Kartenbewertung Rating v4 Final (Chulane, 922 Karten)

- **Stand:** 2026-12-07 | `Refs #2108`
- **Branch:** `methodenpruefung/rating-v4-synthese-20261207` (Basis: `origin/rating-v4/final-pilot-run` @ `bb557c6b`; eingefrorene Rating-Daten @ `0fd9dcff` / `7d34a780` **unverändert**)
- **Blindheits-Nachweis:** Die eigenständige Phase-1-Beurteilung, Rohdaten-Nachrechnung und Web-Recherche wurden **vor** dem Lesen von `#2108` und der Vor-Gutachten vom 2026-12-07 in [`rating_v4_synthese_notizen_20261207.md`](rating_v4_synthese_notizen_20261207.md) (Commit `14d1c264`) committet und gepusht. Erst in Phase 2 wurden alle `#2108`-Kommentare, das Vorgänger-Gutachten (`rating_v4_verdikt_20261207.md`), die v3-Recherche (`rating_v3_phaseB_recherche_20261123.md`), das Zweitgutachten (`#2119`) und Pilot `P-B` gegengeprüft und zur „Best-of-All-Worlds“-Festlegung zusammengeführt.
- **Keine Änderungen am Rating:** Keine eingefrorene Datei unter `data/` wurde verändert; keine Gate-Schwelle wurde geändert.
- **Evidenzklassen (`AGENTS.md` §4):** Vollzensus-Nachrechnungen aus Rohdaten = `DIRECTLY_VERIFIED`; Code-/Vertrags-/Guide-Analyse = `CODE_DERIVED`; Literatur = externe Quellen (nur mit arXiv-ID/DOI/URL); alle Stichproben sind im **Stichproben-Register (§8)** ausdrücklich ausgewiesen.

---

## 1. Verdikt (zuerst) & endgültige Festlegung

### Kurze Antwort auf die Leitfrage
1. **Ist der unveränderte `G_ref`-Einzelscore (`H = round(G_ref)`) die beste verfügbare Bewertungsmethode? — NEIN.**  
   Die feste v4-Formel erzeugt durch **Doppelbestrafung negativer Synergie (`0,80·K3`) und Risiken (`−0,18·N_risk`)** vermeidbare Magic-Commander-Fehlurteile (Board Wipes wie `Fumigate` landen bei `1,95` unter `Storm Crow = 9,55`; Game Changers `Farewell` `51,80` und `Narset, Parter of Veils` `42,25` fallen hinter `Preordain = 67,35` zurück; `60` Karten kleben bei `0,00`). Zudem ignoriert die kontextfreie Einzelzahl **Sub-Pakete** im realen Owner-Deck (Clue-/Token-Payoffs auf `0–14` gedrückt), und die Ganzzahl `0–100` täuscht an der eigentlichen Deckbau-Cut-Linie eine Präzision vor, die das Instrument nicht hat (`ICC = 0,447` auf Rängen 70–130).
2. **Sollte der eingefrorene 922-Karten-Rohdatensatz verworfen oder komplett neu gefahren werden? — NEIN, UNBEDINGT BEHALTEN.**  
   Als **Stufe-1-Triage-, Zerlegungs- und Erklärungsbasis** über 922 Karten ist Rating v4 Final handwerklich sehr stark und schlägt `v2.1` im spielbaren oberen Bereich dramatisch (`EDHREC B3 matched`: `0,616` vs. `0,483`; `Top 150`: `0,664` vs. `0,442`; `EDHREC B4 Top 150`: `0,651` vs. `0,377`). Alle `16/16` Dominanz-Paare **und** `27/27` zusätzliche Fachpaare (Stichprobe) sitzen in der richtigen Ordnung; `6.053/6.053` Regelzitate sind wörtlich; `76/80` (`95,0 %`) geprüfte Claims sind korrekt; brandneue/unterspielte Karten ohne EDHREC-Datenlage werden sauber erkannt und klassische EDHREC-Fallenkarten (`Reliquary Tower`, `Temple of the False God`) entlarvt. **Kein weiterer 922-Karten-Vollauf (kein „v5“).**
3. **Endgültige „Best-of-All-Worlds“-Festlegung (wie wir Magic-Commander-Karten ab sofort fest bewerten):**  
   Statt eines weiteren Rubrik-Neubaus (v1 → v2 → v2.1 → v3 → v4 → r1 → r2 → v4 Final) **frieren wir den 922er-v4-Rohdatensatz als dauerhafte Basis ein** und nutzen ein **4-Schichten-Verfahren**, das sofort ohne neuen Vollauf einsatzfähig ist (Stufe A) und nur bei Bedarf gezielt im Entscheidungsband geschärft wird (Stufe B):

| Schicht | Aufgabe im Commander-Deckbau | Konkrete Methode / Quelle | Aufwand |
|---|---|---|---|
| **Schicht 0 — Fakten** (`EXAKT`/`GEZÄHLT`) | Objektive Kartendaten, strikt getrennt von `URTEIL` | Oracle-Text, Rulings, hypergeometrische Castability, Rollen-Tags, Game-Changer-Status, Commander-Spellbook-Combos, Nutzungsanteile (`n/N`), Co-Occurrence-Duell (`card_duel.py`) | **0** (im Studio vorhanden) |
| **Schicht 1 — Grobtriage & Textverständnis** (`URTEIL`, alle 922 Karten) | 922 Karten von unspielbarem Füllmaterial (~700 Karten) trennen, neue/unterspielte Karten finden, Funktion & Regelinteraktionen erklären | **Vorhandene eingefrorene v4-Rohdaten behalten.** Eingefrorenen **13-Karten-Schiedslauf** abschließen. In der Studio-Anzeige: **Band (`S/A/B/C/D/F`) + 5er-Schritt-Wert** statt trügerischer 1-Punkt-Zahl; **Doppelbestrafung entfernen** (`G_hol`-Median nach Kriterien-Analyse als primäres Gesamturteil *oder* `G_nodbl = clip(G_core + 0,35·K3_sym, 0, 100)` mit separater Risiko-Spalte `N_risk`; `G_ref` transparent im Detail erhalten); **Länder & Board Wipes getrennt** betrachten; **Rauschgate `±8` Punkte** (`|Δ| < 10` = kein Rangunterschied). | **Sofort / minimal** (`0` neue Pool-Aufrufe; nur 2 Schieds-Gruppen) |
| **Schicht 2 — Sub-Paket- & Slot-Verfeinerung** (`URTEIL`, nur ~180–250 relevante Karten, *bei Bedarf*) | Echte Cut-/Swap-Entscheidungen im aktiven Deck (`Band C/B/A`, Ränge ~50–180) und faire Bewertung von Build-Around-Paketen | (a) **Paket-Markierung** (*Standalone vs. mit Sub-Paket*, z. B. Clue-/Token-Paket in `chulane_current.txt`), bei Bedarf kleines Kontext-Add-on (~20–40 Paketkarten). (b) **Rollen-interne Paarvergleiche / Best-Worst-Scaling (`PRePair`-Muster)** innerhalb derselben Rolle (`Removal`, `Land-Ramp`, `Draw`, `Mana-Dorks`, `Counterspells`, `Protection`, `Bounce`) unter Mitgabe der v4-Notizen + A/B-Positions-Swap + Bradley-Terry-Auswertung. Zweitfamilie als **Dissens-Detektor**, nicht blind 50/50 gemittelt. *(Kurzes Owner-Go wg. älterer v3-Auslegung einholen, s. §6.3.)* | **Klein** (~150–500 gezielte Vergleiche statt 424.581 Vollmatrix) |
| **Schicht 3 — Externe Erdung** (`MENSCH` + `SIMULIERT` R0–R3) | Prüfen, ob die Urteile zur realen Deckbau-Praxis und echten 4P-Partien passen | (a) **Kompakter Owner-Kalibrationscheck** (~30–40 Karten oder ~40 Slot-Paare im Cut-Band, ~15–20 Min. — *keine* überdimensionierte 180-Karten-Fremdstudie vor dem Studio-Einsatz!). (b) **XMage-Simulation (R0–R3)** für echte **Paket-/Deck-Revisionen** (z. B. Clue-Paket drin vs. raus, Ramp-Mix, Wipe-Anzahl), nicht für Einzelkarten-Ratings über 922 Karten. | **Gering / laufend im Studio** |

**Für neue Karten (Set-Releases):** Nur die neuen Karten (z. B. 10–30 Stück) **inkrementell** mit `GUIDE_v4_final.md` + 3–4 verdeckten Ankern nachbewerten — niemals den gesamten Pool neu starten.  
**Für künftige weitere Commander (falls je beauftragt):** Von Beginn an ein **kompaktes 3-Achsen-Schema + Risikoflag** (`Kernstärke im Slot & 4P`, `Commander-Synergie [-40..+40]`, `Boden ohne Commander`, plus separates `Risiko-Flag`, `Paket-Tag` und abschließendes `G_hol` in 5er-Schritten) statt 6 hochkollinearer Achsen — abgeleitet aus der PCA (`94,9 %` Varianz in 3 Komponenten).

### Entscheidungsmatrix der vier Handlungsoptionen

| Option | Beschreibung | Nutzen | Aufwand / Risiko | Empfehlung |
|---|---|---|---|---|
| **A — Unverändert übernehmen** | `v4 G_ref` (`H = round(G_ref)`) + 13er Schiedslauf 1:1 ins Studio | Schnell, formal präregistriert | Übernimmt vermeidbare Formel-Verzerrungen (`Fumigate = 2`, `60` Null-Karten, `Farewell = 52 < Preordain = 67`, Pseudo-Präzision) | Nur als Rückfalloption, falls jede nachträgliche Darstellungsänderung abgelehnt wird |
| **B — Rohdaten behalten + Anzeige/Aggregation reparieren** | Eingefrorenen v4-Pool behalten, 13er Schiedslauf abschließen; Band + `G_hol` (5er-Schritt) *oder* `G_nodbl` + separates `N_risk` primär zeigen (`G_ref` im Detail behalten); Paket-Tag für `chulane_current.txt`; Rauschgate `±8` | **Bestes Nutzen-Aufwand-Verhältnis:** behebt die größten MTG-Verzerrungen mit **0 neuen Pool-Aufrufen**, bewahrt volle Transparenz | Explorativer Wechsel weg von `G_ref` → muss als explizite Kalibrationsentscheidung (`v4.1`-Anzeige) dokumentiert werden | **EMPFOHLEN SOFORT (Schritt 1)** |
| **C — B + gezielter Hybrid im Entscheidungsband** | Option B + Owner-Mini-Check (30–40 Karten) + bei Bedarf rolleninterne `PRePair`/BWS-Vergleiche auf Shortlist (`n = 178–256`) + Kontext-Add-on (~20–40 Clue-/Paketkarten) + XMage für Paket-Täusche | Schließt zusätzlich lokale Cut-Linien-Unschärfe (`ICC 0,447 → hoch`) und Paket-Blindstelle | Moderater Zusatzaufwand; kurzes Owner-Go für Slot-Paarvergleiche | **EMPFOHLEN ALS ZIELARCHITEKTUR (Schritt 2, bedarfsgesteuert)** |
| **D — Neuer Vollauf „v5“ über alle 922 Karten** | Komplette Neubewertung (z. B. Voll-Pairwise oder 3 neue Familien × 922) | Marginal besser im unteren Müll-Bereich (~700 Karten, die nie ins Deck kommen) | Massiver Token-/Zeitaufwand, erneutes Drift-/Quota-Risiko, **verdrängt** echte XMage-Partien | **ABGELEHNT** |

---

## 2. Vorgesehener Zweck & MTG-Commander-Realität (`CODE_DERIVED`)

Laut `docs/OWNER_DECISIONS_STUDIO_20261118.md` (E6, E15 Q1, E19), `docs/STUDIO_CHARTA_V2.md`, `docs/OWNER_DECK_FOCUS_CURRENT.md` und `src/commander_lab/studio/understanding_field.py` ist „Kartenverständnis (Modellurteil)“ ausdrücklich:
- ein **additives, als `URTEIL` gekennzeichnetes Feld** (`kartenverstaendnis`) **nur für Chulane, Teller of Tales** (922 eigene Pool-Karten, **Bracket 3 / upgraded**, 4-Spieler-Tisch, keine Preise, kein Zukauf),
- **kein** Indexgewicht der Tierliste, **nicht** sortierbar in der Tierliste, **kein** Rang und **kein** Ersatz für objektive Nutzungsdaten oder XMage-Simulationen (R0–R3).

**Warum der MTG-Commander-Kontext über die richtige Methode entscheidet:**
1. **Kein allgemeines „Karten-Ranking“:** Ein 99-Karten-Commander-Deck ist ein **kombinatorisches System** mit festen Rollen-Budgets (~36 Länder, Ramp, Card Advantage/Engines, Spot Removal, Counterspells, 2–3 Board Wipes, Schutz, Win-Conditions), Manakurve und Farbanforderungen (hypergeometrische Castability). `Command Tower` (Land), `Swords to Plowshares` (1-Mana-Removal), `Farewell` (6-Mana-Wipe) und `Shrieking Drake` (1-Mana-Chulane-Bounce-Motor) **konkurrieren niemals um denselben Deckslot**.
2. **Kein 1v1, kein Turnier-Massendatensatz:** Anders als in Arena-Limited (wo 17Lands Millionen Spiele für `GIH WR` liefert) gibt es für Bracket-3-4P-Commander **keine** objektiven Karten-Gewinnraten aus der Außenwelt. EDHREC/Archidekt messen *Decklisten-Inklusion* (verzerrt durch Popularitäts-Feedbackschleifen, Precon-Überhänge, Budget und Cold-Start bei neuen Sets), nicht Spielstärke. Die einzige Spiel-Evidenz ist der eigene XMage-Simulator — dort lösen 5.400 Partien (eine Nacht) laut `STUDIO_CHARTA_V2.md` §2 ca. `±4,5 pp` je Karte bzw. `2–5 pp` im gepaarten Vergleich auf.
3. **Asymmetrische Verlustfunktion über die 922 Karten:** Ob `Storm Crow` `8` oder `14` Punkte bekommt, ist für das Deck **völlig egal** — beide fliegen sofort raus. Entscheidend sind (a) **keine guten/neuen Karten oder Paket-Payoffs fälschlich in den Müll werfen** (Recall in den oberen ~200 Karten) und (b) **saubere Trennschärfe innerhalb der Slots in der Cut-Zone (Ränge ~50–180)**.
4. **Bracket-3-Spielregeln (Stand Feb. 2026):** Bis zu `3` „Game Changers“ (53 Karten auf der Liste), starke Synergie, keine schnellen 2-Karten-Infinite-Combos in Zug 3 (`GUIDE_v4_final.md` setzt das bereits gut um; im 922er-Pool liegen genau `3` Game Changers: `Crop Rotation`, `Farewell`, `Narset, Parter of Veils`).

---

## 3. Vollständige Rohdaten-Nachrechnung & Stärken des v4-Datensatzes (`DIRECTLY_VERIFIED`)

Aus den eingefrorenen Rohdateien wurden alle `174` Vollauf-Dateien (`922 × 3 = 2.766` Einzelurteile), alle `18` Retest-Dateien (`93 × 3 = 279` Einzelurteile) und zusätzlich alle `18` Pilot-`P-B`-Dateien (`84 × 3 = 252` Einzelurteile) unabhängig neu eingelesen und gegen `result_fullrun.json`, `anchors_v4_final.json`, `dominance_pairs_v4_final.json`, `data/decks/chulane_current.txt`, `data/research/chulane_decklist_inclusion_20261112.csv` (`15.038` Zeilen) und `v2.1/pooled.jsonl` (`922` Karten) geprüft.

- **Rechnerische Integrität:** `0/922` Abweichungen zwischen selbst berechneter `calc_g_ref` aus Kriterien-Medianen und `result_fullrun.json::G_ref`. Global: Mittel `28,49`, Median `22,20`, `SD = 23,60` (Stichprobe; Population `23,585`; Nicht-Anker `n = 906`: `22,847`), Min `0,0`, Max `100,0` (Nicht-Anker Max `97,40`: `Tireless Provisioner`).
- **Stabile Panel-Aggregation im Kern:** Median-of-`G_ref` vs. `G_ref`-of-Medians: mittlere Differenz `0,477` (max `4,900`, `43` Karten `> 2` Pkt); Mean-of-`G_ref` vs. `G_ref`-of-Medians: `0,810` (max `4,050`, `0` Karten `> 5` Pkt).
- **Bandverteilung (`H = round(G_ref)` vs. `G_hol`-Median, `n = 922`):**
  - `S (90–100)`: `9` (`G_ref` ungerundet: `8`) vs. `5` (`G_hol`)
  - `A (75–89)`: `36` vs. `36`
  - `B (60–74)`: `63` (`62`) vs. `66`
  - `C (45–59)`: `123` (`121`) vs. `114`
  - `D (25–44)`: `202` vs. `267`
  - **`F (0–24)`: `489` (`53,0 %`; ungerundet `493` = `53,5 %`) vs. `434` (`47,1 %`)** — über die Hälfte des Pools ist klares Füllmaterial.
- **Massiver Fortschritt gegenüber `v2.1` im spielbaren oberen Bereich** (Spearman gegen externe Decklisten-Inklusion, nur Proxy, keine Siegquote):
  - `EDHREC B3 all (n = 922, miss = 0)`: `v4 G_ref = 0,6483` (`v4 G_hol = 0,6962`) vs. `v2.1 H_pooled = 0,6095` (`Δ = +0,0388`, `v2.1 H_R2 = 0,6597`, `v2.1 H_F1 = 0,5001`).
  - `EDHREC B3 matched (n = 414)`: `v4 G_ref = 0,6159` (`v4 G_hol = 0,6608`) vs. `v2.1 H_pooled = 0,4825` (**`+0,1334`** / **`+0,1783`**).
  - `EDHREC B3 matched ∩ Top 150 (n = 146)`: `v4 G_ref = 0,6640` (`v4 G_hol = 0,7068`) vs. `v2.1 H_pooled = 0,4422` (**`+0,2218`** / **`+0,2646`**).
  - `EDHREC B4 matched ∩ Top 150 (n = 134)`: `v4 G_ref = 0,6506` (`v4 G_hol = 0,6997`) vs. `v2.1 H_pooled = 0,3773` (**`+0,2733`** / **`+0,3224`**).
- **Hervorragende Ordnung innerhalb funktionaler Rollen (Stichprobe: 27 zusätzliche Fach-/Strictly-Better-Paare neben den 16 Dominanz-Paaren):** **`27/27` (`100 %`) korrekt geordnet** auf `G_ref` (und `24 strict + 3 ties + 0 inversionen` auf `G_hol`), u. a. `Swords to Plowshares (95,70) > Path to Exile (88,65)`, `Shrieking Drake (100,00) > Whitemane Lion (95,20) > Kor Skyfisher (89,65)`, `Sol Ring (98,10) > Arcane Signet (86,35) > Talisman (70,20–72,45) > Signet (65,20) > Mind Stone (64,45)`, `Nature's Lore (83,85) > Farseek (76,70)`, `Fabled Passage (76,15) > Escape Tunnel (51,45) > Evolving Wilds (48,95)`, `Temple of * (40,55) > Tranquil Cove (34,80) > Azorius Guildgate (28,80)`, `Dovin's Veto (78,80) > Negate (72,20)`, `Preordain (67,35) > Consider (51,85) > Opt (45,60)`, `Loran of the Third Path (80,40) > Reclamation Sage (71,05)`.
- **Echter Commander-Mehrwert gegenüber EDHREC (Cold-Start & Fallenkarten):**
  - Entlarvt überrepräsentierte Budget-/Precon-Fallen auf EDHREC B3: `Reliquary Tower` (`55,5 %` Share → `G_ref = 36,65`, `G_hol = 40`), `Temple of the False God` (`12,8 %` → `19,70` / `35`), `Myriad Landscape` (`7,4 %` → `34,25` / `40`), `Seaside Citadel` (`37,2 %` → `54,20` / `55`), `Solemn Simulacrum` (`8,6 %` → `54,30` / `45`).
  - Findet starke unterspielte & brandneue Karten ohne Nutzungsdaten: `Slip Out the Back` (`74,45`, EDHREC `0,53 %`), `Wash Away` (`73,65`, `0,93 %`), `Loot, the Nexus` (`73,20`, `0,13 %`), `Springleaf Drum` (`72,40`, `0,66 %`), `Walking Atlas` (`72,00`, `0,66 %`), `Teyo, Lightshield Expert` (`71,40`, **nicht in EDHREC B3**), `Resculpt` (`70,65`, `0,53 %`), `Relic of Legends` (`68,55`, `0,93 %`), `Pest Infestation` (`67,05`, `0,26 %`).
- **Nachvollziehbarkeit & Zitat-Disziplin:** `6.053/6.053` Regelzitate wörtlich gematcht (`G10`); im 80er-Claim-Audit (Stichprobe) `76/80 = 95,0 %` korrekt (Wilson-95-%-KI `[87,8 %, 98,0 %]`).

---

## 4. Acht nachgewiesene Schwächen (mit eigenen Nachrechnungen)

### 4.1 Formel-Doppelbestrafung in `G_ref` (`DIRECTLY_VERIFIED`, wichtigster technischer Befund)
In `calc_g_ref` fließen negative Synergie (`0,80·K3` für `K3 < 0`, bis `−32`) **und** Risiko (`−0,18·N_risk`, bis `−18`) additiv als Doppelabzug ein, obwohl Manakosten, Farbpips, getappter Eintritt, Symmetrie und Deck-Reibung bereits `K2`, `K3` und `K4` senken. Die schrittweise Ablation gegen **alle fünf** externen Nutzungs-Proxys (Spearman `ρ`) zeigt einen monotonen Abfall von `core` / `G_hol` hin zu `G_ref`:

| Variante (auf eingefrorenen v4-Rohdaten) | EDHREC B3 all (`n=922`) | EDHREC B3 mat (`n=414`) | EDHREC B4 mat (`n=323`) | Archidekt B3 mat (`n=302`) | Archidekt B4 mat (`n=244`) |
|---|---:|---:|---:|---:|---:|
| **`v4 G_hol` (freies Band nach Analyse)** | **`0,6962`** | **`0,6608`** | **`0,6651`** | **`0,5983`** | **`0,6835`** |
| `core` (nur `K1,K2,K4,K5`) | `0,6872` | `0,6413` | `0,6645` | `0,5925` | `0,6666` |
| `core + 0,45·K3_pos` | `0,6906` | `0,6418` | `0,6501` | `0,5798` | `0,6573` |
| `core + 0,45·K3_sym` | `0,6751` | `0,6399` | `0,6453` | `0,5762` | `0,6556` |
| `core + asym_K3` (`0,45 / 0,80`) | `0,6624` | `0,6374` | `0,6415` | `0,5728` | `0,6534` |
| `core − 0,18·N_risk` | `0,6679` | `0,6144` | `0,6405` | `0,5572` | `0,6422` |
| **`v4 G_ref` (veröffentlichtes `H`)** | **`0,6483`** | **`0,6159`** | **`0,6273`** | **`0,5513`** | **`0,6387`** |
| `−N_risk` allein | `0,0277` | `0,0067` | `0,1233` | `0,0206` | `0,1415` |

*(Hinweis: Nutzung ist nur Popularitäts-Proxy, keine Gewinnrate; der Befund zeigt sich aber zusätzlich in **jeder** Kartenart einzeln — Kreatur `0,676 vs. 0,650`, Nicht-Kreatur `0,695 vs. 0,668`, Land `0,781 vs. 0,767` — **und** in **beiden unabhängigen Modellfamilien** auf Pilot `P-B`, `n = 84`: Vollauf-Panel `G_hol 0,7508 vs. G_ref 0,6902`, Fremdfamilie `P-B R3` `G_hol 0,6564 vs. G_ref 0,5948`!)*

**Der schlagendste Beleg in den Rohdaten selbst (ohne jeden externen Proxy):**  
Unter den `54` Karten mit `|G_hol − G_ref| > 12` liegen `51` Karten bei `G_hol > G_ref + 12` und nur `3` bei `G_hol < G_ref − 12`. **Exakt `51/51` (`100,0 %`!) der Fälle mit `G_hol > G_ref + 12` haben `K3 < 0`** (Mittel `K3 = −13,7`, `N_risk = 46,7`)! Umgekehrt haben die `16` Fälle mit `G_hol ≤ G_ref − 10` ein mittleres `N_risk` von nur **`9,4`** (`12/16` mit `N_risk ≤ 10`).

**Konkrete MTG-Commander-Schadbilder durch `G_ref`:**
- **Board Wipes werden vernichtet** — obwohl `GUIDE_v4_final.md` selbst **`2 board wipes`** im Referenzdeck vorsieht: `Fumigate = 1,95` (`K1=55, K3=−35, N=85, G_hol=30` — **schlechter als `Storm Crow = 9,55`!**), `Winds of Rath = 0,00` (`G_hol=20`), `Slash the Ranks = 9,00` (`G_hol=35`), `Farewell = 51,80` (`G_hol=65`, Game Changer!). In **jeder** geprüften Gewichtsvariante trägt `Fumigate` den größten Rangsprung (`248` bis `649` Plätze!).
- **Symmetrische Value-Engines & Game Changers abgestraft:** `Selvala, Explorer Returned = 38,65` (`G_hol=55`, `N=70`), `Narset, Parter of Veils = 42,25` (`G_hol=55`, `N=50`, Game Changer — hinter `Opt = 45,60`!), `Kederekt Leviathan = 17,55` (`G_hol=35`, `N=65`).
- **Risikoarme 1-für-1-Spruchkarten & Synergie-Spitze aufgebläht:** `Preordain = 67,35` (`G_hol=55`) schlägt `Farewell` (`51,80`) und `Rampaging Baloths` (`57,10`); `Naturalize = 52,10` (`G_hol=40`), `Consider = 51,85` (`G_hol=40`), `Unsummon = 51,10` (`G_hol=40`); `Tireless Provisioner = 97,40` (`G_hol=85` — klebt praktisch an `Sol Ring = 98,10`!).
- **Massiver Boden-Stau (Clipping):** **`60` Karten (`6,5 %`) landen bei exakt `G_ref = 0,00`** (`unclipped min = −46,40`), wodurch unspielbare Fehlfarben-Länder (`Rocky Tar Pit`) mit spielbaren Wipes/Paket-Karten (`Winds of Rath`, `Mechanized Production`, `Tangletrove Kelp`, `Shimmer Dragon`, `Rites of Flourishing`, `Stormtide Leviathan`) zusammenfallen. Auf `G_hol` liegen nur **`2` Karten** bei `0` (`Rocky Tar Pit`, `Full Moon's Rise`).
- **Deterministische Vetos `V1`/`V2` lösen `0`-mal aus**, weil die Doppelstrafe und Guide-Caps bereits härter greifen.

### 4.2 Kontextfreie Einzelzahl vs. MTG-Commander-Subpakete & Deck-Architektur (`DIRECTLY_VERIFIED`)
- **Aktives Owner-Deck (`data/decks/chulane_current.txt`, 77 gematchte Nicht-Standard-Karten):** Laut `OWNER_DECK_FOCUS_CURRENT.md` besitzt das Deck ein explizites **Clue-/Token-Paket** (`Lonis`, `Tireless Tracker`, `Tireless Provisioner`, …). Regel A2 blendet dieses Sub-Paket pauschal aus und straft dessen Payoffs auf `0–25` ab: `Tangletrove Kelp = 0,00`, `Mechanized Production = 0,00`, `Shimmer Dragon = 0,00`, `Tezzeret, Betrayer of Flesh = 3,05`, `Erdwal Illuminator = 8,30`, `Academy Manufactor = 13,85`, `Adrix and Nev, Twincasters = 25,20`. *(Fairer Hinweis: Für ein generisches Chulane-Deck ohne Clue-Paket sind niedrige Standalone-Werte sogar plausibel — der Fehler ist das Fehlen einer zweiten Markierung „Paket-abhängig / Kontext-Wert“, nicht das Standalone-Urteil an sich! Zum Vergleich: `Priest of Titania` erhielt `84,15`, weil Chulane nativ `9` Elfen im aktuellen Deck plus Gegner-Elfen hat.)*
- **Top-79-Nichtstandard-Karten nach `G_ref` ergeben kein spielbares Deck:** `10` Länder (Referenz: `16`), `34` Kreaturen (`41`), `35` Nicht-Kreaturen (`22`), **`0` Board Wipes** (`2`), **`1` Token/Payoff** (`6`), aber **`29` Ramp-Karten** (`13` Land-Ramp + `8` Rocks + `8` Dorks; Referenz: `19`). Ein einziger globaler Skalar darf nicht als Top-99-Deckliste missverstanden werden.

### 4.3 Schein-Orthogonalität / Kollinearität (`DIRECTLY_VERIFIED`)
Weil alle 6 Kriterien im **selben** Durchlauf vergeben werden, korrelieren `K1, K2, K4, K5` paarweise extrem hoch (`Pearson r = 0,824–0,945`; `Spearman ρ = 0,863–0,955`; `K5` vs. `G_hol`: `r = 0,981`). Eine standardisierte PCA auf `n = 922` ergibt:
- Über `(K1, K2, K4, K5)`: **PC1 erklärt `91,5 %`** der Varianz (`λ = [3,661; 0,212; 0,092; 0,035]`).
- Über alle 6 Kriterien: **PC1 = `67,7 %`, PC2 = `16,6 %`, PC3 = `10,6 %`** (`94,9 %` in 3 Komponenten; in den `Top 200`: `47,9 % / 26,9 % / 13,3 %`).

In MCDA (S29, S30) weist das darauf hin, dass effektiv ~**3 Dimensionen** gemessen werden (allgemeine Kartenstärke, Commander-Synergie `K3`, Risiko/Downside `N_risk`). *(Einschränkung: Echte MTG-Kartenstärke korreliert auch objektiv mit Effizienz und Peer-Stellung — Korrelation allein beweist keinen reinen Halo, aber die 4 Kerngewichte `0,30/0,25/0,20/0,25` sind deshalb praktisch austauschbar: Gleichgewichtung ändert `G_ref` im Mittel um nur `0,54` Punkte.)*

### 4.4 Range-Restriction & Pseudo-Präzision an der Cut-Linie (`DIRECTLY_VERIFIED`)
Weil `53,0 %` (`489/922`) im F-Band und `74,9 %` (`691/922`) unter `45` liegen, treibt die enorme Pool-Varianz (`SD = 23,60`) den globalen `ICC(2,1)` auf `0,984` (`0,9823` Nicht-Anker). **In den tatsächlich umkämpften Deckbau-Zonen fällt die lokale Reliabilität stark ab** *(deskriptiv bei Konditionierung auf Panelband; Range Restriction, kein formales Gate-Versagen)*:

| Teilmenge | `n` | Panel-`SD` | `ICC(2,1)` | Mittl. Spearman `ρ` | Paar-MAD | Mittl. Spannweite |
|---|---:|---:|---:|---:|---:|---:|
| Alle Karten | `922` | `23,60` | `0,984` | `0,976` | `3,09` | `4,63` |
| `G_ref ≥ 45` (`C+B+A+S`) | `227` | `13,27` | `0,935` | `0,906` | `3,65` | `5,48` |
| `Top 150` | `150` | `11,56` | `0,925` | `0,901` | `3,48` | `5,22` |
| `Band B (60–74)` | `62` | `4,47` | **`0,574`** | `0,580` | `3,92` | `5,88` |
| `Band C (45–59)` | `121` | `4,11` | **`0,489`** | `0,562` | `4,00` | `6,00` |
| `Ränge 50–150` | `101` | `6,15` | `0,726` | `0,731` | `4,06` | `6,09` |
| **`Ränge 70–130` (enge Cut-Linie)** | `61` | `4,07` | **`0,447`** | **`0,494`** | **`4,48`** | **`6,72`** |

Auf `Ränge 50–150` (`n = 97` gematcht in EDHREC B3) sinkt auch die Korrelation mit EDHREC B3 auf `G_ref ρ = 0,3289` (`G_hol = 0,4132`, `K1 = 0,4710`). Im Retest (`n = 93`) gilt global `ρ = 0,9816` (`τ_b = 0,8996`), für `G_ref ≥ 50` (`n = 19`, kleine Stichprobe) `ρ = 0,8509` (`τ_b = 0,7427`). Dazu kommt **Pseudo-Präzision**: In den Top 150 teilen sich bis zu `11` Karten denselben `H`-Wert (`H = 57`: 11 Karten; `H = 56`: 9 Karten), obwohl funktionale Zwillinge wie `Llanowar Elves` (`90,40`) und `Elvish Mystic` (`88,90`) eine scheinbare `1,5`-Punkte-Differenz zeigen.

### 4.5 Pilot `P-B R3` vs. Vollauf „Familie B“ — reale Fremdfamilien-Streuung doppelt so hoch! (`DIRECTLY_VERIFIED` / `UNKNOWN`)
Ein zentraler neuer Befund durch direkte Nachrechnung der eingefrorenen **Pilot-`P-B`-Rohdateien (`n = 84`)** gegen den Vollauf:

| Vergleich | `n` | Paar-MAD | Versatz (`B − A`) | Sprünge `≥ 15` | Max `|Δ|` | `mean_reason` (Zeichen) |
|---|---:|---:|---:|---:|---:|---:|
| Vollauf `R1 ↔ R2` (beide „Fam. A“) | `922` | `3,14` | `−0,11` | `5` (`0,54 %`) | `18,50` | `313` / `314` |
| Vollauf `R1 ↔ R3:1–23` („Fam. A“) | `368` | `3,00` | `+0,06` | `0` (`0,00 %`) | `13,00` | `313` / `307` |
| Vollauf `R1 ↔ R3:24–58` (dekl. „Fam. B“) | `554` | **`3,01`** | `−0,31` | `3` (`0,54 %`) | `16,35` | `313` / `284–299` |
| Pilot `P-B R1 ↔ R2` („Fam. A“) | `84` | `3,17` | `−0,94` | `1` (`1,19 %`) | `15,00` | `339` / `377` |
| **Pilot `P-B R1 ↔ R3` (nachweislich andere Fam.!)** | `84` | **`6,85`** | `+0,92` | **`8` (`9,52 %`)** | **`31,90`** | `339` / **`191`** |
| **Pilot `P-B R2 ↔ R3` (andere Fam.!)** | `84` | **`6,51`** | `+1,87` | **`4` (`4,76 %`)** | `24,00` | `377` / **`191`** |
| `P-B R3` vs. Vollauf `R3:24–58` (dekl. „Fam. B“) | `50` | **`6,35`** | — | **`3` (`6,00 %`)** | — | **`191`** vs. **`284–299`** |
| `P-B R1` vs. Vollauf `R3:24–58` (dekl. „Fam. B“) | `50` | **`3,43`** | — | **`0` (`0,00 %`)** | — | `339` vs. `284–299` |

**Zwei wichtige Schlüsse (strikt nach `AGENTS.md` §4, ohne Überinterpretation):**
1. **Streuung zwischen wirklich verschiedenen Modellfamilien:** Auf diesem exakten Guide (`GUIDE_v4_final.md`) liegt die reale Fremdfamilien-MAD (`P-B R3`, `n = 84`) bei **`6,1–6,8` Punkten** (Kriterien-MAD: `K5 = 7,86`, `K2 = 6,76`, `K1 = 5,86`, `N_risk`-Versatz `−4,35`; größte Einzeldifferenzen gegen den Vollauf-Median: `Sungrass Prairie 17,30 vs. 44,95`, `Durnan 38,35 vs. 59,20`, `Nature's Claim 63,70 vs. 81,95`, `Walking Atlas 55,40 vs. 72,00`). Das rechtfertigt unmittelbar ein **Rauschgate von `±8` Punkten** (`|Δ| < 10` = kein Rangunterschied).
2. **Warnung zur Familien-Klassifikation in Welle 13–17 (`UNKNOWN`):** Während in Welle 10 (`#2108` Kommentar `7465918180`) die übernommene Übergabe-Formulierung „Familienwechsel“ explizit als bloßer Sitzungswechsel derselben Familie korrigiert wurde, deklarierte Welle 13 (`7466548165`) einen „Familienwechsel“, ohne dass sich numerisch (`MAD = 3,01`) oder stilometrisch (`mean_reason = 284–299` vs. `307–315` Zeichen, `mean_claims = 1,96–2,05` vs. `2,08–2,31`) ein Abstand vergleichbar zu `P-B R3` (`MAD = 6,35`, `191` Zeichen, `1,73` Claims) zeigt. Ob Welle 13–17 eine *dritte*, `Fam. A` sehr ähnliche Modellfamilie war oder ein Sitzungswechsel derselben Familie, bleibt aus den eingefrorenen Daten **`UNKNOWN`**. Der Vollauf darf daher **nicht** als Beleg dafür gelten, dass beliebige Fremdfamilien nur `±3` Punkte streuen.
3. **Warnung gegen blindes 50/50-Mitteln mit einer schwächeren Zweitfamilie:** Auf Pilot `P-B` (`n = 84`) korreliert `FR_panel` mit EDHREC B3 bei `0,6902` (`matched n=56`: `0,5032`), `P-B R3` bei `0,5948` (`0,4296`) und der **50/50-Mix nur bei `0,6500` (`0,4569`)** (analog zu `N11`/`arXiv:2605.29800`). Besser: eine Zweitfamilie als **Dissens-Prüfer** einsetzen (`|Δ| ≥ 15` markieren und prüfen), statt ungewichtetes Mitteln!

### 4.6 Deskriptives Anker-Spiegeln & Konsens-Illusion (`CODE_DERIVED` + Literatur)
- `GUIDE_v4_final.md` enthält zwar vorbildlich **`0` Pool-Kartennamen** (`G6` Name-Leak-Check bestanden), beschreibt aber viele der 16 „verdeckten“ Anker mechanisch nahezu eindeutig (z. B. `unconditional untapped land producing all three deck colours` → `Command Tower`; `net-positive 1-mana rock producing 2 mana` → `Sol Ring`; `1-mana unconditional instant exile` → `Swords to Plowshares`; `always-tapped dual + 1 life` → `Tranquil Cove`; `only taps one opponent's creatures for one turn` → `Sleep`; `prevents casting multiple spells per turn` → `Rule of Law`; `1-mana self-bounce loop creature` → `Shrieking Drake`). `G6` (`MAE = 2,97`) belegt daher **Instruktionstreue**, keine unabhängige externe Validität.
- Neuere Forschung (`N9`/`arXiv:2603.11027`: `105.600` Instanzen) zeigt, dass allein eine geteilte Rubrik-Struktur `62 %` der Inter-Judge-Einigkeit erzeugt und **gute Items am inkonsistentesten bewertet werden**; `N11`/`arXiv:2605.29800` zeigt, dass `9` Frontier-Modelle aus `7` Familien wegen korrelierter Fehler nur **~2 effektive unabhängige Stimmen** liefern. Und `N12`/`arXiv:2610.24971` zeigt, dass wiederholte Modell-Selbstrevision einer Rubrik die Rubrik weg von externen Labels driftet — genau das Risiko weiterer reiner LLM-Rubrikrunden ohne menschliche/Engine-Erdung!

### 4.7 Chargen-Kontrasteffekt, Positionsdrift & Textlängen-Check (`DIRECTLY_VERIFIED`)
Entgegen Regel 2 („niemals innerhalb der Charge vergleichen“) zeigen `R1` und `R2` einen statistisch hochsignifikanten **negativen Kontrasteffekt** (Regression von `rater_G_ref − Mittel der anderen beiden` auf das Leave-one-out-Chargenmittel aus den *anderen beiden* Ratern, ohne Zirkularität):
- `R1`: **`−0,721` Pkt je `+10` Pkt Chargen-Mittel (`t = −3,54`, `r = −0,116`)**
- `R2`: **`−1,159` Pkt je `+10` Pkt Chargen-Mittel (`t = −6,12`, `r = −0,198`)**
- `R3`: `−0,047` Pkt (`t = −0,24`; `1–23`: `+0,082`, `t = +0,32`; `24–58`: `−0,271`, `t = −0,89`)

Positionsdrift innerhalb der 15–16er-Charge: `R3` steigt leicht nach hinten (`+0,584`/10 Pos., `t = 3,09` gegen Panel; `+0,924`/10 Pos., `t = 3,55` gegen Rest-Mittel; getrieben durch `R3:1–23` `+1,370`, `t = +3,46`; `R3:24–58` `+0,617`, `t = +1,79`). Beide Effekte sind absolut klein (~`0,5–1,2` Pkt durch 3 zufällige Chargen gedämpft), belegen aber, dass `15–16` Karten im selben Prompt nicht strikt unabhängig bewertet werden.  
**Oracle-Textlängen-Check (neu, `n = 922`):** Schwache Korrelation mit Scores (`G_ref: ρ = +0,093`, `G_hol: +0,174`, `N_risk: +0,177`), aber klare Korrelation mit Rater-Spannweite (`ρ = +0,238` — komplexere Karten streuen stärker).

### 4.8 Regelclaim-Restfehler im Konsensbereich & offener Schiedslauf (`DIRECTLY_VERIFIED`)
- Im 80er-Claim-Audit (Stichprobe) waren `2/80 = 2,50 %` faktisch falsch (**Wilson-95-%-KI `[0,69 %, 8,66 %]`**; inkl. `2` unpräziser: `4/80 = 5,00 %`, KI `[1,96 %, 12,16 %]`): `Refute` (`span = 4,40`) und `Spirit Mantle` (`span = 6,75`). **Beide Fehler lagen mitten im „scharf“-Konsensbereich (`span < 10`)!** Beide lagen zudem in den als „Fam. B“ geführten Chargen (`2/14 = 14,3 %`, KI `[4,0 %, 39,9 %]` vs. `0/66 = 0,0 %`, KI `[0,0 %, 5,5 %]`; kleine Stichprobe, kein endgültiger Schluss).
- Der blinde Schiedslauf (`13` Karten: `11` mit `spannweite_pre ≥ 15` + `Refute` + `Spirit Mantle`) liegt seit Commit `0fd9dcff` als Eingaben-Freeze vor, ist aber noch **nicht** ausgeführt.

---

## 5. Vergleich der Bewertungsverfahren (Theorie + eigene Daten)

### 5.1 Prinzipielle Aggregations-Alternativen auf den *vorhandenen* v4-Rohdaten (`0` neue Aufrufe, explorativ!)

| Aggregation | `SD` | `= 0` | `= 100` | `ICC(2,1)` | Retest `ICC` (`j≥15`) | Anker `MAE` (max) | Dom.-Inv. | Twin max | B3 all (`n=922`) | B3 mat (`n=414`) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`G_ref` (aktuell, präreg.)** | `23,60` | **`60`** | `2` | `0,9836` | `0,9892` (`0`) | `2,97` (`10,0`) | `0` | `5,4` | `0,6483` | `0,6159` |
| **`G_hol` (5er-Schritt nach Analyse)** | `20,60` | **`2`** | `2` | `0,9792` | `0,9873` (`1`*) | `3,53` (**`8,05`**) | `0` | **`5,0`** | **`0,6962`** | **`0,6608`** |
| **`G_nodbl` (`core + 0,35·K3`, `N` sep.)** | `22,37` | `7` | `1` | **`0,9850`** | **`0,9914`** (`0`) | `4,18` | `0` | `6,2` | `0,6788` | `0,6418` |
| `G_core_eq` (ohne `K3`/`N_risk`) | `20,49` | `2` | `1` | `0,9853` | `0,9922` (`0`) | `5,21` | `0` | `6,2` | `0,6854` | `0,6428` |
| `0,5·(G_ref + G_hol)` | `21,95` | `2` | `1` | `0,9842` | `0,9903` (`0`) | **`2,86`** | `0` | `5,2` | `0,6747` | `0,6386` |

*\*Der einzige Retest-Sprung `≥ 15` bei `G_hol` ist `Flickering Hound` (`60 → 45`, `1/93 = 1,08 %`, weiter weit unter `G4 ≤ 3,0 %`); `G_hol`-Retest-MAD ist mit **`1,72`** sogar niedriger als bei `G_ref` (`2,45`). `G_hol` besteht auch `G1` (`SD_non_anchor = 19,81`), `G2` (`ICC_non_anchor = 0,9773`), `G3` (`0,99 %` Paar-Sprünge `≥ 15`), `G6`, `G7` (`0` FM1-Verstöße, `0` Dominanz-Inversionen/Gleichstände), `G9` (`Brazen Borrower = 65`) und `G11`.*

**Konkrete MTG-Kartenbeispiele über die 5 Aggregationen (`DIRECTLY_VERIFIED`):**

| Karte | Rolle / Besonderheit | `G_ref` | **`G_hol`** | **`G_nodbl`** | `CoreEq` | `N_risk` |
|---|---|---:|---:|---:|---:|---:|
| `Command Tower` | 3-Farben-Land (S) | `100,0` | `100` | `100,0` | `100,0` | `0` |
| `Sol Ring` | Fast Mana (S) | `98,1` | `100` | `99,0` | `98,8` | `5` |
| `Shrieking Drake` | 1-Mana-Bounce-Motor (S) | `100,0` | `95` | `98,8` | `82,5` | `15` |
| `Tireless Provisioner` | Landfall-Engine | **`97,4`** | **`85`** | `97,5` | `85,0` | `20` |
| `Swords to Plowshares` | 1-Mana-Exil (S) | `95,7` | `95` | `97,5` | `97,5` | `10` |
| `Whitemane Lion` | 2-Mana-Flash-Bounce | **`95,2`** | **`85`** | `93,5` | `80,0` | `10` |
| `Farewell` | **Game Changer / Board Wipe** | **`51,8`** | **`65`** | **`70,2`** | `75,0` | `65` |
| `Fumigate` | **Board Wipe (im Deck!)** | **`2,0`** | **`30`** | **`33,0`** | `45,0` | `85` |
| `Winds of Rath` | Board Wipe | **`0,0`** | **`20`** | **`24,0`** | `36,2` | `85` |
| `Selvala, Explorer Returned` | Symm. Ramp/Draw-Kreatur | **`38,6`** | **`55`** | **`53,5`** | `55,0` | `70` |
| `Narset, Parter of Veils` | **Game Changer / Draw-Lock** | **`42,2`** | **`55`** | **`55,8`** | `58,8` | `50` |
| `Preordain` | 1-Mana-Cantrip (`N=5`) | **`67,3`** | **`55`** | `68,2` | `70,0` | `5` |
| `Unsummon` | 1-Mana-Bounce (`N=5`) | **`51,1`** | **`40`** | `51,0` | `48,8` | `5` |
| `Naturalize` | 2-Mana-Disenchant (`N=5`) | **`52,1`** | **`40`** | `53,0` | `53,8` | `5` |
| `Academy Manufactor` | **Clue-Subpaket (im Deck!)** | `13,9` | `30` | `23,8` | `26,2` | `30` |
| `Tangletrove Kelp` | **Clue-Finisher (im Deck!)** | `0,0` | `15` | `7,8` | `11,2` | `55` |
| `Reliquary Tower` | EDHREC-55,5-%-Falle | `36,6` | `40` | `44,2` | `42,5` | `45` |
| `Storm Crow` | Funktionsloser 1/2-Flieger | `9,6` | `10` | `12,2` | `12,5` | `15` |
| `Rule of Law` | Harte Anti-Synergie | `0,0` | `5` | `0,0` | `8,8` | `90` |
| `Rocky Tar Pit` | Totes Fehlfarben-Land | `0,0` | `0` | `0,0` | `0,0` | `80` |

**Wichtige Warnung (ehrliche Wissenschaft):** `G_hol` ist *nur deshalb* so gut, weil der Rater **zuerst** die 6 strukturierten Kriterien-Notizen (`K1–K5`, `N_risk`) geschrieben hat — es ist ein **analytisch fundiertes Gesamturteil**, kein unstrukturiertes Bauchgefühl! Zudem ist der Wechsel von `G_ref` zu `G_hol` (oder `G_nodbl`) **explorativ** nach Sichtung der Ergebnisse und wird ausdrücklich nicht als präregistrierter Gate-Sieg verkauft.  
**Präferenz zwischen `G_hol` und `G_nodbl`:** `G_hol` (5er-Schritt) ist für die Studio-Anzeige im Deckbau **inhaltlich die ehrlichste Hauptzahl**: es vermeidet sowohl die `Preordain`/`Unsummon`/`Tireless-Provisioner`-Überhöhung *als auch* die `Fumigate`/`Farewell`/`Selvala`/`Narset`-Doppelstrafe, *und* erzwingt automatisch eine ehrliche 5-Punkte-Auflösung (Zwillinge `Llanowar Elves = Elvish Mystic = Avacyn's Pilgrim = 85`). Wer zusätzlich eine strikt deterministisch aus `K1–K5` berechnete Zahl braucht, führt `G_nodbl` (plus separates `N_risk`) — und `G_ref` bleibt als eingefrorener v4-Referenzwert im Detailfeld sichtbar.

### 5.2 Methodischer Vergleich aller 8 Paradigmen für `N = 922` Commander-Karten

| Methode | Globale Triage (`922`) | Lokale Cut-Schärfe | MTG-Kontext / Pakete | Cold-Start (neue Sets) | Erklärbarkeit | Aufwand (`N=922`) | Literatur-Urteil | Rolle im Zielsystem |
|---|---|---|---|---|---|---|---|---|
| **1. Pointwise analytisch (`v4 G_ref`)** | Sehr stark | Schwach (`ICC 0,45` R70–130) | Starr (1 Ref.-Deck) | Sehr stark | Sehr hoch (Zitate) | ~174 Chargen (erledigt!) | Kompakt; Gefahr von Double Counting & Rubrik-Drift (`S29`, `N12`) | **Erhalten** als Rohdaten-Fundament (`K1–K5`, `N_risk`, Zitate) |
| **2. Analyse-dann-Holistisch (`v4 G_hol`)** | Sehr stark | Mäßig (5er-Stufen, ehrlich) | Starr, aber ohne Formel-Bug | Sehr stark | Hoch (über `K1–K5`-Notizen) | **0 extra** (schon in v4!) | Feine Ordinalskalen oft auf Augenhöhe mit Listwise (`N4`, `N6`) | **Primäre Anzeigezahl** + Band `S–F` in Schicht 1 |
| **3. Getrennte Calls je Kriterium (`Autorubric`)** | Sehr stark | Mäßig | Starr | Sehr stark | Sehr hoch | **6×** teurer (`~1.044` Chargen) | Mindert Halo (`N10`), aber 6× Kosten für geringen Rang-Gewinn | Nicht nötig für 922 Pool |
| **4. Voll-Paarvergleich / ACJ / Elo (`N=922`)** | Gut (relativ) | Hoch | Schwer über Rollen hinweg | Braucht Re-Match | Niedrig ohne Notizen | **~5.500–11.000** Vergleiche (~12/Karte, `N14`) | Kalibration/Platzierung stark, aber Swiss oft schwach (`N6`) | **Abgelehnt** für alle 922 |
| **5. Rollen-internes `PRePair` / BWS + Bradley-Terry (nur Shortlist)** | — (nutzt Schicht 1) | **Sehr hoch** | **Hoch** (im selben Slot!) | Sehr stark (mit Ankern) | Hoch (v4-Notizen + Duellgrund) | **~150–500** Vergleiche (`n=178–256`) | Pointwise-Begründung + Paarvergleich schlägt reines Pairwise (`N3`, `N13`) | **Schicht 2** (optional, gezielt im Cut-Band) |
| **6. Logprob-gewichtetes Pointwise** | Sehr stark | Hoch (keine Klumpung) | Starr | Sehr stark | Hoch | Gering | Schlägt diskrete Direktscores & teils Pairwise (`N5`), aber **API-Logprobs in Agent-Umgebung nicht verfügbar** | Technisch hier nicht nutzbar (`UNKNOWN`) |
| **7. Nutzungsdaten (EDHREC / Lift / `card_duel.py`)** | Mäßig (508/922 fehlen in B3!) | Verzerrt (Precon/Budget) | Co-Occurrence stark | **Totalausfall** | Mittel (`n/N`) | **0** (lokal da) | Objektiv für Popularität, nicht für Stärke (`S1–S4`, `N17`) | **Schicht 0** (getrennt neben `URTEIL`, nie im Prompt!) |
| **8. XMage-Simulation (`SIMULATE`, R0–R3)** | Unmöglich für 922 einzeln | Nur für Pakete (`±2–5 pp`) | **Maximal** (echte Regeln!) | Nur engine-bereite Karten | Spielprotokolle | 5.400 Partien/Nacht je Frage | Einzige kausale Spiel-Evidenz, aber Pilot-/Gegner-abhängig (`S5`, `S6`) | **Schicht 3** (für finale Deck-/Paket-Tests) |

**Konkrete Shortlist-Größen für Schicht 2 (aus den Rohdaten gezählt, `DIRECTLY_VERIFIED`):**
- `G_ref ≥ 55 ∪ G_hol ≥ 55 ∪ aktives Deck`: **`n = 178` Karten** (Hauptrollen u. a.: `28` Card Advantage, `27` Land-Ramp, `24` Removal, `14` Mana-Dorks, `13` Protection, `11` Mana-Rocks, `11` Counterspells, `9` Token-Production, `8` Bounce).
- `G_ref ≥ 45 ∪ G_hol ≥ 45 ∪ aktives Deck`: **`n = 256` Karten** (`48` Removal, `44` Card Advantage, `39` Land-Ramp, `18` Protection, `17` Mana-Dorks, `17` Counterspells, `12` Mana-Rocks, `11` Token-Production, `9` Bounce).
- Im 4er-Best-Worst-Scaling (jedes Tupel liefert 5 von 6 impliziten Paarrelationen!) oder 6 geswappten Paarvergleichen innerhalb jeder Rolle bleibt der Aufwand winzig und **vergleicht immer echte Slot-Konkurrenten** (z. B. `Negate` vs. `Arcane Denial` vs. `Dovin's Veto` vs. `An Offer You Can't Refuse` vs. `Wash Away`).

---

## 6. Positionierung zu allen bisherigen Prüfungen & Vorarbeiten auf `#2108`

| Quelle / Kommentar | Was wir übernehmen (Zustimmung) | Wo wir ergänzen, korrigieren oder **klar abweichen** |
|---|---|---|
| **v3 Phase-B-Recherche** (`rating_v3_phaseB_recherche_20261123.md`) | Warnung vor Faktorkollaps (`r > 0,93`), D-Umkehrungsbug, kleinen Chargen, Zufallsreihenfolge, `ICC(A,1)` + KI, Trennung EDHREC-Eingabe vs. Maßstab, `EDHREC Lift`, Bracket-Korrektur. | **Abweichung/Korrektur:** Die dortige Zeile „keine Paarvergleiche – vom Owner abgelehnt“ geht laut `OWNER_DECISIONS_STUDIO_20261118.md:825–832` auf eine **Co-Lead-Auslegung** vom 2026-11-22 zurück (Owner-Wortlaut: *„stell einfach sicher dass das rating der karten möglichst gut ist“*). Für den Vollpool bleiben wir bei absolutem Scoring; **rolleninterne** Paarvergleiche im Cut-Band sind aber sinnvoll (mit kurzem Owner-Go). |
| **Zweitgutachten 2026-12-05** (`#2119`, `7438855308`) | Beseitigung der v4-Kompression, Streichung der Kleinstufe `Rater C`, Abschaffung der toten Achse `T`, `K3 = 0` neutral für universelle Nicht-Kreaturen/Länder, Dominanz-Paare, 0 Pool-Kartennamen im Guide, Vorschlag gezielter Slot-Paarvergleiche. | **Korrektur (durch Vollauf-Daten widerlegt):** Die damals neu eingeführte Kombination aus `0,80·K3_neg` **plus** `−0,18·N_risk` hat übersteuert (`51/51` `G_hol > G_ref + 12`-Ausreißer, `60` Null-Karten, `Fumigate = 1,95`, `Farewell = 51,80`). Außerdem hat `GUIDE_v4_final.md` die Anker zwar ohne Namen, aber **deskriptiv** fast 1:1 gespiegelt. Und im Schweizer System warnt `N6`/`arXiv:2610.41391` vor schlechterer Trennschärfe als Bradley-Terry/BWS! |
| **Muse Pilot `P-A` / `P-B`** (`7445148822`, `7445495632`) | Alle Hash-/Schema-/Zitat-Vollprüfungen (`636/636`, `519/519`) und der `P-B R3`-Fremdfamilien-Befund (`MAD 6,85 / 6,51`, `8/84` Sprünge). | Direkt neu aus `pilot_b_run/raterdir/` bestätigt (`6,849 / 6,510`). |
| **Muse Schluss-Gegenprüfung** (`7481098942`) | Vollzensus `192/192` Hashes, `6.053 + 566` wörtliche Zitate, `R3`-Positionsdrift-Entdeckung, Warnung „Reliabilität ≠ Validität“ und „menschliche Mini-Goldstichprobe“. | **Zwei exakte Auflösungen:** (1) Muses Unsicherheitsverteilung `857 / 64 / 1` stammt aus den Schwellen **`≤ 10 / (10, 20) / ≥ 20`**, während `rating_v4_final_eval.py` **`< 10 / [10, 15) / ≥ 15`** nutzt (`853 / 58 / 11` — exakt beide reproduziert!). (2) Muses `~7 Punkte familiensensitiv` ist die **Paar-MAD** aus Pilot `P-B R3` (`6,51–6,85`), **kein** mittlerer Niveauversatz (`+0,92 / +1,87`). |
| **Vollauf-Auswertung & A8-Adjudikation** (`7481224639`, `7481606079`, `7481725746`) | Formale Aufhebung der A8-Sperre nachvollziehbar (Prozess-Abweichungen), saubere Aufnahme von `Refute` & `Spirit Mantle` in den 13er-Schiedslauf. | **Abweichung bei §3.1 („zwei Familien“):** Die dortige Einstufung von `R3:24–58` + Retest als sichere „Familie B“ relativieren wir nach dem direkten Abgleich mit Pilot `P-B R3` auf **`UNKNOWN`** (s. §4.5: `MAD 3,01` vs. `6,35`, `mean_reason 284–299` vs. `191`). Der 13er-Schiedslauf ist weiter offen. |
| **Methoden-Prüfung Schritt 1–3** (`7488019649`, `rating_v4_verdikt_20261207.md`) | Exakte numerische Übereinstimmung auf allen gemeinsamen Kennzahlen (`0,64827`, `0,69623`, `0,61592`, `0,66075`, `0,48905`, `853/58/11`, `0` Vetos, `Refute`/`Spirit Mantle` im Konsensbereich). Grundsatz „v4-Daten behalten, kein blindes Re-Rating“ und Hybrid-Richtung geteilt. | **Drei klare Abweichungen / Erweiterungen:** (1) `rating_v4_verdikt_20261207.md` verneinte Muses `~7 Punkte`, weil es **Pilot `P-B` nicht nachgerechnet hat** — dort steckt die reale Fremdfamilien-MAD von `6,5–6,8` Punkten! (2) Es blieben wesentliche Rohdaten- & MTG-Befunde unentdeckt: **In-Batch-Kontrasteffekt** (`R2: t = −6,12`), **PCA** (`91,5 %` PC1), **`51/51` `K3<0`-Signatur**, **`60` Null-Karten**, **Board-Wipe-/Game-Changer-Schadbild**, **Clue-Subpaket im echten Owner-Deck**, **Top-79-Zusammensetzung**. (3) **Entscheidungsfähigkeit:** Eine 120–180-Karten-Referenzstudie mit ≥ 2 externen menschlichen Experten *vor* jeder Nutzung ist für ein **lokales Einzelspieler-Commander-Studio** massiv überdimensioniert. **Unsere Festlegung:** sofort mit Option B ins Studio gehen (inkl. 13er Schiedslauf) + kompakter 15–20-Min.-Owner-Check + bedarfsgesteuerte Schicht 2/XMage (Option C)! |

---

## 7. Konkrete nächste Schritte (nach dieser Prüfung — hier Stopp)

1. **Owner-Entscheid einholen (kurz, 3 Ja/Nein-Fragen):**
   - **Q1 (Hauptzahl Schicht 1):** `v4` als **Band (`S–F`) + `G_hol`-Median (5er-Schritt)** primär anzeigen (mit `K1–K5`, `N_risk` separat und `G_ref` im Detail) — oder `G_nodbl` — oder unverändert `G_ref`? *(Empfehlung: `G_hol` + Band + separates `N_risk` + `G_ref` im Detail.)*
   - **Q2 (Schiedslauf & Studio-Übernahme):** Eingefrorenen **13-Karten-Schiedslauf** (`0fd9dcff`) ausführen, Clue-/Subpaket-Karten aus `chulane_current.txt` als „paket-abhängig“ markieren, Rauschgate `±8` (`|Δ| < 10`) setzen, `v4` ins Studio übernehmen (altes `v2.1`/`pooled.jsonl` bleibt archiviert).
   - **Q3 (Optional, Schicht 2):** Freigabe für **gezielte rolleninterne `PRePair`/BWS-Vergleiche** nur auf der Cut-Shortlist (`n = 178`, `~150–300` Vergleiche) nach einem kurzen 30–40-Karten-Owner-Check?
2. **Kein weiterer 922-Karten-Vollauf.** Rechenzeit und Fokus gehören nach der v4-Übernahme wieder **echten Deckbau-Täuschen und XMage-4P-Simulationen**!

---

## 8. Stichproben-Register (alle Stichproben ausdrücklich markiert)

| Prüfung | Typ | Umfang | Grundgesamtheit | Quelle / Seed |
|---|---|---|---|---|
| Vollauf-Rohscores, Ablation, PCA, Kontrast, Drift, Textlänge | **Vollzensus** | `922` Karten (`2.766` Einzelurteile) | `922` Pool-Karten | `174` Dateien in `fullrun_run/raterdir/` |
| Vollauf-Retest (`G4`) | **Stichprobe** (stratifiziert) | `93` Karten (`279` Einzelurteile) | `922` Pool-Karten | Seed `20261207`, `18` Dateien in `retestdir/` |
| Vollauf-Retest oberer Bereich (`G_ref ≥ 50`) | **Kleine Teilstichprobe** | `19` Karten | `93` Retest-Karten | Filter aus Retest |
| Pilot `P-B` (inkl. Fremdfamilie `P-B R3`) | **Stichprobe** (stratifiziert, Nicht-Anker) | `84` Karten (`252` Einzelurteile; `50` in `FR R3:24–58`) | `906` Nicht-Anker | `18` Dateien in `pilot_b_run/raterdir/` |
| Regelclaim-Audit | **Stichprobe** (stratifiziert, max. 1/Karte) | `80` Claims (`66` „Fam. A“, `14` „Fam. B“) | `6.053` Vollauf-Claims | Seed `20261208`, `claim_audit_fullrun_80.json` |
| Zusätzliche Fach-/Strictly-Better-Paare | **Gezielte Stichprobe** (nicht zufällig) | `27` Paare | alle Rollenpaare im Pool | Eigene Domänenprüfung (§3) |
| Roh-Begründungs-Inspektion (Phase 1) | **Stratifizierte Zufallsstichprobe** | `12` Karten (`2` je Band `S–F`) | `922` Pool-Karten | Seed `20261207` |
| Externe Nutzungs-Proxys (gematcht) | **Beobachtungs-Teilmenge** (keine Zufallsstichprobe) | `414/922` (EDHREC B3), `323/922` (EDHREC B4), `302/922` (Archidekt B3), `244/922` (Archidekt B4), `344/922` (Archidekt gesamt) | `922` Pool-Karten | `chulane_decklist_inclusion_20261112.csv` |

---

## 9. Offene Quellenliste (neutral, ohne Personen-, Modell- oder Herstellernamen)

**Eigene ergänzte Quellen (Phase 1, `N1–N19`):**
- **N1** — *A Survey on LLM-as-a-Judge* (2024, `arXiv:2411.15594`): https://arxiv.org/html/2411.15594v4
- **N2** — *The Role of Pairwise Preference in Large Language Model Evaluators (PAIRS)* (2024, `arXiv:2403.16950`): https://arxiv.org/abs/2403.16950
- **N3** — *PRePair: Pointwise Reasoning Enhance Pairwise Evaluating* (2024, `arXiv:2406.12319`): https://arxiv.org/html/2406.12319v1
- **N4** — *Likert or Not: LLM Absolute Relevance Judgments on Fine-Grained Ordinal Scales* (2025, `arXiv:2505.19334`): https://arxiv.org/abs/2505.19334
- **N5** — *Measuring Scalar Constructs in Social Science with LLMs* (EMNLP 2025): https://aclanthology.org/2025.emnlp-main.1635.pdf
- **N6** — *Comparative Evaluation of LLM-Based Review Paradigms* (Okt. 2026, Preprint `arXiv:2610.41391`): https://arxiv.org/html/2610.41391
- **N7** — *Replacing Judges with Juries: Evaluating LLM Generations with a Panel of Diverse Models (PoLL)* (2024, `arXiv:2404.18796`): https://arxiv.org/abs/2404.18796
- **N8** — *LLM Judges as Raters: A Pre-Registered Audit of Severity, Halo, Reliability, and Version Instability* (Aug. 2026, Preprint `arXiv:2608.29517`): https://arxiv.org/abs/2608.29517
- **N9** — *Beyond the Illusion of Consensus: From Surface Heuristics to Knowledge-Grounded Evaluation in LLM-as-a-Judge* (März 2026, Preprint `arXiv:2603.11027`): https://arxiv.org/abs/2603.11027
- **N10** — *Autorubric: A Unifying Framework for Rubric-Based LLM Evaluation* (Aug. 2026, Preprint `arXiv:2603.00077`): https://arxiv.org/html/2603.00077v3
- **N11** — *Nine Judges, Two Effective Votes: Correlated Errors Undermine LLM Evaluation Panels* (Mai 2026, Preprint `arXiv:2605.29800`): https://arxiv.org/abs/2605.29800
- **N12** — *Rubrics Carry the Standard: Shapley Attribution for Checklist-Based LLM Judges* (Okt. 2026, Preprint `arXiv:2610.24971`): https://arxiv.org/abs/2610.24971
- **N13** — *Best-Worst Scaling More Reliable than Rating Scales* (ACL 2017): https://aclanthology.org/P17-2074/
- **N14** — *Exploring the practical feasibility of adaptive comparative judgment* (2025, Assessment & Evaluation in Higher Education): https://www.tandfonline.com/doi/full/10.1080/02602938.2025.2511787
- **N15** — *Decomposed Criteria-Based Evaluation of LLM Responses (DeCE)* (2025, `arXiv:2509.16093`): https://arxiv.org/html/2509.16093v1
- **N16** — *A primer on the intraclass correlation coefficient as a measure of reliability* (PMC): https://pmc.ncbi.nlm.nih.gov/articles/PMC12968523/
- **N17** — *Using Win Rate Data (17Lands)* (2021): https://blog.17lands.com/posts/using-win-rate-data/
- **N18** — *Commander Brackets Beta Update* (Feb. 2026, offizielle Regelankündigung): https://magic.wizards.com/en/news/announcements/commander-brackets-beta-update-february-9-2026
- **N19** — *How Many Sources Do You Need to Consistently Cast Your Spells* (hypergeometrische Mana-Mathematik, Update): https://www.tcgplayer.com/content/article/How-Many-Sources-Do-You-Need-to-Consistently-Cast-Your-Spells-A-2022-Update/dc23a7d2-0a16-4c0b-ad36-586fcca03ad8/

**Einbezogene Bestandsquellen (`S1–S31`):** Vollständige Liste in [`rating_v4_methodenrecherche_20261207.md`](rating_v4_methodenrecherche_20261207.md) (`S1` Standards 2014; `S2` `arXiv:2105.11864`; `S4` `arXiv:2607.04782` IEEE CoG 2026; `S5–S6` RL/Evolution Deckbuilding; `S10` `PMC4913118` ICC-Leitfaden; `S20` Comparative Judgement 101 Datensätze 2025; `S23–S28` LLM-Judge-Biases) sowie [`rating_v4_verdikt_20261207.md`](rating_v4_verdikt_20261207.md) (`S29` UK MCDA Guide; `S30` EC Composite Indicators; `S31` Comprehensive Rules 101.2 / 608.2b / 702.16b) und [`rating_v3_phaseB_recherche_20261123.md`](rating_v3_phaseB_recherche_20261123.md) (EDHREC *From Synergy to Lift*).
