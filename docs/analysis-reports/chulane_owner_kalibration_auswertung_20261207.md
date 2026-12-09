# Auswertung Owner-Mini-Kalibration (Schicht 3, `MENSCH` — Chulane Bracket 3)

- **Stand:** 2026-12-07 | `Refs #2108`
- **Eingabe (vollständig ausgefüllt):** [`chulane_owner_kalibration_20261207.md`](chulane_owner_kalibration_20261207.md) (SHA-256 `572fc07874d450eddbf63ad481eb395d94cf38a392bade70729c3a258f53d8de`) — **`36/36`** Einzelkarten (`Teil 1`), **`24/24`** Rollen-Paare (`Teil 2`: `19` entschiedene Wahlen `A`/`B`, `5` Unentschieden `=`), `0` Parse-Warnungen.
- **Maschinenlesbares Ergebnis:** `data/research/chulane_rubric_v4_20261204/stage3_owner_kalibration_result_20261207.json` (SHA-256 `106e92c14fa09be7eb71910460e340a0057f60dbce6d5237c5ab221e560258d6`), deterministisch erzeugt über `python3 scripts/analysis/rating_v4_stage2_bws.py score-owner-sheet`.
- **Evidenz:** Die Kennzahlen beschreiben diese gezielt geschichtete Stichprobe (`36/922` Karten, `24` Rollen-Paare). Modellwerte waren verborgen, Korpus-Inklusion und Lift auf Owner-Wunsch sichtbar. Das Design liefert keinen isolierten Nutzungs- oder Kontexteffekt; die Zusatzrechnung für `H_eff` ist explorativ.

---

## 1. Verdikt zuerst (4 Kernaussagen)

1. **`H_hol` lag in dieser Stichprobe meist näher an den Owner-Bändern.** Über `36` Karten lag es bei Rangkorrelation, absolutem Fehler und `≤ 1` Band vor den anderen Standalone-Varianten; beim exakten Band teilt es `8/36` mit `G_nodbl`. Im ausgewählten Stratum `formel_divergenz` lagen `10/10` innerhalb eines Bands (`MAE = 10,5` statt `23,2` bei `G_ref`). Das ist keine unabhängige Bestätigung der Architektur.
2. **Explorative Kontextrechnung:** Ersetze in den sechs Zeilen mit Stratum `subpaket_deck` den Standalone-Wert `H_hol` durch den für dieselbe Karte vorhandenen Konsens `H_ctx_median`; alle anderen Zeilen behalten `H_hol`. Vergleiche diese Werte mit den Mittelpunkten der jeweils einzigen Owner-Bänder, mit denselben Bandgrenzen und Metriken wie im Scorer (Spearman mit mittleren Rängen bei Gleichständen). So ergibt sich im Paket `MAE 13,0` statt `35,0` (`5/6` statt `2/6` innerhalb eines Bands). In allen `36` Zeilen liegt `H_eff` bei `ρ = 0,5260`, `24/36` und `MAE 17,78`. Im Paket selbst bleibt die Rangkorrelation für die Vergleichswerte gleich (`ρ = 0,5236`); verbessert hat sich dort vor allem die Übereinstimmung der Bewertungsstufen. Der reguläre Scorer hat **`0/36` separat gepaarte Standalone-/Kontext-Bänder**. Eine unabhängige Kontextvalidierung bleibt `UNKNOWN`.
3. **Hohe Übereinstimmung mit sichtbaren Nutzungsdaten:** Die Daten sind mit Nutzungs-Ankerung vereinbar; ob und wie stark die Anzeige die Antworten beeinflusste, ist ohne verdeckte Vergleichsbedingung `UNKNOWN`:
   - `Teil 1` (`n = 36`): Owner vs. **`Korpus 1–5 %` `ρ = +0,8560`** (ohne Clue-Karten: **`+0,8977`**); vs. **`Korpus B3 %` `ρ = +0,7710`** (ohne Clue-Karten: **`+0,8779`**).
   - `Teil 2` (`19` entschiedene Paare): Owner vs. **`Korpus B3 %` `18/18` (`100,0 %`, `1` Gleichstand)** und vs. **`Korpus B3 Lift` `18/18` bei direkt numerisch vergleichbaren Anzeigewerten** und **`Korpus 1–5 Lift` `19/19`**. Mit rechnerischer Null für Dive Down bei positivem globalem Anteil ist B3 Lift ebenfalls `19/19`; im Bogen war dessen Lift als `undef.` angezeigt (P3).
   - Die `cold_start`-Abweichungen (`n = 5`, `Bias = +31,8`) und die `5/13`-Quote von `stage2_bws` sind deskriptive Abweichungen zwischen unterschiedlichen Signalen. Die sichtbaren Nutzungswerte, mögliches Vorwissen und eigener Geschmack lassen sich damit nicht trennen. Aus `19/19` folgt hier kein abgesicherter Zufallstest.
4. **Vier Owner-Präferenzen aus den schriftlichen Begründungen:** (a) **Ramp & Value > Combo** (`Shrieking Drake`, `Mechanized Production`), (b) **Kreaturen-Skalierung > generische Non-Creature-Staples** (`Mind Stone`, `Tezzeret`, `Narset`, `Preordain`, `Bennie Bracks`, `Selvala`), (c) **Utility-/Check-Länder in Bracket 3 deutlich milder als die strenge v4-Land-Rubrik** (`Reliquary Tower = A`, `Temple of the False God = B`, `Glacial Fortress = S`), (d) **wenige, gezielte Board Wipes** (`Farewell = A`, `Fumigate = C`, `Slash the Ranks / Winds of Rath = D`).

---

## 2. Quantitative Gesamtauswertung

### 2.1 Teil 1 — 36 stratifizierte Einzelkarten (`S/A/B/C/D/F`)

| Metrik / Quelle | `n` | Spearman `ρ` | Exaktes Band | `≤ 1` Band | MAE (Midpoint) | Bias (`Modell − Owner`) |
|---|---:|---:|---:|---:|---:|---:|
| **`H_eff`** *(explorative Substitution in 6 Paketkarten; keine Dual-Band-Metrik)* | 36 | **`+0,5260`** | **10/36** (`27,8 %`) | **24/36** (`66,7 %`) | **`17,78`** | `+6,67` |
| **`H_hol`** *(v4.1 Standalone, 5er-Schritt)* | 36 | `+0,2918` | 8/36 (`22,2 %`) | 21/36 (`58,3 %`) | `21,44` | **`-1,11`** |
| **`G_nodbl`** *(v4 entdoppelt)* | 36 | `+0,2355` | 8/36 (`22,2 %`) | 20/36 (`55,6 %`) | `23,65` | `+2,28` |
| **`G_ref`** *(v4 präregistriert)* | 36 | `+0,1778` | 7/36 (`19,4 %`) | 16/36 (`44,4 %`) | `29,06` | `-4,75` |
| **`v2.1`** *(archiviertes Altmodell)* | 36 | `+0,1087` | 7/36 (`19,4 %`) | 18/36 (`50,0 %`) | `27,89` | `-13,33` |
| *Referenz Schicht 0 (sichtbar im Bogen): `Korpus 1–5 %`* | 36 | `+0,8560` | — | — | — | — |
| *Referenz Schicht 0 (sichtbar im Bogen): `Korpus B3 %`* | 36 | `+0,7710` | — | — | — | — |
| *Referenz Schicht 0 (sichtbar im Bogen): `Global %`* | 36 | `+0,7246` | — | — | — | — |

- Auf reinem **`standalone` (`n = 22`)** ohne Paket- und Land-Effekte steigt `H_hol` auf **`ρ = +0,5804`** (`G_nodbl +0,5255`, `G_ref +0,4721`, `v2.1 +0,3473`).

### 2.2 Aufschlüsselung nach den 5 Strata (`n = 36`)

| Stratum | `n` | `H_hol` MAE / Bias (`≤ 1 Band`) | `G_ref` MAE / Bias | `H_eff` MAE / Bias (`≤ 1 Band`) | Befund |
|---|---:|---|---|---|---|
| **`formel_divergenz`** | 10 | **`10,5`** / `-9,5` (**`10/10`**) | `23,2` / `-19,2` | **`10,5`** / `-9,5` (**`10/10`**) | **`H_hol` trifft 10/10 in diesem Stratum:** alle Board Wipes (`Farewell`, `Fumigate`, `Slash the Ranks`, `Kederekt Leviathan`, `Winds of Rath`) und Divergenzen (`Narset`, `Selvala`, `Naturalize`) liegen mit `H_hol` drastisch näher am Owner. |
| **`subpaket_deck`** | 6 | `35,0` / `-35,0` (`2/6`) | `46,8` / `-46,8` | **`13,0`** / `+11,7` (**`5/6`**) | **Explorative Übereinstimmung von `H_ctx` mit den Einzelbändern:** `Adrix and Nev` (`A` vs. `80`), `Mechanized Production` (`B` vs. `65`), `Bennie Bracks` (`B` vs. `75`), `Academy Manufactor` (`B` vs. `85`), `Tangletrove Kelp` (`C` vs. `65`). Einzige Abweichung: `Tezzeret` (Owner `D`, „Planeswalker skalieren nicht“). |
| **`kontrolle`** | 5 | `16,2` / `-14,2` (`3/5`) | `20,6` / `-17,4` | `16,2` / `-14,2` (`3/5`) | `3/3` Nicht-Länder exakt (`Sol Ring` `S`/`100`, `Shrieking Drake` `S`/`95`, `Storm Crow` `F`/`10`). Die `2` Abweichungen sind die beiden farblosen Länder `Reliquary Tower` (`A` vs. `40`) & `Temple of the False God` (`B` vs. `35`). |
| **`cut_zone`** | 10 | `21,7` / `+17,7` (`5/10`) | `25,8` / `+21,6` | `21,7` / `+17,7` (`5/10`) | Modell überbewertet niedrig-gespielte Flex-Karten (`Micromancer`, `Banishing Betrayal`, `Fleetfoot Panther`, `Mind Stone`, `Prismatic Undercurrents`), unterbewertet `Glacial Fortress` (`S` vs. `75`). |
| **`cold_start`** | 5 | `31,8` / `+31,8` (`1/5`) | `34,5` / `+34,5` | `31,8` / `+31,8` (`1/5`) | Alle `5` Karten haben `Korpus B3 ≤ 0,9 %` (`Teyo` `0/889 → F` vs. `65`, `Slip Out the Back` `0,7 % → D` vs. `70`, `Walking Atlas` `0,7 % → D` vs. `65`, `Wash Away` `0,9 % → C` vs. `75`, `Pest Infestation` `0,3 % → C` vs. `70`). Das Design trennt möglichen Nutzungseinfluss und Vorlieben nicht. |

### 2.3 Teil 2 — 24 Rollen-Paarvergleiche (`19` entschieden, `5` Unentschieden `=`)

| Metrik | Entschieden | Ohne Modell-Tie | Treffer | Quote (ohne Tie) | Quote `≥ Rauschgate` (`10` Pkt.) |
|---|---:|---:|---:|---:|---:|
| **`G_ref`** | 19 | 17 | **14/17** | `82,4 %` | `1/1` (`100,0 %`) |
| **`G_nodbl`** | 19 | 18 | 11/18 | `61,1 %` | `0/0` (`UNKNOWN`) |
| **`H_hol`** | 19 | 11 | 5/11 | `45,5 %` | `1/1` (`100,0 %`) |
| **`stage2_bws`** *(Teilmenge im selben BWS-Bucket)* | 13 | 13 | 5/13 | `38,5 %` | `3/7` (`42,9 %`) |
| *Referenz Schicht 0 (sichtbar im Bogen): `Korpus B3 %`* | 19 | 18 | **18/18** | **`100,0 %`** | — |
| *Referenz Schicht 0: `Korpus B3 Lift`, nur numerische Anzeige* | 19 | 18 | **18/18** | **`100,0 %`** | — |
| *Referenz Schicht 0 (sichtbar im Bogen): `Korpus 1–5 Lift`* | 19 | 19 | **19/19** | **`100,0 %`** | — |

**Warum weicht `stage2_bws` bei `8/13` Paaren vom Owner ab (Detailprüfung)?**
1. **Übereinstimmung mit sichtbarer Nutzung (`19/19` Lift 1–5, `18/18` B3 %):** In knappen Paaren (`8/19` hatten exakt identisches `H_hol`) entsprach die Wahl in allen hier entschiedenen Fällen dem höheren Lift — selbst bei `P17` (`Avacyn's Pilgrim` `52,4 %` gewählt vor `Tireless Provisioner` `37,7 %`, obwohl `Tireless Provisioner` in Teil 1 ein `S` bekam).
2. **Echter Tagger-Bucket-Befund (`P15`):** `Imprisoned in the Moon` wurde vom Tagger in `land_ramp` einsortiert (wegen „is a colorless Wastes land“ im Oracle-Text) und verlor im Ramp-Bucket gegen `Fertile Ground` (`48,0` vs. `67,6`), obwohl es real Removal gegen gegnerische Commander ist (Owner wählte `Imprisoned in the Moon`).
3. **Echter Land-Geschmack (`P22`):** Owner wählte `Evolving Wilds` (Landfall-Synergie + `22,2 %` B3) vor `Sungrass Prairie` (`8,4 %`), während BWS Tempo-Nachteil von Evolving Wilds stärker abstrafte (`37,8` vs. `55,3`).
4. **Knappe Paket-/Draw-Abwägungen (`P6`, `P8`, `P10`, `P11`, `P13`):** Bei `P6` (`64,2` vs. `66,0`), `P8` (`28,4` vs. `31,7`) und `P10` (`53,3` vs. `59,9`) lagen die BWS-Werte unterhalb des Rauschgates (`10` Pkt.); bei `P11` (`Preordain` vs. `Treasure Cruise`) und `P13` (`Tangletrove Kelp` vs. `Shimmer Dragon`) zeigen sich unterschiedliche Gewichtungen zwischen 1-Mana-Selektion vs. Delve-Draw bzw. Finisher vs. Artifact-Draw.

---

## 3. Konkrete Konsequenzen für Rating v4.1, Studio & XMage-Simulation

1. **Rating v4.1 bleibt unverändert eingefroren; kein neues Rating aus dieser Mini-Kalibration.** Die Ergebnisse dienen der Einordnung, nicht als zusätzlicher Nachweis für die Architektur:
   - `Schicht 0` (Korpus-Inklusion & Lift) fängt Konsens & Verbreitung ein.
   - `Schicht 1`: `H_hol` lag im ausgewählten `formel_divergenz`-Stratum näher an den Antworten (`10/10` innerhalb eines Bands). Diese Übereinstimmung misst nicht, ob Doppelbestrafung kausal beseitigt ist.
   - `Schicht 2`: Die explorative Substitution passt in `5/6` Paketkarten innerhalb eines Bands (`MAE 35,0 → 13,0`); getrennte Kontext-Bänder fehlen. Korpus-Nutzung und Modellwerte bleiben im Studio getrennt.
2. **Tagger-Korrektur für künftige BWS-Runden vormerken:** `Imprisoned in the Moon` gehört in `removal`, nicht in `land_ramp`.
3. **Geschärfte Simulations-Empfehlung (Variante `E1-Owner` ergänzend zu [`chulane_rating_v4_1_simulate_plan_20261207.md`](chulane_rating_v4_1_simulate_plan_20261207.md)):**
   - **Durch Owner-Antworten gestützt:** `Glacial Fortress` (`S`), `Reliquary Tower` (`A`), `Clever Impersonator` (`B`), `An Offer You Can't Refuse` (P7), `Avacyn's Pilgrim` (P17) und `Stroke of Midnight` (P24). Bei P17 favorisiert der BWS-Vergleich stattdessen `Tireless Provisioner` (98,51 vs. 88,85; unter dem Rauschgate von 10 Punkten). `Adarkar Wastes`, `Nature's Claim`, `Faerie Mastermind` und `Augur of Autumn` bleiben unbestätigte Kandidaten aus dem bestehenden Plan.
   - **Gezielt als Hypothese testen (Modell hoch, Owner skeptisch `D`/`F`):** `Slip Out the Back`, `Walking Atlas`, `Teyo, Lightshield Expert` — erst in einer separaten gepaarten XMage-Serie prüfen, statt sie blind gegen dein Deckgefühl einzubauen.
   - **Clue-Paket (`E2`/`E3`):** Da du `Adrix and Nev` (`A`), `Academy Manufactor` (`B`), `Bennie Bracks` (`B`), `Tangletrove Kelp` (`C`) als spielbar ansiehst, aber `Tezzeret` (`D`) und `Mechanized Production` („Wincon langweilig“) kritisch bewertest, ist **E2 (Clue-Paket schärfen, `Tezzeret` / schwache Clue-Slots tauschen)** für deinen Geschmack besonders attraktiv, bevor **E3 (Clue komplett raus)** als Makro-Vergleich läuft.
4. **Optionaler 3-Minuten-Nachcheck (falls gewünscht):** `12` gemischte `cold_start`/`cut_zone`-Karten komplett **ohne** Nutzungs-Spalten bewerten, als erste verdeckte Vergleichsstichprobe; ein kausaler Nachweis braucht ein dafür geeignetes Vergleichsdesign.

## Integration checkpoint (2026-12-09)

Refs #2133, #2151, #2159 and #2160. The independent sensitivity-report test-order repair is in main at `a34a3fef4c3b488884240c43dcbda4803d6844c5`. It changes neither the calibration inputs/results nor the A8 refusal. This integration carries the completed calibration and its reviewed wording; the worksheet responses and scorer output are unchanged from the original calibration PR. The current pull request records exact-head checks separately.
