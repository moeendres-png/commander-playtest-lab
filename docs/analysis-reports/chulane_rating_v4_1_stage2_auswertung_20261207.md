# Chulane Rating v4.1 — Schicht-2-Auswertung: Kontext-Add-on & Rollen-internes PRePair-BWS

- **Stand:** 2026-12-07 | `Refs #2108` | **Evidenzklasse:** `URTEIL` (`DIRECTLY_VERIFIED` aus isolierten blinden Läufen; **nicht** gegen Spielergebnisse validiert, kein Stärke-Index-Gewicht)
- **Commander / Kohorte:** *Chulane, Teller of Tales* · 4-Spieler-Commander · Bracket 3 (`upgraded`) · eigener 922-Karten-Pool (ohne Preise, ohne Nutzungsdaten in den Prompts)
- **Abdeckung Kontext-Add-on (Clue-/Artifact-Token-Subpaket):** `23/23` Karten × `3` unabhängige blinde Pässe (`0` Schema-/Leak-Fehler)
- **Abdeckung Rollen-BWS:** `12/12` Buckets · `24/24` Pässe · `354` Tupel · `1762` implizite Paarvergleiche
- **Mittlere Split-Half-Spearman-Reliabilität (Pass 1 vs. Pass 2, `n = 11` Buckets mit >= 3 Karten & 2 Pässen):** **`0.9278`** (zum Vergleich: lokale Pointwise-`ICC` auf Rängen 70–130 in Schicht 1 war `0,447`!)
- **Familien- & Isolations-Hinweis (`AGENTS.md` §4 & §7):** Alle Schicht-2-Instanzen liefen isoliert in opaquen `/tmp`-Ordnern (Dateisystem-Grenze per Anweisung, keine OS-Sandbox; `0` Schema-Fehler, `0` Score-/Referenz-Leaks in allen `354/354` BWS-Tupeln und `69/69` Kontext-Zeilen). `3/3` Kontext-Pässe und `16/24` BWS-Pässe meldeten per Abschlussnachricht `run_command = 0`; die übrigen `8/24` BWS-Pässe (`card_advantage P1/P2`, `land_ramp P1/P2`, `lands P1`, `mana_dork P1/P2`, `protection P2`) schrieben ihre vollständigen, per `validate-bws` fehlerfreien `output.jsonl`-Dateien vor einer Kontingent-Pause, bevor die Abschlussnachricht gesendet wurde (Werkzeugzähler dort `UNKNOWN`, Stichprobe der Begründungen inhaltlich geprüft). Familien-Unabhängigkeit zwischen den Läufen ist **`UNKNOWN`**; für echten Fremdfamilien-Dissens oder Spielstärke-Nachweis bleiben Schicht-3-Owner-Kalibration & XMage-Simulation (`SIMULATE`, R0–R3) maßgeblich.

---

## 1. Sub-Paket-Kontext-Add-on: Clue / Artifact-Token (`n = 23`, 3 blinde Pässe)

Bedingte Bewertung **unter der Annahme**, dass das aktive Clue-/Artifact-Token-Subpaket (~15–18 Slots aus `data/decks/chulane_current.txt`) im Deck bleibt. **Überschreibt das Standalone-Urteil `H_hol` niemals** — beide Werte stehen nebeneinander.

| Karte | Im akt. Deck | `H_hol` (Standalone) | `H_ctx` (Median, 3 Pässe) | `ΔH` | Einzelpässe | Spanne | `K3 -> K3_ctx` | Paket-Rolle |
|---|:---:|---:|---:|---:|---|---:|---|---|
| **Shimmer Dragon** | ja | 15 | **75** | `+60` | `[70, 75, 75]` | 5 | `-10 -> +30` | `strong_payoff` |
| **Academy Manufactor** | ja | 30 | **85** | `+55` | `[85, 90, 85]` | 5 | `-10 -> +40` | `strong_payoff` |
| **Tezzeret, Betrayer of Flesh** | ja | 20 | **70** | `+50` | `[70, 70, 70]` | 0 | `-15 -> +25` | `strong_payoff` |
| **Mechanized Production** | ja | 15 | **65** | `+50` | `[65, 65, 65]` | 0 | `-15 -> +25` | `strong_payoff` |
| **Tangletrove Kelp** | ja | 15 | **65** | `+50` | `[65, 65, 60]` | 5 | `-10 -> +25` | `strong_payoff` |
| **Adrix and Nev, Twincasters** | ja | 35 | **80** | `+45` | `[80, 80, 75]` | 5 | `-5 -> +30` | `strong_payoff` |
| **Junk Winder** | nein | 30 | **70** | `+40` | `[70, 75, 70]` | 5 | `-10 -> +30` | `strong_payoff` |
| **Erdwal Illuminator** | ja | 15 | **50** | `+35` | `[50, 55, 50]` | 5 | `-5 -> +20` | `moderate_boost` |
| **Bennie Bracks, Zoologist** | ja | 45 | **75** | `+30` | `[75, 75, 80]` | 5 | `+5 -> +25` | `strong_payoff` |
| **Idol of Oblivion** | nein | 30 | **60** | `+30` | `[60, 65, 60]` | 5 | `-10 -> +20` | `strong_payoff` |
| **Innocuous Researcher** | nein | 30 | **55** | `+25` | `[55, 55, 55]` | 0 | `-10 -> +20` | `moderate_boost` |
| **Ethereal Investigator** | ja | 55 | **75** | `+20` | `[75, 70, 75]` | 5 | `+15 -> +25` | `core_enabler` |
| **Whirler Rogue** | ja | 40 | **60** | `+20` | `[60, 60, 60]` | 0 | `+10 -> +20` | `moderate_boost` |
| **Killer Service** | ja | 30 | **50** | `+20` | `[50, 55, 50]` | 5 | `+0 -> +15` | `moderate_boost` |
| **Open the Armory** | ja | 25 | **45** | `+20` | `[45, 50, 40]` | 10 | `-10 -> +5` | `moderate_boost` |
| **Follow the Bodies** | nein | 30 | **45** | `+15` | `[45, 55, 45]` | 10 | `-10 -> +15` | `moderate_boost` |
| **Armed with Proof** | nein | 25 | **40** | `+15` | `[40, 40, 40]` | 0 | `-5 -> +10` | `moderate_boost` |
| **Lonis, Cryptozoologist** | ja | 75 | **85** | `+10` | `[85, 85, 90]` | 5 | `+25 -> +35` | `core_enabler` |
| **Tireless Tracker** | ja | 80 | **85** | `+5` | `[90, 85, 85]` | 5 | `+25 -> +35` | `core_enabler` |
| **Wavesifter** | ja | 55 | **60** | `+5` | `[60, 60, 65]` | 5 | `+20 -> +20` | `moderate_boost` |
| **Serene Sleuth** | ja | 40 | **45** | `+5` | `[40, 45, 45]` | 5 | `+15 -> +10` | `moderate_boost` |
| **Curiosity Crafter** | nein | 30 | **35** | `+5` | `[35, 40, 35]` | 5 | `-5 -> +5` | `minimal_change` |
| **Plan for All Outcomes** | nein | 35 | **30** | `-5` | `[25, 30, 30]` | 5 | `-15 -> -10` | `minimal_change` |

---

## 2. Rollen-internes `PRePair`-BWS — Bucket-Übersicht (`n = 178` Shortlist)

| Bucket (Deck-Slot) | Karten | Pässe | Tupel | Impl. Paare | Split-Half Spearman (`P1` vs. `P2`) | #1 im Slot | Stärkste Bank-Karte (nicht im Deck) |
|---|---:|---|---:|---:|---:|---|---|
| `board_wipe` | 2 | `[1, 2]` | 2 | 2 | n/a (`k=2`) | **Farewell** (`65.0`) | *(alle im Deck)* |
| `bounce_engine` | 5 | `[1, 2]` | 10 | 50 | `1.0000` | **Shrieking Drake** (`97.3`) | **Kor Skyfisher** (`#3`, BT `76.0`) |
| `card_advantage` | 33 | `[1, 2]` | 66 | 330 | `0.9388` | **Tatyova, Benthic Druid** (`97.5`) | **Faerie Mastermind** (`#2`, BT `88.3`) |
| `counterspell` | 11 | `[1, 2]` | 22 | 110 | `0.9091` | **An Offer You Can't Refuse** (`91.2`) | **An Offer You Can't Refuse** (`#1`, BT `91.2`) |
| `land_ramp` | 25 | `[1, 2]` | 50 | 250 | `0.9685` | **Wood Elves** (`86.3`) | **Walking Atlas** (`#6`, BT `76.0`) |
| `lands` | 21 | `[1, 2]` | 42 | 210 | `0.9753` | **Command Tower** (`91.7`) | **Adarkar Wastes** (`#2`, BT `83.0`) |
| `mana_dork` | 14 | `[1, 2]` | 28 | 140 | `0.8286` | **Tireless Provisioner** (`98.5`) | **Avacyn's Pilgrim** (`#2`, BT `88.8`) |
| `mana_rock` | 11 | `[1, 2]` | 22 | 110 | `0.9818` | **Sol Ring** (`92.8`) | **Talisman of Progress** (`#5`, BT `73.2`) |
| `payoff_token` | 9 | `[1, 2]` | 18 | 90 | `0.9500` | **Felidar Retreat** (`78.2`) | **Jolrael, Mwonvuli Recluse** (`#3`, BT `57.7`) |
| `protection` | 13 | `[1, 2]` | 26 | 130 | `0.9066` | **Lightning Greaves** (`78.2`) | **Slip Out the Back** (`#2`, BT `77.5`) |
| `removal` | 24 | `[1, 2]` | 48 | 240 | `0.8800` | **Swords to Plowshares** (`91.6`) | **Nature's Claim** (`#2`, BT `84.6`) |
| `utility_flex` | 10 | `[1, 2]` | 20 | 100 | `0.8667` | **Clever Impersonator** (`71.2`) | **Clever Impersonator** (`#1`, BT `71.2`) |

---

## 3. Vollständige Slot-Ranglisten (Bradley-Terry MAP MLE, prior = 0,25, Bootstrap 95%-KI)

### `board_wipe` (`n = 2`, Pässe `[1, 2]`, `2` Tupel)

| Rang | Karte | Im Deck | `H_hol` | `G_ref` | BT-Anker | 95%-Bootstrap-KI | BWS-Score | Best / Worst / Ersch. |
|---:|---|:---:|---:|---:|---:|---|---:|---|
| 1 | **Farewell** | ja | 65 | 51.80 | **65.0** | `[65.0; 65.0]` | `+1.00` | 2 / 0 / 2 |
| 2 | **Fumigate** | ja | 30 | 1.95 | **30.0** | `[30.0; 30.0]` | `-1.00` | 0 / 2 / 2 |

### `bounce_engine` (`n = 5`, Pässe `[1, 2]`, `10` Tupel, Split-Half `rho = 1.0000`)

| Rang | Karte | Im Deck | `H_hol` | `G_ref` | BT-Anker | 95%-Bootstrap-KI | BWS-Score | Best / Worst / Ersch. |
|---:|---|:---:|---:|---:|---:|---|---:|---|
| 1 | **Shrieking Drake** | ja | 95 | 100.00 | **97.3** | `[96.1; 98.3]` | `+1.00` | 8 / 0 / 8 |
| 2 | **Whitemane Lion** | ja | 85 | 95.20 | **83.5** | `[79.3; 85.6]` | `+0.25` | 2 / 0 / 8 |
| 3 | **Kor Skyfisher** | nein | 80 | 89.65 | **76.0** | `[72.4; 79.7]` | `+0.00` | 0 / 0 / 8 |
| 4 | **Fleetfoot Panther** | ja | 65 | 69.50 | **68.5** | `[66.5; 73.2]` | `-0.25` | 0 / 2 / 8 |
| 5 | **Stormfront Riders** | nein | 55 | 52.20 | **54.7** | `[53.6; 55.8]` | `-1.00` | 0 / 8 / 8 |

### `card_advantage` (`n = 33`, Pässe `[1, 2]`, `66` Tupel, Split-Half `rho = 0.9388`)

| Rang | Karte | Im Deck | `H_hol` | `G_ref` | BT-Anker | 95%-Bootstrap-KI | BWS-Score | Best / Worst / Ersch. |
|---:|---|:---:|---:|---:|---:|---|---:|---|
| 1 | **Tatyova, Benthic Druid** | ja | 85 | 88.70 | **97.5** | `[82.8; 98.2]` | `+1.00` | 8 / 0 / 8 |
| 2 | **Faerie Mastermind** | nein | 80 | 84.30 | **88.3** | `[71.9; 90.2]` | `+0.62` | 5 / 0 / 8 |
| 3 | **Tireless Tracker** | ja | 80 | 83.65 | **83.2** | `[69.1; 87.8]` | `+0.50` | 4 / 0 / 8 |
| 4 | **Augur of Autumn** | nein | 80 | 82.95 | **78.9** | `[66.9; 89.3]` | `+0.50` | 4 / 0 / 8 |
| 5 | **Vizier of the Menagerie** | nein | 75 | 79.60 | **77.2** | `[70.7; 85.5]` | `+0.75` | 6 / 0 / 8 |
| 6 | **Veil of Summer** | ja | 80 | 78.60 | **70.4** | `[63.0; 74.8]` | `+0.25` | 2 / 0 / 8 |
| 7 | **Dig Through Time** | nein | 60 | 56.70 | **70.0** | `[63.7; 82.1]` | `+0.50` | 6 / 2 / 8 |
| 8 | **Lonis, Cryptozoologist** | ja | 75 | 78.25 | **69.3** | `[61.9; 74.8]` | `+0.38` | 3 / 0 / 8 |
| 9 | **Lead the Stampede** | nein | 55 | 57.55 | **66.9** | `[63.3; 81.0]` | `+0.88` | 7 / 0 / 8 |
| 10 | **Hydroid Krasis** | nein | 65 | 64.40 | **66.0** | `[62.6; 71.8]` | `+0.25` | 3 / 1 / 8 |
| 11 | **Treasure Cruise** | nein | 60 | 55.40 | **62.9** | `[53.5; 70.6]` | `+0.00` | 2 / 2 / 8 |
| 12 | **Finale of Revelation** | nein | 55 | 53.70 | **61.9** | `[58.5; 72.5]` | `+0.50` | 4 / 0 / 8 |
| 13 | **Helpful Hunter** | ja | 60 | 67.80 | **59.6** | `[55.6; 62.9]` | `-0.12` | 0 / 1 / 8 |
| 14 | **Teferi's Ageless Insight** | nein | 65 | 66.80 | **57.6** | `[55.4; 61.0]` | `+0.12` | 1 / 0 / 8 |
| 15 | **Ethereal Investigator** | ja | 55 | 57.65 | **57.5** | `[51.6; 66.5]` | `+0.25` | 3 / 1 / 8 |
| 16 | **Narset, Parter of Veils** | nein | 55 | 42.25 | **56.8** | `[51.7; 66.9]` | `+0.38` | 3 / 0 / 8 |
| 17 | **Durnan of the Yawning Portal** | nein | 60 | 59.20 | **55.5** | `[49.6; 60.1]` | `-0.25` | 0 / 2 / 8 |
| 18 | **Wavesifter** | ja | 55 | 59.40 | **54.5** | `[48.3; 62.0]` | `+0.12` | 3 / 2 / 8 |
| 19 | **Cloudblazer** | ja | 45 | 52.65 | **53.4** | `[47.5; 62.1]` | `+0.12` | 1 / 0 / 8 |
| 20 | **Spectral Sailor** | ja | 55 | 61.05 | **51.6** | `[47.0; 57.5]` | `-0.25` | 1 / 3 / 8 |
| 21 | **Fierce Empath** | nein | 55 | 58.05 | **48.4** | `[44.3; 51.8]` | `-0.25` | 0 / 2 / 8 |
| 22 | **Preordain** | nein | 55 | 67.35 | **46.0** | `[37.5; 51.0]` | `-0.62` | 0 / 5 / 8 |
| 23 | **Dundoolin Weaver** | nein | 55 | 59.90 | **44.5** | `[36.5; 48.8]` | `-0.50` | 0 / 4 / 8 |
| 24 | **Psychosis Crawler** | ja | 55 | 57.90 | **42.3** | `[34.3; 48.1]` | `-0.50` | 0 / 4 / 8 |
| 25 | **Nadir Kraken** | nein | 55 | 57.05 | **41.5** | `[33.6; 54.0]` | `-0.25` | 0 / 2 / 8 |
| 26 | **Serene Sleuth** | ja | 40 | 49.05 | **40.1** | `[32.8; 54.5]` | `-0.38` | 0 / 3 / 8 |
| 27 | **Trinket Mage** | nein | 55 | 53.40 | **39.3** | `[31.2; 50.7]` | `-0.38` | 0 / 3 / 8 |
| 28 | **Bennie Bracks, Zoologist** | ja | 45 | 47.25 | **35.6** | `[24.8; 47.1]` | `-0.50` | 0 / 4 / 8 |
| 29 | **Shimmer Dragon** | ja | 15 | 0.00 | **33.4** | `[25.3; 49.3]` | `-0.50` | 0 / 4 / 8 |
| 30 | **Tezzeret, Betrayer of Flesh** | ja | 20 | 3.05 | **31.7** | `[24.8; 50.1]` | `-0.38` | 0 / 3 / 8 |
| 31 | **Erdwal Illuminator** | ja | 15 | 8.30 | **28.4** | `[22.0; 53.6]` | `-0.38` | 0 / 3 / 8 |
| 32 | **Open the Armory** | ja | 25 | 17.40 | **20.8** | `[12.8; 25.9]` | `-0.88` | 0 / 7 / 8 |
| 33 | **Tangletrove Kelp** | ja | 15 | 0.00 | **14.1** | `[6.9; 21.6]` | `-1.00` | 0 / 8 / 8 |

### `counterspell` (`n = 11`, Pässe `[1, 2]`, `22` Tupel, Split-Half `rho = 0.9091`)

| Rang | Karte | Im Deck | `H_hol` | `G_ref` | BT-Anker | 95%-Bootstrap-KI | BWS-Score | Best / Worst / Ersch. |
|---:|---|:---:|---:|---:|---:|---|---:|---|
| 1 | **An Offer You Can't Refuse** | nein | 80 | 75.10 | **91.2** | `[86.8; 92.6]` | `+1.00` | 8 / 0 / 8 |
| 2 | **Counterspell** | nein | 80 | 78.60 | **82.2** | `[78.1; 85.1]` | `+0.62` | 5 / 0 / 8 |
| 3 | **Negate** | ja | 70 | 72.20 | **75.5** | `[71.1; 79.9]` | `+0.50` | 4 / 0 / 8 |
| 4 | **Dovin's Veto** | nein | 80 | 78.80 | **73.6** | `[68.1; 76.5]` | `+0.25` | 2 / 0 / 8 |
| 5 | **Arcane Denial** | ja | 80 | 76.85 | **69.2** | `[65.1; 72.7]` | `-0.12` | 0 / 1 / 8 |
| 6 | **Whirlwind Denial** | nein | 60 | 59.30 | **67.3** | `[65.4; 72.9]` | `+0.38` | 3 / 0 / 8 |
| 7 | **Wash Away** | nein | 75 | 73.65 | **62.9** | `[56.9; 65.7]` | `-0.50` | 0 / 4 / 8 |
| 8 | **Quandrix Charm** | nein | 55 | 57.15 | **59.9** | `[56.3; 64.5]` | `-0.12` | 0 / 1 / 8 |
| 9 | **Dispel** | nein | 50 | 56.95 | **53.3** | `[49.9; 60.4]` | `-0.25` | 0 / 2 / 8 |
| 10 | **Lavinia, Azorius Renegade** | nein | 60 | 65.50 | **52.5** | `[45.7; 58.3]` | `-0.75` | 0 / 6 / 8 |
| 11 | **Voracious Greatshark** | ja | 40 | 40.55 | **42.3** | `[39.0; 47.5]` | `-1.00` | 0 / 8 / 8 |

### `land_ramp` (`n = 25`, Pässe `[1, 2]`, `50` Tupel, Split-Half `rho = 0.9685`)

| Rang | Karte | Im Deck | `H_hol` | `G_ref` | BT-Anker | 95%-Bootstrap-KI | BWS-Score | Best / Worst / Ersch. |
|---:|---|:---:|---:|---:|---:|---|---:|---|
| 1 | **Wood Elves** | ja | 75 | 80.45 | **86.3** | `[81.0; 89.8]` | `+0.88` | 7 / 0 / 8 |
| 2 | **Nature's Lore** | ja | 80 | 83.85 | **85.3** | `[77.0; 89.5]` | `+0.75` | 6 / 0 / 8 |
| 3 | **Oracle of Mul Daya** | ja | 80 | 85.60 | **84.0** | `[73.8; 88.3]` | `+0.75` | 6 / 0 / 8 |
| 4 | **Sakura-Tribe Elder** | ja | 80 | 85.45 | **78.1** | `[71.7; 79.9]` | `+0.38` | 3 / 0 / 8 |
| 5 | **Horizon Explorer** | ja | 75 | 80.50 | **76.9** | `[69.4; 78.5]` | `+0.25` | 2 / 0 / 8 |
| 6 | **Walking Atlas** | nein | 65 | 72.00 | **76.0** | `[72.2; 83.1]` | `+0.50` | 5 / 1 / 8 |
| 7 | **Springbloom Druid** | ja | 70 | 77.80 | **75.2** | `[67.5; 80.7]` | `+0.38` | 4 / 1 / 8 |
| 8 | **Skyshroud Claim** | nein | 65 | 66.45 | **72.2** | `[70.1; 78.0]` | `+0.50` | 4 / 0 / 8 |
| 9 | **Farseek** | nein | 70 | 76.70 | **69.9** | `[64.2; 73.0]` | `-0.12` | 1 / 2 / 8 |
| 10 | **Cultivate** | nein | 65 | 70.45 | **67.6** | `[64.8; 70.6]` | `+0.00` | 0 / 0 / 8 |
| 11 | **Fertile Ground** | nein | 65 | 60.65 | **67.6** | `[63.9; 73.6]` | `+0.38` | 4 / 1 / 8 |
| 12 | **Shimmerwilds Growth** | nein | 55 | 56.90 | **65.8** | `[63.9; 71.3]` | `+0.38` | 3 / 0 / 8 |
| 13 | **Studious First-Year // Rampant Growth** | ja | 70 | 79.90 | **64.8** | `[62.4; 66.7]` | `-0.25` | 0 / 2 / 8 |
| 14 | **Harrow** | nein | 60 | 62.95 | **64.7** | `[61.6; 70.0]` | `+0.25` | 4 / 2 / 8 |
| 15 | **Zimone's Experiment** | nein | 60 | 59.15 | **61.1** | `[57.1; 65.2]` | `+0.00` | 1 / 1 / 8 |
| 16 | **Roiling Regrowth** | nein | 55 | 60.05 | **59.0** | `[57.8; 62.5]` | `+0.00` | 0 / 0 / 8 |
| 17 | **Prismatic Undercurrents** | nein | 60 | 66.15 | **58.6** | `[55.3; 60.6]` | `-0.38` | 0 / 3 / 8 |
| 18 | **Explore** | nein | 55 | 57.20 | **58.5** | `[56.6; 61.5]` | `-0.12` | 0 / 1 / 8 |
| 19 | **Crop Rotation** | ja | 75 | 75.15 | **57.5** | `[54.0; 61.9]` | `-0.62` | 0 / 5 / 8 |
| 20 | **Dawntreader Elk** | nein | 50 | 55.80 | **54.6** | `[50.3; 65.3]` | `-0.25` | 0 / 2 / 8 |
| 21 | **Exploration Broodship** | nein | 55 | 56.85 | **53.2** | `[48.6; 60.5]` | `-0.38` | 0 / 3 / 8 |
| 22 | **Environmental Scientist** | ja | 50 | 59.70 | **49.1** | `[44.5; 54.0]` | `-0.62` | 0 / 5 / 8 |
| 23 | **Imprisoned in the Moon** | nein | 65 | 64.75 | **48.0** | `[43.9; 52.4]` | `-1.00` | 0 / 8 / 8 |
| 24 | **Path to Exile** | nein | 90 | 88.65 | **46.5** | `[42.9; 55.0]` | `-0.62` | 0 / 5 / 8 |
| 25 | **Academy Manufactor** | ja | 30 | 13.85 | **39.3** | `[35.5; 44.2]` | `-1.00` | 0 / 8 / 8 |

### `lands` (`n = 21`, Pässe `[1, 2]`, `42` Tupel, Split-Half `rho = 0.9753`)

| Rang | Karte | Im Deck | `H_hol` | `G_ref` | BT-Anker | 95%-Bootstrap-KI | BWS-Score | Best / Worst / Ersch. |
|---:|---|:---:|---:|---:|---:|---|---:|---|
| 1 | **Command Tower** | ja | 100 | 100.00 | **91.7** | `[84.1; 93.2]` | `+1.00` | 8 / 0 / 8 |
| 2 | **Adarkar Wastes** | nein | 75 | 76.05 | **83.0** | `[73.6; 87.8]` | `+0.62` | 5 / 0 / 8 |
| 3 | **Exotic Orchard** | ja | 85 | 83.05 | **82.2** | `[71.9; 85.8]` | `+0.50` | 4 / 0 / 8 |
| 4 | **Glacial Fortress** | nein | 75 | 74.05 | **77.4** | `[71.2; 81.5]` | `+0.38` | 3 / 0 / 8 |
| 5 | **Canopy Vista** | ja | 70 | 71.65 | **76.3** | `[72.2; 85.5]` | `+0.75` | 6 / 0 / 8 |
| 6 | **Fabled Passage** | ja | 70 | 76.15 | **73.1** | `[65.4; 78.2]` | `+0.12` | 2 / 1 / 8 |
| 7 | **Prairie Stream** | ja | 70 | 71.65 | **73.0** | `[69.3; 78.0]` | `+0.38` | 3 / 0 / 8 |
| 8 | **Demolition Field** | nein | 60 | 54.05 | **69.0** | `[67.3; 76.1]` | `+0.62` | 5 / 0 / 8 |
| 9 | **Simic Growth Chamber** | ja | 70 | 75.90 | **67.3** | `[62.1; 70.0]` | `-0.25` | 1 / 3 / 8 |
| 10 | **Azorius Chancery** | ja | 70 | 73.15 | **63.8** | `[60.4; 65.9]` | `-0.38` | 0 / 3 / 8 |
| 11 | **Selesnya Sanctuary** | ja | 70 | 74.65 | **62.9** | `[58.3; 66.1]` | `-0.38` | 0 / 3 / 8 |
| 12 | **Krosan Verge** | nein | 60 | 62.15 | **60.3** | `[54.1; 66.5]` | `-0.12` | 1 / 2 / 8 |
| 13 | **Path of Ancestry** | ja | 65 | 64.70 | **58.3** | `[52.0; 64.4]` | `-0.25` | 0 / 2 / 8 |
| 14 | **Port Town** | nein | 55 | 57.75 | **57.2** | `[50.4; 63.9]` | `+0.00` | 2 / 2 / 8 |
| 15 | **Sungrass Prairie** | ja | 50 | 44.95 | **55.3** | `[50.0; 63.5]` | `+0.00` | 2 / 2 / 8 |
| 16 | **Temple of Mystery** | ja | 40 | 40.55 | **53.5** | `[49.9; 62.9]` | `-0.25` | 0 / 2 / 8 |
| 17 | **Seaside Citadel** | ja | 55 | 54.20 | **50.1** | `[47.5; 53.8]` | `-0.25` | 0 / 2 / 8 |
| 18 | **Temple of Plenty** | ja | 45 | 40.55 | **48.7** | `[45.0; 56.0]` | `-0.38` | 0 / 3 / 8 |
| 19 | **Temple of Enlightenment** | ja | 45 | 40.55 | **43.5** | `[40.1; 49.9]` | `-0.50` | 0 / 4 / 8 |
| 20 | **Evolving Wilds** | ja | 45 | 48.95 | **37.8** | `[31.9; 44.1]` | `-0.75` | 0 / 6 / 8 |
| 21 | **Terramorphic Expanse** | ja | 45 | 46.70 | **35.6** | `[29.0; 40.1]` | `-0.88` | 0 / 7 / 8 |

### `mana_dork` (`n = 14`, Pässe `[1, 2]`, `28` Tupel, Split-Half `rho = 0.8286`)

| Rang | Karte | Im Deck | `H_hol` | `G_ref` | BT-Anker | 95%-Bootstrap-KI | BWS-Score | Best / Worst / Ersch. |
|---:|---|:---:|---:|---:|---:|---|---:|---|
| 1 | **Tireless Provisioner** | ja | 85 | 97.40 | **98.5** | `[93.2; 100.0]` | `+1.00` | 8 / 0 / 8 |
| 2 | **Avacyn's Pilgrim** | nein | 85 | 91.40 | **88.8** | `[83.8; 90.7]` | `+0.38` | 3 / 0 / 8 |
| 3 | **Llanowar Elves** | ja | 85 | 90.40 | **81.6** | `[76.6; 85.4]` | `+0.12` | 1 / 0 / 8 |
| 4 | **Elvish Mystic** | ja | 85 | 88.90 | **78.8** | `[73.2; 83.2]` | `+0.00` | 2 / 2 / 8 |
| 5 | **Arbor Elf** | ja | 80 | 85.40 | **78.3** | `[74.2; 84.4]` | `+0.25` | 3 / 1 / 8 |
| 6 | **Priest of Titania** | nein | 80 | 84.15 | **72.0** | `[67.6; 76.4]` | `+0.00` | 2 / 2 / 8 |
| 7 | **Loot, the Nexus** | nein | 70 | 73.20 | **67.7** | `[63.9; 73.6]` | `+0.25` | 3 / 1 / 8 |
| 8 | **Great Forest Druid** | nein | 70 | 75.90 | **66.4** | `[61.0; 70.8]` | `-0.25` | 1 / 3 / 8 |
| 9 | **Brigid, Clachan's Heart // Brigid, Doun's Mind** | nein | 65 | 65.70 | **60.0** | `[55.1; 64.4]` | `-0.25` | 1 / 3 / 8 |
| 10 | **Noxious Newt** | ja | 55 | 62.15 | **59.8** | `[55.6; 65.8]` | `+0.12` | 2 / 1 / 8 |
| 11 | **Copper Myr** | nein | 45 | 56.50 | **56.8** | `[53.7; 68.9]` | `-0.25` | 0 / 2 / 8 |
| 12 | **Selvala, Explorer Returned** | nein | 55 | 38.65 | **54.0** | `[46.3; 62.0]` | `-0.25` | 2 / 4 / 8 |
| 13 | **Silver Myr** | nein | 55 | 59.00 | **53.1** | `[48.7; 56.9]` | `-0.38` | 0 / 3 / 8 |
| 14 | **Steward of Valeron** | nein | 50 | 56.75 | **49.1** | `[41.6; 52.7]` | `-0.75` | 0 / 6 / 8 |

### `mana_rock` (`n = 11`, Pässe `[1, 2]`, `22` Tupel, Split-Half `rho = 0.9818`)

| Rang | Karte | Im Deck | `H_hol` | `G_ref` | BT-Anker | 95%-Bootstrap-KI | BWS-Score | Best / Worst / Ersch. |
|---:|---|:---:|---:|---:|---:|---|---:|---|
| 1 | **Sol Ring** | ja | 100 | 98.10 | **92.8** | `[89.8; 93.7]` | `+1.00` | 8 / 0 / 8 |
| 2 | **Arcane Signet** | ja | 85 | 86.35 | **85.3** | `[80.6; 86.8]` | `+0.38` | 3 / 0 / 8 |
| 3 | **Fellwar Stone** | ja | 75 | 73.95 | **80.7** | `[73.3; 83.7]` | `+0.25` | 2 / 0 / 8 |
| 4 | **Talisman of Curiosity** | ja | 70 | 72.45 | **76.9** | `[72.6; 81.0]` | `+0.12` | 2 / 1 / 8 |
| 5 | **Talisman of Progress** | nein | 70 | 71.55 | **73.2** | `[69.8; 78.6]` | `+0.25` | 3 / 1 / 8 |
| 6 | **Talisman of Unity** | nein | 70 | 70.20 | **73.2** | `[70.0; 78.2]` | `+0.38` | 3 / 0 / 8 |
| 7 | **Simic Signet** | nein | 65 | 65.20 | **69.0** | `[67.1; 74.3]` | `+0.12` | 1 / 0 / 8 |
| 8 | **Springleaf Drum** | nein | 70 | 72.40 | **65.2** | `[62.1; 67.3]` | `-0.62` | 0 / 5 / 8 |
| 9 | **Azorius Signet** | nein | 65 | 65.20 | **64.5** | `[62.7; 68.8]` | `-0.25` | 0 / 2 / 8 |
| 10 | **Mind Stone** | nein | 60 | 64.45 | **57.9** | `[53.1; 63.8]` | `-0.75` | 0 / 6 / 8 |
| 11 | **Relic of Legends** | nein | 65 | 68.55 | **56.3** | `[51.8; 59.7]` | `-0.88` | 0 / 7 / 8 |

### `payoff_token` (`n = 9`, Pässe `[1, 2]`, `18` Tupel, Split-Half `rho = 0.9500`)

| Rang | Karte | Im Deck | `H_hol` | `G_ref` | BT-Anker | 95%-Bootstrap-KI | BWS-Score | Best / Worst / Ersch. |
|---:|---|:---:|---:|---:|---:|---|---:|---|
| 1 | **Felidar Retreat** | ja | 80 | 86.40 | **78.2** | `[74.2; 80.4]` | `+1.00` | 8 / 0 / 8 |
| 2 | **Rampaging Baloths** | ja | 60 | 57.10 | **66.3** | `[61.1; 68.9]` | `+0.38` | 3 / 0 / 8 |
| 3 | **Jolrael, Mwonvuli Recluse** | nein | 55 | 58.90 | **57.7** | `[52.0; 62.0]` | `+0.12` | 1 / 0 / 8 |
| 4 | **Primeval Bounty** | nein | 55 | 53.80 | **56.5** | `[52.3; 63.4]` | `+0.25` | 3 / 1 / 8 |
| 5 | **Kinbinding** | nein | 55 | 53.55 | **49.0** | `[44.6; 53.8]` | `+0.00` | 2 / 2 / 8 |
| 6 | **Detective of the Month** | ja | 45 | 46.35 | **42.7** | `[36.4; 46.9]` | `-0.12` | 1 / 2 / 8 |
| 7 | **Whirler Rogue** | ja | 40 | 42.70 | **36.9** | `[32.0; 44.5]` | `-0.25` | 0 / 2 / 8 |
| 8 | **Killer Service** | ja | 30 | 29.15 | **29.7** | `[27.4; 35.9]` | `-0.38` | 0 / 3 / 8 |
| 9 | **Mechanized Production** | ja | 15 | 0.00 | **18.0** | `[14.5; 20.8]` | `-1.00` | 0 / 8 / 8 |

### `protection` (`n = 13`, Pässe `[1, 2]`, `26` Tupel, Split-Half `rho = 0.9066`)

| Rang | Karte | Im Deck | `H_hol` | `G_ref` | BT-Anker | 95%-Bootstrap-KI | BWS-Score | Best / Worst / Ersch. |
|---:|---|:---:|---:|---:|---:|---|---:|---|
| 1 | **Lightning Greaves** | ja | 80 | 82.15 | **78.2** | `[70.4; 81.3]` | `+0.75` | 6 / 0 / 8 |
| 2 | **Slip Out the Back** | nein | 70 | 74.45 | **77.5** | `[70.0; 80.8]` | `+0.62` | 5 / 0 / 8 |
| 3 | **Tam, Mindful First-Year** | nein | 65 | 71.90 | **71.9** | `[69.3; 76.9]` | `+0.62` | 5 / 0 / 8 |
| 4 | **Swiftfoot Boots** | ja | 70 | 70.65 | **67.8** | `[60.8; 70.2]` | `+0.12` | 1 / 0 / 8 |
| 5 | **Teyo, Lightshield Expert** | nein | 65 | 71.40 | **63.9** | `[59.1; 68.8]` | `+0.00` | 1 / 1 / 8 |
| 6 | **Tyvar's Stand** | ja | 65 | 69.20 | **62.8** | `[58.0; 68.6]` | `+0.12` | 2 / 1 / 8 |
| 7 | **Blacksmith's Skill** | nein | 55 | 62.95 | **62.6** | `[59.9; 67.6]` | `+0.38` | 3 / 0 / 8 |
| 8 | **Loran's Escape** | nein | 55 | 60.70 | **62.4** | `[60.0; 68.3]` | `+0.38` | 3 / 0 / 8 |
| 9 | **Rhys, the Evermore** | nein | 60 | 67.65 | **55.9** | `[51.7; 58.8]` | `-0.50` | 0 / 4 / 8 |
| 10 | **Snakeskin Veil** | nein | 55 | 57.20 | **52.8** | `[49.8; 58.5]` | `-0.25` | 0 / 2 / 8 |
| 11 | **Koma, Cosmos Serpent** | ja | 70 | 60.00 | **51.6** | `[47.4; 56.1]` | `-0.88` | 0 / 7 / 8 |
| 12 | **Blossoming Defense** | nein | 50 | 55.95 | **47.9** | `[45.4; 55.4]` | `-0.38` | 0 / 3 / 8 |
| 13 | **Adrix and Nev, Twincasters** | ja | 35 | 25.20 | **39.7** | `[36.9; 43.5]` | `-1.00` | 0 / 8 / 8 |

### `removal` (`n = 24`, Pässe `[1, 2]`, `48` Tupel, Split-Half `rho = 0.8800`)

| Rang | Karte | Im Deck | `H_hol` | `G_ref` | BT-Anker | 95%-Bootstrap-KI | BWS-Score | Best / Worst / Ersch. |
|---:|---|:---:|---:|---:|---:|---|---:|---|
| 1 | **Swords to Plowshares** | ja | 95 | 95.70 | **91.6** | `[84.1; 92.3]` | `+1.00` | 8 / 0 / 8 |
| 2 | **Nature's Claim** | nein | 80 | 81.95 | **84.6** | `[71.3; 87.1]` | `+0.62` | 5 / 0 / 8 |
| 3 | **Beast Within** | nein | 80 | 76.80 | **82.5** | `[79.0; 87.8]` | `+0.75` | 6 / 0 / 8 |
| 4 | **Stroke of Midnight** | nein | 70 | 73.45 | **76.9** | `[72.3; 80.9]` | `+0.38` | 3 / 0 / 8 |
| 5 | **Loran of the Third Path** | ja | 80 | 80.40 | **75.7** | `[70.5; 77.7]` | `+0.25` | 2 / 0 / 8 |
| 6 | **Resculpt** | nein | 70 | 70.65 | **74.3** | `[71.1; 81.5]` | `+0.50` | 5 / 1 / 8 |
| 7 | **Reality Shift** | nein | 70 | 73.15 | **71.3** | `[68.4; 74.9]` | `+0.12` | 1 / 0 / 8 |
| 8 | **Aerial Extortionist** | ja | 70 | 69.55 | **68.9** | `[64.2; 73.3]` | `+0.00` | 2 / 2 / 8 |
| 9 | **Pest Infestation** | nein | 70 | 67.05 | **66.6** | `[61.6; 71.3]` | `+0.00` | 2 / 2 / 8 |
| 10 | **Chomping Changeling** | nein | 65 | 62.05 | **66.0** | `[61.1; 72.8]` | `+0.38` | 4 / 1 / 8 |
| 11 | **Brazen Borrower // Petty Theft** | ja | 65 | 66.85 | **64.2** | `[60.6; 68.1]` | `+0.12` | 2 / 1 / 8 |
| 12 | **Reclamation Sage** | nein | 70 | 71.05 | **63.3** | `[57.7; 67.3]` | `-0.38` | 0 / 3 / 8 |
| 13 | **Shattered Acolyte** | ja | 55 | 57.55 | **60.9** | `[57.0; 73.7]` | `+0.38` | 5 / 2 / 8 |
| 14 | **Witness Protection** | nein | 65 | 70.40 | **60.5** | `[57.2; 63.7]` | `-0.25` | 0 / 2 / 8 |
| 15 | **Disenchant** | nein | 45 | 55.85 | **60.4** | `[57.2; 67.6]` | `+0.12` | 1 / 0 / 8 |
| 16 | **Noggle the Mind** | nein | 60 | 62.55 | **57.9** | `[55.1; 61.5]` | `-0.12` | 1 / 2 / 8 |
| 17 | **Spider-Man No More** | nein | 55 | 60.40 | **54.5** | `[52.0; 56.9]` | `-0.25` | 0 / 2 / 8 |
| 18 | **Into the Roil** | nein | 45 | 56.05 | **53.1** | `[48.0; 61.1]` | `-0.25` | 0 / 2 / 8 |
| 19 | **Glorious Decay** | nein | 55 | 56.20 | **49.8** | `[44.2; 55.1]` | `-0.50` | 0 / 4 / 8 |
| 20 | **Soul-Guide Lantern** | nein | 55 | 65.85 | **49.6** | `[43.2; 55.2]` | `-0.62` | 0 / 5 / 8 |
| 21 | **Vigorbloom Charm** | nein | 55 | 55.65 | **49.3** | `[41.8; 55.2]` | `-0.38` | 1 / 4 / 8 |
| 22 | **Leonin Relic-Warder** | nein | 55 | 55.55 | **49.3** | `[43.8; 55.5]` | `-0.38` | 0 / 3 / 8 |
| 23 | **Whoosh!** | nein | 50 | 56.05 | **48.7** | `[43.0; 55.9]` | `-0.50` | 0 / 4 / 8 |
| 24 | **Angel of Finality** | ja | 40 | 41.90 | **40.3** | `[35.5; 50.6]` | `-1.00` | 0 / 8 / 8 |

### `utility_flex` (`n = 10`, Pässe `[1, 2]`, `20` Tupel, Split-Half `rho = 0.8667`)

| Rang | Karte | Im Deck | `H_hol` | `G_ref` | BT-Anker | 95%-Bootstrap-KI | BWS-Score | Best / Worst / Ersch. |
|---:|---|:---:|---:|---:|---:|---|---:|---|
| 1 | **Clever Impersonator** | nein | 70 | 74.45 | **71.2** | `[69.2; 71.6]` | `+1.00` | 8 / 0 / 8 |
| 2 | **Silence** | ja | 65 | 71.05 | **66.7** | `[63.3; 67.7]` | `+0.38` | 3 / 0 / 8 |
| 3 | **Flickering Hound** | nein | 60 | 57.45 | **64.2** | `[62.5; 68.3]` | `+0.75` | 6 / 0 / 8 |
| 4 | **Wilderness Reclamation** | ja | 65 | 66.50 | **62.7** | `[59.1; 65.0]` | `+0.00` | 1 / 1 / 8 |
| 5 | **Omni-Changeling** | nein | 65 | 64.45 | **62.2** | `[60.8; 64.2]` | `+0.12` | 1 / 0 / 8 |
| 6 | **Lizard, Connors's Curse** | nein | 55 | 58.10 | **60.7** | `[59.7; 62.8]` | `+0.12` | 1 / 0 / 8 |
| 7 | **Ramunap Excavator** | nein | 55 | 51.10 | **57.0** | `[55.2; 60.2]` | `-0.25` | 0 / 2 / 8 |
| 8 | **Tromell, Seymour's Butler** | nein | 55 | 60.70 | **56.8** | `[54.5; 59.4]` | `-0.38` | 0 / 3 / 8 |
| 9 | **Champion of Lambholt** | nein | 65 | 58.55 | **56.7** | `[53.6; 59.2]` | `-0.75` | 0 / 6 / 8 |
| 10 | **Rite of Replication** | nein | 55 | 48.30 | **51.7** | `[50.3; 53.4]` | `-1.00` | 0 / 8 / 8 |

