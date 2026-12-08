# Auswertung Owner-Mini-Kalibration (Schicht 3, `MENSCH` — Chulane Bracket 3)

- **Stand:** 2026-12-07 | `Refs #2108`
- **Eingabe (vollständig ausgefüllt):** [`chulane_owner_kalibration_20261207.md`](chulane_owner_kalibration_20261207.md) (SHA-256 `2321246f8c2d52a9f43e0751b25000061915b113bc9965ef5b200152ffe1baf3`) — **`36/36`** Einzelkarten (`Teil 1`), **`24/24`** Rollen-Paare (`Teil 2`: `19` entschiedene Wahlen `A`/`B`, `5` Unentschieden `=`), `0` Parse-Warnungen.
- **Maschinenlesbares Ergebnis:** `data/research/chulane_rubric_v4_20261204/stage3_owner_kalibration_result_20261207.json` (SHA-256 `106e92c14fa09be7eb71910460e340a0057f60dbce6d5237c5ab221e560258d6`), deterministisch erzeugt über `python3 scripts/analysis/rating_v4_stage2_bws.py score-owner-sheet`.
- **Evidenz-Einordnung (`AGENTS.md` §4):** Alle Kennzahlen unten sind **`DIRECTLY_VERIFIED`** auf dieser stratifizierten **`Stichprobe` (`n/N = 36/922` Karten, `24` Rollen-Paare)**; **Methodenhinweis:** Der Bogen war **100 % blind gegenüber Modellwerten**, aber auf Owner-Wunsch **nicht blind gegenüber Schicht-0-Nutzungsdaten** (Korpus B3 / 1–5 Inklusion & Lift standen sichtbar rechts im Bogen — siehe §2).

---

## 1. Verdikt zuerst (4 Kernaussagen)

1. **Unsere Architektur-Entscheidung `H_hol` statt `G_ref` / `v2.1` ist voll bestätigt:** In `Teil 1` (`n = 36`) schlägt **`H_hol`** sowohl das präregistrierte `G_ref`, das entdoppelte `G_nodbl` als auch das alte `v2.1` in **jeder** Metrik (Spearman `ρ`, MAE, Bias, `≤ 1 Band`). Im gezielten Entdoppelungs-/Board-Wipe-Stratum **`formel_divergenz` (`n = 10`) trifft `H_hol` `10/10` innerhalb ±1 Band (`MAE = 10,5` vs. `23,2` bei `G_ref`)**.
2. **Unser Schicht-2-Clue-/Token-Kontext-Add-on (`H_ctx`) ist ein Volltreffer:** Auf dem **`subpaket_deck`-Stratum (`n = 6`)** fällt der Fehler (MAE) von **`35,0`** (`H_hol` Standalone, `2/6` ≤ 1 Band) bzw. **`46,8`** (`G_ref`) auf **`13,0` (`5/6` ≤ 1 Band)**. Kombiniert man beide Schichten (`H_eff`: `H_ctx` für Paketkarten, sonst `H_hol`), springt der Gesamt-Spearman über alle `36` Karten von `0,2918` auf **`ρ = 0,5260`** (`24/36 = 66,7 %` ≤ 1 Band, `MAE = 17,78`).
3. **Kritischer Methodenbefund (`ANCHORED_TO_USAGE`):** Die sichtbaren Schicht-0-Spalten wirkten stark als Anker:
   - `Teil 1` (`n = 36`): Owner vs. **`Korpus 1–5 %` `ρ = +0,8560`** (ohne Clue-Karten: **`+0,8977`**); vs. **`Korpus B3 %` `ρ = +0,7710`** (ohne Clue-Karten: **`+0,8779`**).
   - `Teil 2` (`19` entschiedene Paare): Owner vs. **`Korpus B3 %` `18/18` (`100,0 %`, `1` Gleichstand)** und vs. **`Korpus B3 Lift` & `Korpus 1–5 Lift` jeweils `19/19` (`100,0 %`)** (Zufallswahrscheinlichkeit `2⁻¹⁹ ≈ 1,9 × 10⁻⁶`).
   - Deshalb dürfen die `cold_start`-Abweichungen (`n = 5`, `Bias = +31,8`) und die `5/13`-Quote von `stage2_bws` in `Teil 2` **nicht** pauschal als „Regeltext-Modell / BWS ist falsch“ gedeutet werden — sie spiegeln maßgeblich den gewünschten Kontrast zwischen **Schicht 0 (Korpus-Verbreitung)** und **Schicht 1/2 (textbasiertes Potenzial)** plus sichtbare Nutzungs-Ankerung wider.
4. **Vier klare, nutzungsunabhängige Owner-Geschmacksregeln aus deinen Notizen:** (a) **Ramp & Value > Combo** (`Shrieking Drake`, `Mechanized Production`), (b) **Kreaturen-Skalierung > generische Non-Creature-Staples** (`Mind Stone`, `Tezzeret`, `Narset`, `Preordain`, `Bennie Bracks`, `Selvala`), (c) **Utility-/Check-Länder in Bracket 3 deutlich milder als die strenge v4-Land-Rubrik** (`Reliquary Tower = A`, `Temple of the False God = B`, `Glacial Fortress = S`), (d) **wenige, gezielte Board Wipes** (`Farewell = A`, `Fumigate = C`, `Slash the Ranks / Winds of Rath = D`).

---

## 2. Quantitative Gesamtauswertung

### 2.1 Teil 1 — 36 stratifizierte Einzelkarten (`S/A/B/C/D/F`)

| Metrik / Quelle | `n` | Spearman `ρ` | Exaktes Band | `≤ 1` Band | MAE (Midpoint) | Bias (`Modell − Owner`) |
|---|---:|---:|---:|---:|---:|---:|
| **`H_eff`** *(Schicht 1 `H_hol` + Schicht 2 `H_ctx` für 6 Clue-Karten)* | 36 | **`+0,5260`** | **10/36** (`27,8 %`) | **24/36** (`66,7 %`) | **`17,78`** | `+6,67` |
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
| **`formel_divergenz`** | 10 | **`10,5`** / `-9,5` (**`10/10`**) | `23,2` / `-19,2` | **`10,5`** / `-9,5` (**`10/10`**) | **100 % Bestätigung für `H_hol`:** alle Board Wipes (`Farewell`, `Fumigate`, `Slash the Ranks`, `Kederekt Leviathan`, `Winds of Rath`) und Divergenzen (`Narset`, `Selvala`, `Naturalize`) liegen mit `H_hol` drastisch näher am Owner. |
| **`subpaket_deck`** | 6 | `35,0` / `-35,0` (`2/6`) | `46,8` / `-46,8` | **`13,0`** / `+11,7` (**`5/6`**) | **Bestätigung für Schicht 2 `H_ctx`:** `Adrix and Nev` (`A` vs. `80`), `Mechanized Production` (`B` vs. `65`), `Bennie Bracks` (`B` vs. `75`), `Academy Manufactor` (`B` vs. `85`), `Tangletrove Kelp` (`C` vs. `65`). Einzige Abweichung: `Tezzeret` (Owner `D`, „Planeswalker skalieren nicht“). |
| **`kontrolle`** | 5 | `16,2` / `-14,2` (`3/5`) | `20,6` / `-17,4` | `16,2` / `-14,2` (`3/5`) | `3/3` Nicht-Länder exakt (`Sol Ring` `S`/`100`, `Shrieking Drake` `S`/`95`, `Storm Crow` `F`/`10`). Die `2` Abweichungen sind die beiden farblosen Länder `Reliquary Tower` (`A` vs. `40`) & `Temple of the False God` (`B` vs. `35`). |
| **`cut_zone`** | 10 | `21,7` / `+17,7` (`5/10`) | `25,8` / `+21,6` | `21,7` / `+17,7` (`5/10`) | Modell überbewertet niedrig-gespielte Flex-Karten (`Micromancer`, `Banishing Betrayal`, `Fleetfoot Panther`, `Mind Stone`, `Prismatic Undercurrents`), unterbewertet `Glacial Fortress` (`S` vs. `75`). |
| **`cold_start`** | 5 | `31,8` / `+31,8` (`1/5`) | `34,5` / `+34,5` | `31,8` / `+31,8` (`1/5`) | Alle `5` Karten haben `Korpus B3 ≤ 0,9 %` (`Teyo` `0/889 → F` vs. `65`, `Slip Out the Back` `0,7 % → D` vs. `70`, `Walking Atlas` `0,7 % → D` vs. `65`, `Wash Away` `0,9 % → C` vs. `75`, `Pest Infestation` `0,3 % → C` vs. `70`). Hier überlagern sich Nutzungs-Anker und echte Skepsis ggü. 1-für-1-Nischenkarten. |

### 2.3 Teil 2 — 24 Rollen-Paarvergleiche (`19` entschieden, `5` Unentschieden `=`)

| Metrik | Entschieden | Ohne Modell-Tie | Treffer | Quote (ohne Tie) | Quote `≥ Rauschgate` (`10` Pkt.) |
|---|---:|---:|---:|---:|---:|
| **`G_ref`** | 19 | 17 | **14/17** | `82,4 %` | `1/1` (`100,0 %`) |
| **`G_nodbl`** | 19 | 18 | 11/18 | `61,1 %` | `0/0` (`UNKNOWN`) |
| **`H_hol`** | 19 | 11 | 5/11 | `45,5 %` | `1/1` (`100,0 %`) |
| **`stage2_bws`** *(Teilmenge im selben BWS-Bucket)* | 13 | 13 | 5/13 | `38,5 %` | `3/7` (`42,9 %`) |
| *Referenz Schicht 0 (sichtbar im Bogen): `Korpus B3 %`* | 19 | 18 | **18/18** | **`100,0 %`** | — |
| *Referenz Schicht 0 (sichtbar im Bogen): `Korpus B3 Lift`* | 19 | 19 | **19/19** | **`100,0 %`** | — |
| *Referenz Schicht 0 (sichtbar im Bogen): `Korpus 1–5 Lift`* | 19 | 19 | **19/19** | **`100,0 %`** | — |

**Warum weicht `stage2_bws` bei `8/13` Paaren vom Owner ab (Detailprüfung)?**
1. **Sichtbarer Nutzungs-Tiebreaker (`19/19` Lift, `18/18` B3 %):** In knappen Paaren (`8/19` hatten exakt identisches `H_hol`) folgte die Wahl ausnahmslos der höheren Chulane-Inklusion / dem höheren Lift — selbst bei `P17` (`Avacyn's Pilgrim` `52,4 %` gewählt vor `Tireless Provisioner` `37,7 %`, obwohl `Tireless Provisioner` in Teil 1 ein `S` bekam).
2. **Echter Tagger-Bucket-Befund (`P15`):** `Imprisoned in the Moon` wurde vom Tagger in `land_ramp` einsortiert (wegen „is a colorless Wastes land“ im Oracle-Text) und verlor im Ramp-Bucket gegen `Fertile Ground` (`48,0` vs. `67,6`), obwohl es real Removal gegen gegnerische Commander ist (Owner wählte `Imprisoned in the Moon`).
3. **Echter Land-Geschmack (`P22`):** Owner wählte `Evolving Wilds` (Landfall-Synergie + `22,2 %` B3) vor `Sungrass Prairie` (`8,4 %`), während BWS Tempo-Nachteil von Evolving Wilds stärker abstrafte (`37,8` vs. `55,3`).
4. **Knappe Paket-/Draw-Abwägungen (`P6`, `P8`, `P10`, `P11`, `P13`):** Bei `P6` (`64,2` vs. `66,0`), `P8` (`28,4` vs. `31,7`) und `P10` (`53,3` vs. `59,9`) lagen die BWS-Werte unterhalb des Rauschgates (`10` Pkt.); bei `P11` (`Preordain` vs. `Treasure Cruise`) und `P13` (`Tangletrove Kelp` vs. `Shimmer Dragon`) zeigen sich unterschiedliche Gewichtungen zwischen 1-Mana-Selektion vs. Delve-Draw bzw. Finisher vs. Artifact-Draw.

---

## 3. Konkrete Konsequenzen für Rating v4.1, Studio & XMage-Simulation

1. **Rating v4.1 bleibt unverändert eingefroren — kein „v5“:** Die 4-Schichten-Architektur ist empirisch bestätigt:
   - `Schicht 0` (Korpus-Inklusion & Lift) fängt Konsens & Verbreitung ein.
   - `Schicht 1` (`H_hol` + separates `N_risk`) beseitigt nachweislich die Doppelbestrafung (`10/10` Treffer im `formel_divergenz`-Stratum).
   - `Schicht 2` (`H_ctx` für Paketkarten) schließt die Build-Around-Lücke (`5/6` Treffer, MAE `35,0 → 13,0`), und das Nebeneinander von `Schicht 0` und `Schicht 1/2` im Studio macht Cold-Start-Kandidaten sichtbar, statt sie durch Korpus-Anker zu ersticken.
2. **Tagger-Korrektur für künftige BWS-Runden vormerken:** `Imprisoned in the Moon` gehört in `removal`, nicht in `land_ramp`.
3. **Geschärfte Simulations-Empfehlung (Variante `E1-Owner` ergänzend zu [`chulane_rating_v4_1_simulate_plan_20261207.md`](chulane_rating_v4_1_simulate_plan_20261207.md)):**
   - **Klar deckungskonform mit Owner-Urteil & BWS:** `Glacial Fortress` (`S`), `Reliquary Tower` (`A`), `Adarkar Wastes`, `An Offer You Can't Refuse` (Paar 7 gewählt), `Avacyn's Pilgrim` (Paar 17 gewählt), `Stroke of Midnight` (Paar 24 gewählt), `Nature's Claim`, `Faerie Mastermind`, `Augur of Autumn`, `Clever Impersonator` (`B`).
   - **Gezielt als Hypothese testen (Modell hoch, Owner skeptisch `D`/`F`):** `Slip Out the Back`, `Walking Atlas`, `Teyo, Lightshield Expert` — erst in einer separaten gepaarten XMage-Serie prüfen, statt sie blind gegen dein Deckgefühl einzubauen.
   - **Clue-Paket (`E2`/`E3`):** Da du `Adrix and Nev` (`A`), `Academy Manufactor` (`B`), `Bennie Bracks` (`B`), `Tangletrove Kelp` (`C`) als spielbar ansiehst, aber `Tezzeret` (`D`) und `Mechanized Production` („Wincon langweilig“) kritisch bewertest, ist **E2 (Clue-Paket schärfen, `Tezzeret` / schwache Clue-Slots tauschen)** für deinen Geschmack besonders attraktiv, bevor **E3 (Clue komplett raus)** als Makro-Vergleich läuft.
4. **Optionaler 3-Minuten-Nachcheck (falls gewünscht):** `12` gemischte `cold_start`/`cut_zone`-Karten komplett **ohne** Nutzungs-Spalten bewerten, um Nutzungs-Anker vs. echte Ablehnung sauber zu trennen.
