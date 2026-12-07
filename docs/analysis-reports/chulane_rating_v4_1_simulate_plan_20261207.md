# XMage-Simulationsplan (Schicht 3, `SIMULATE`): Chulane Deck-Upgrades & Clue-Paket-Test

- **Stand:** 2026-12-07 | `Refs #2108`
- **Gegenstand:** Aktives Owner-Deck [`data/decks/chulane_current.txt`](../../data/decks/chulane_current.txt) (`100` Karten, `83` eindeutige Namen inkl. `8 Forest`, `8 Island`, `4 Plains`; `79` Nicht-Standardland-Karten in `card_understanding_v4.jsonl`).
- **Bracket-3-Rahmen:** Aktuell **`2 / 3` Game Changers** (`Crop Rotation`, `Farewell`; auf der Bank liegt als einziger weiterer Game Changer im 922-Pool `Narset, Parter of Veils`). **Kein** Experiment überschreitet das Budget von `3` Game Changers.
- **Evidenz-Status:** Alle unten genannten Kartenwerte stammen direkt aus den eingefrorenen Rating-v4.1-Dateien (`card_understanding_v4.jsonl`, `bws_fit_results.json`, `context_addon_summary.json`, Klasse `URTEIL`). Die Experimente selbst sind **`NOT_RUN`** (in der Cloud-VM ist `COMMANDER_LAB_XMAGE_BRIDGE_CMD` nicht gesetzt und kein XMage-Bridge-JAR gebaut). Alle späteren Messungen bleiben strikt **`SIMULATED_RESULT`** (Reifegrad maximal **R1**, solange keine Kontrollen, Kartenkompetenz-Prüfung, Pilot-Audit und Owner-Freigabe für R2/R3 vorliegen; `AGENTS.md` §1) und fließen **niemals** als Gewicht in die Tierliste ein.

---

## 1. Ausführungs-Rahmen im lokalen Studio (`SIMULATE`)

1. **Vorab-Pflichtcheck (C-3 Simulator-Readiness):** Vor jedem Serienstart im Studio (`src/commander_lab/studio/paired_series.py`) prüfen, ob alle neuen Bank-Karten in der gepinnten XMage-Engine unterstützt und fehlerfrei spielbar sind (fehlende/unsichere Karten nicht stillschweigend ersetzen — fail-closed `UNKNOWN`).
2. **Gepaartes A/B-Design:** Identische Seeds, identische Sitzpositionen (`4` Spieler Standard; optional `5–6` gemäß E16), identischer Gegner-Pod, sequentielle O'Brien-Fleming-Looks (`paired_series.py`).
3. **Vermeidung von Störgrößen:** Immer genau **eine** Hypothese gegen die unveränderte Basis (`A = chulane_current.txt`) testen — niemals E1 und E3 ungetrennt vermischen.
4. **Erste Empfehlung für den Start:** Zuerst **E1** (saubere Effizienz-/Manabasis-Upgrades bei unverändertem Clue-Paket), danach **E2** (Clue-Paket intern schärfen) und erst als strategische Grundsatzfrage **E3** (Clue-Paket komplett raus vs. reiner Chulane-Value-/Blink-Kern).

---

## 2. Experiment E1 — Non-Paket-Kern-Upgrades (`10 × 1-für-1`, Clue-Paket bleibt intakt)

**Hypothese:** Die stärksten eigenen Bank-Karten aus dem rollen-internen `PRePair`-BWS (`ρ = 0,9278`) senken die Manakurve drastisch (**`-17` Mana-Wert** über die `7` Nicht-Land-Täusche) und beschleunigen die Manabasis (`3` getappte Länder raus), **ohne** das Clue-/Artifact-Token-Subpaket oder die Anzahl der Board Wipes (`2`: `Farewell`, `Fumigate`) anzutasten. Game Changers bleiben **`2 / 3`**.

| # | Slot / Rolle | Raus (`chulane_current.txt`) | MV | `H_hol` | BWS BT-Anker `[95%-KI]` | Rein (eigene Bank) | MV | `H_hol` | BWS BT-Anker `[95%-KI]` | Δ BT | Δ MV |
|---:|---|---|---:|---:|---|---|---:|---:|---|---:|---:|
| 1 | `lands` | **Terramorphic Expanse** | 0 | 45 | `#21/21` `35,6` `[29,0; 40,1]` | **Adarkar Wastes** | 0 | 75 | `#2/21` `83,0` `[73,6; 87,8]` | `+47,4` | `0` |
| 2 | `lands` | **Evolving Wilds** | 0 | 45 | `#20/21` `37,8` `[31,9; 44,1]` | **Glacial Fortress** | 0 | 75 | `#4/21` `77,4` `[71,2; 81,5]` | `+39,6` | `0` |
| 3 | `lands` | **Temple of Enlightenment** | 0 | 45 | `#19/21` `43,5` `[40,1; 49,9]` | **Demolition Field** | 0 | 60 | `#8/21` `69,0` `[67,3; 76,1]` | `+25,5` | `0` |
| 4 | `counterspell` | **Voracious Greatshark** | 5 | 40 | `#11/11` `42,3` `[39,0; 47,5]` | **An Offer You Can't Refuse** | 1 | 80 | `#1/11` `91,2` `[86,8; 92,6]` | `+48,9` | `-4` |
| 5 | `removal` | **Angel of Finality** | 4 | 40 | `#24/24` `40,3` `[35,5; 50,6]` | **Nature's Claim** | 1 | 80 | `#2/24` `84,6` `[71,3; 87,1]` | `+44,3` | `-3` |
| 6 | `mana_dork` | **Noxious Newt** | 2 | 55 | `#10/14` `59,8` `[55,6; 65,8]` | **Avacyn's Pilgrim** | 1 | 85 | `#2/14` `88,8` `[83,8; 90,7]` | `+29,0` | `-1` |
| 7 | `card_advantage` | **Cloudblazer** | 5 | 45 | `#19/33` `53,4` `[47,5; 62,1]` | **Faerie Mastermind** | 2 | 80 | `#2/33` `88,3` `[71,9; 90,2]` | `+34,9` | `-3` |
| 8 | `card_advantage` | **Detective of the Month** | 3 | 45 | `#6/9` `42,7` `[36,4; 46,9]` *(payoff)* | **Augur of Autumn** | 3 | 80 | `#4/33` `78,9` `[66,9; 89,3]` | *cross* | `0` |
| 9 | `land_ramp` | **Environmental Scientist** | 2 | 50 | `#22/25` `49,1` `[44,5; 54,0]` | **Walking Atlas** | 2 | 65 | `#6/25` `76,0` `[72,2; 83,1]` | `+26,9` | `0` |
| 10 | `protection` | **Koma, Cosmos Serpent** | 7 | 70 | `#11/13` `51,6` `[47,4; 56,1]` | **Slip Out the Back** | 1 | 70 | `#2/13` `77,5` `[70,0; 80,8]` | `+25,9` | `-6` |

- *Hinweis zu Slot 3 (`Temple of Enlightenment` → `Demolition Field`):* Prüfen, ob die `{W}/{U}`-Farbquellen-Bilanz (hypergeometrische On-Time-Castability, Schicht 0) stabil bleibt; sonst `Demolition Field` gegen ein farbloses/schwächeres Utility-Land tauschen.
- *Hinweis zu Slot 10 (`Koma, Cosmos Serpent`):* Koma wurde vom Tagger im Bucket `protection` einsortiert, übernimmt real aber auch Finisher-Aufgaben. Falls die Finisher-Dichte sinkt, als **Sensitivität E1b** `Fumigate` (`H_hol = 30`, `N_risk = 85`, MV 5) → **Beast Within** (`H_hol = 80`, `BT = 82,5`, MV 3) separat testen (reduziert Board Wipes von `2` auf `1`).
- *Hinweis zu Graveyard-Hate (Slot 5):* Mit `Angel of Finality` entfällt eine Friedhofs-Antwort; bei friedhofslastigem Gegner-Pod im Hinterkopf behalten.

---

## 3. Experiment E2 — Clue-/Artifact-Token-Paket intern schärfen (`4 × 1-für-1`)

**Hypothese:** Die `4` schwächsten Clue-/Token-Karten im Deck erreichen selbst **mit** aktivem Subpaket nur `H_ctx ≤ 50`. Der Tausch gegen die `3` stärksten Clue-/Token-Bankkarten aus dem Kontext-Add-on (`H_ctx = 55–70`) plus `Counterspell` stärkt die Paket-Identität gezielt. Ausgangsbasis: entweder Original `chulane_current.txt` oder Gewinner aus E1. Game Changers bleiben **`2 / 3`**.

| # | Raus (`paket_abhaengig`, `H_ctx ≤ 50`) | MV | `H_hol` | `H_ctx` (Δ) | Rein (eigene Bank) | MV | `H_hol` | `H_ctx` (Δ) / BWS |
|---:|---|---:|---:|---|---|---:|---:|---|
| 1 | **Serene Sleuth** | 2 | 40 | `45` (`+5`) | **Junk Winder** | 7 | 30 | **`70` (`+40`)** *(Affinity-ähnliche Token-Kostenreduktion)* |
| 2 | **Open the Armory** | 2 | 25 | `45` (`+20`) | **Idol of Oblivion** | 2 | 30 | **`60` (`+30`)** |
| 3 | **Erdwal Illuminator** | 2 | 15 | `50` (`+35`) | **Innocuous Researcher** | 4 | 30 | **`55` (`+25`)** *(Hinweis: `N_risk = 60`)* |
| 4 | **Killer Service** | 3 | 30 | `50` (`+20`) | **Counterspell** | 2 | 80 | BWS `counterspell #2/11`, `BT = 82,2` `[78,1; 85,1]` |

- *C-3-Hinweis:* `Junk Winder` (Kostenreduktion + Tap-Trigger) und `Innocuous Researcher` (Parley/Investigate) vorab besonders auf saubere XMage-Umsetzung prüfen.

---

## 4. Experiment E3 — Makro-Architektur: Clue-Paket raus (`12 × 1-für-1`) vs. Value-/Blink-Kern

**Hypothese:** Genau diese Grundsatzfrage kann kein Einzelkarten-Rating allein lösen: Trägt das Clue-/Artifact-Token-Paket im echten 4-Spieler-Spiel seine hohe interne Synergie (`H_ctx = 65–85`), oder gewinnt ein reiner Chulane-Value-/Blink-Kern konstanter?
- **Behalten** werden die `4` eigenständig starken Clue-/Token-Karten (`Lonis, Cryptozoologist`, `Tireless Tracker`, `Tireless Provisioner`, `Bennie Bracks, Zoologist` sowie `Wavesifter`).
- **Ausgetauscht** werden `12` stark paketabhängige Karten (`12` aus `chulane_current.txt`) gegen `12` disjunkte Top-BWS-Bankkarten (überlappungsfrei zu **E1**!). Game Changers bleiben **`2 / 3`**.

| # | Raus (Clue-Paket, `12`) | MV | `H_hol` | `H_ctx` | Rein (Value-/Blink-Bank, `12`) | MV | `H_hol` | BWS Slot & BT-Anker |
|---:|---|---:|---:|---:|---|---:|---:|---|
| 1 | **Tangletrove Kelp** | 7 | 15 | 65 | **Counterspell** | 2 | 80 | `counterspell #2/11` (`82,2`) |
| 2 | **Mechanized Production** | 4 | 15 | 65 | **Dovin's Veto** | 2 | 80 | `counterspell #4/11` (`73,6`) |
| 3 | **Shimmer Dragon** | 6 | 15 | 75 | **Beast Within** | 3 | 80 | `removal #3/24` (`82,5`) |
| 4 | **Erdwal Illuminator** | 2 | 15 | 50 | **Stroke of Midnight** | 3 | 70 | `removal #4/24` (`76,9`) |
| 5 | **Tezzeret, Betrayer of Flesh** | 4 | 20 | 70 | **Vizier of the Menagerie** | 4 | 75 | `card_advantage #5/33` (`77,2`) |
| 6 | **Open the Armory** | 2 | 25 | 45 | **Priest of Titania** | 2 | 80 | `mana_dork #6/14` (`72,0`) |
| 7 | **Academy Manufactor** | 3 | 30 | 85 | **Skyshroud Claim** | 4 | 65 | `land_ramp #8/25` (`72,2`) |
| 8 | **Killer Service** | 3 | 30 | 50 | **Farseek** | 2 | 70 | `land_ramp #9/25` (`69,9`) |
| 9 | **Adrix and Nev, Twincasters** | 4 | 35 | 80 | **Kor Skyfisher** | 2 | 80 | `bounce_engine #3/5` (`76,0`) |
| 10 | **Whirler Rogue** | 4 | 40 | 60 | **Clever Impersonator** | 4 | 70 | `utility_flex #1/10` (`71,2`) |
| 11 | **Serene Sleuth** | 2 | 40 | 45 | **Tam, Mindful First-Year** | 2 | 65 | `protection #3/13` (`71,9`) |
| 12 | **Ethereal Investigator** | 4 | 55 | 75 | **Jolrael, Mwonvuli Recluse** | 2 | 55 | `payoff_token #3/9` (`57,7`) |

- **Mana-Wert-Effekt E3:** `45` (raus) → `32` (rein), **`-13` Gesamt-MV** (zusätzlich zu `-17` aus E1, falls kombiniert).
- **Wichtige Interpretationsregel:** Wenn **E3** in der KI-Simulation gewinnt, vorher prüfen, ob die Engine-Piloten das Clue-Paket (`Shimmer Dragon`, `Academy Manufactor`, `Mechanized Production`, `Tezzeret`) kompetent aktivieren — ohne Pilot-Audit bleibt das Ergebnis **`R1`** (`SIMULATED_RESULT`), nicht automatisch ein Beweis gegen Clue-Spaß/Stärke am echten Tisch!

---

## 5. Checkliste vor/nach dem Lauf

- [ ] Owner-Kalibrationsbogen [`chulane_owner_kalibration_20261207.md`](chulane_owner_kalibration_20261207.md) ausfüllen und mit `python3 scripts/analysis/rating_v4_stage2_bws.py score-owner-sheet` auswerten (ergänzt die Simulation um deinen echten Bracket-3-Zielgeschmack).
- [ ] C-3 Readiness-Audit im lokalen Studio für jede Ziel-Revision ausführen (Deck-Größe `= 100`, Game Changers `≤ 3`, XMage-Kartenunterstützung prüfen).
- [ ] Gepaarte Serie `A vs. B` (gleiche Seeds, gleiche Sitze) starten: zuerst **E1**, dann **E2**, dann **E3**.
- [ ] Ergebnis als `SIMULATED_RESULT` (mit exaktem `n/N`, Konfidenzintervall, Seed-Bereich und `bridge_jar_sha256`) im Studio-Deckbuilder dokumentieren — **nicht** in der Tierliste verrechnen.
